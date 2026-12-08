# gguf-model.bbclass: fetch one pinned GGUF language model from Hugging Face.
#
# A model recipe sets:
#   GGUF_REPO     Hugging Face repo, e.g. "ibm-granite/granite-4.0-h-1b-GGUF"
#   GGUF_COMMIT   full repo commit id (pins README, signature and model together)
#   GGUF_FILE     model file name in the repo
#   GGUF_SIZE     size in bytes (from the HF API, ?blobs=true)
#   GGUF_SIG      signature file name in the repo (OpenSSF model_signing / Sigstore bundle)
#   SRC_URI[gguf.sha256sum], SRC_URI[sig.sha256sum], SRC_URI[card.sha256sum]
#   LICENSE + LIC_FILES_CHKSUM (pointing at the "license:" line of the model card)
#
# A distro or image may move the output (defaults below):
#   GGUF_INFOROOT    where the model.info packages install,   default ${datadir}/gguf-models
#   GGUF_DEPLOY_SUBDIR  folder in DEPLOY_DIR_IMAGE for the model files, default gguf-models
#
# Output:
#  - package ${PN} (a few KB): ${GGUF_INFOROOT}/${PN}/{model.info,model.sig,README.md}
#    model.info = name, source, size, sha256, licence, partition name (key=value).
#    Installing it in the OS puts the model's licence in the image licence manifest, and
#    the boot code trusts the sha256 in it because the OS image itself is verified.
#  - do_deploy: ${DEPLOY_DIR_IMAGE}/${GGUF_DEPLOY_SUBDIR}/${PN}/model.gguf, a hard link to the
#    file in DL_DIR. The image writes it to its own USB partition (GPT name = ${PN}), so the
#    model never goes into the root filesystem and only the one the laptop needs is copied to RAM.
# Large files: never in git, never in sstate. They live in DL_DIR (fetched once, checksum verified).

GGUF_REPO ?= ""
GGUF_COMMIT ?= ""
GGUF_FILE ?= ""
GGUF_SIZE ?= ""
GGUF_SIG ?= ""
GGUF_INFOROOT ?= "${datadir}/gguf-models"
GGUF_DEPLOY_SUBDIR ?= "gguf-models"

# Unique local file names in DL_DIR: <owner>--<repo>-<commit12>-<file>
GGUF_DLPREFIX = "${@d.getVar('GGUF_REPO').replace('/', '--')}-${@d.getVar('GGUF_COMMIT')[:12]}"
GGUF_BASEURL = "https://huggingface.co/${GGUF_REPO}/resolve/${GGUF_COMMIT}"

SRC_URI = "\
    ${GGUF_BASEURL}/${GGUF_FILE};name=gguf;unpack=0;downloadfilename=${GGUF_DLPREFIX}-${GGUF_FILE} \
    ${GGUF_BASEURL}/${GGUF_SIG};name=sig;downloadfilename=${GGUF_DLPREFIX}-${GGUF_SIG} \
    ${GGUF_BASEURL}/README.md;name=card;downloadfilename=${GGUF_DLPREFIX}-README.md \
"
GGUF_SHA256 = "${@d.getVarFlag('SRC_URI', 'gguf.sha256sum')}"

S = "${UNPACKDIR}"

inherit allarch deploy

# No compiler or target libraries needed
INHIBIT_DEFAULT_DEPS = "1"
# A "bitbake world" (also run by yocto-check-layer) must not download gigabytes of models
EXCLUDE_FROM_WORLD = "1"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

GGUF_INFODIR = "${GGUF_INFOROOT}/${PN}"
FILES:${PN} = "${GGUF_INFODIR}"

do_install () {
	install -d ${D}${GGUF_INFODIR}
	install -m 0644 "${UNPACKDIR}/${GGUF_DLPREFIX}-${GGUF_SIG}" ${D}${GGUF_INFODIR}/model.sig
	install -m 0644 "${UNPACKDIR}/${GGUF_DLPREFIX}-README.md" ${D}${GGUF_INFODIR}/README.md
	cat > ${D}${GGUF_INFODIR}/model.info <<EOF
name=${PN}
version=${PV}
partname=${PN}
source=${GGUF_BASEURL}/${GGUF_FILE}
repo=${GGUF_REPO}
commit=${GGUF_COMMIT}
file=${GGUF_FILE}
size=${GGUF_SIZE}
sha256=${GGUF_SHA256}
license=${LICENSE}
signature=model.sig (OpenSSF model_signing, Sigstore bundle; not yet verified)
EOF
}

do_deploy () {
	src="${DL_DIR}/${GGUF_DLPREFIX}-${GGUF_FILE}"
	dst="${DEPLOYDIR}/${GGUF_DEPLOY_SUBDIR}/${PN}"
	install -d "$dst"
	# Hard link (same filesystem) or copy. Read-only, so nobody changes the DL_DIR copy by accident.
	chmod 0444 "$src"
	ln -f "$src" "$dst/model.gguf" 2>/dev/null || cp "$src" "$dst/model.gguf"

	# Check again here: the fetcher verified the download, this verifies what we ship.
	size=$(stat -L -c %s "$dst/model.gguf")
	if [ "$size" != "${GGUF_SIZE}" ]; then
		bbfatal "${GGUF_FILE}: size $size, expected ${GGUF_SIZE}"
	fi
	echo "${GGUF_SHA256}  $dst/model.gguf" | sha256sum -c --quiet || bbfatal "${GGUF_FILE}: sha256 mismatch"
}
addtask deploy after do_unpack before do_build

# Keep the gigabyte-sized output out of sstate (it would be a second copy). On a rebuild,
# do_deploy only re-links and re-checks the file from DL_DIR.
SSTATE_SKIP_CREATION:task-deploy = "1"
