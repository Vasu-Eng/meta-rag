SUMMARY = "IBM Granite Embedding Small English R2 (47M, ModernBERT), F16 GGUF, for RAG retrieval"
DESCRIPTION = "Sentence embedding model (384 dimensions, CLS pooling, 8192 token context) used by \
rag to index and search documents. Small enough (97 MB) to live in the root filesystem."
HOMEPAGE = "https://huggingface.co/ibm-granite/granite-embedding-small-english-r2"
SECTION = "ai/models"

# Licence: IBM's model card front matter says "license: apache-2.0" (line 5).
# LIC_FILES_CHKSUM tracks that line, so a licence change upstream breaks the build.
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${CARD};beginline=5;endline=5;md5=8ff62a80f76b69e79d96253c175a98a5"

# IBM publishes this model only as safetensors (BF16). The GGUF is the F16 conversion by
# mradermacher (Apache-2.0, base_model ibm-granite/granite-embedding-small-english-r2).
# Provenance check (2026-12-02): all 74 tensors of this GGUF were compared with IBM's
# model.safetensors (sha256 dcbfaf2ee50d358763cbc0c08e5b045ecbf6aeb02dc0e86ffb910029bf9ebb5f,
# commit 2ab6fa8e): identical up to BF16->F16 rounding (max relative difference 5.3e-8);
# GGUF metadata: modern-bert, pooling CLS (as IBM's 1_Pooling/config.json), 384 dims.
IBM_REPO = "ibm-granite/granite-embedding-small-english-r2"
IBM_COMMIT = "2ab6fa8ea2d674564defd37171ae19079b864b33"
GGUF_REPO = "mradermacher/granite-embedding-small-english-r2-GGUF"
GGUF_COMMIT = "2b2ad9b58f3e382821e007f4c924101d6bd4a5e2"
GGUF_FILE = "granite-embedding-small-english-r2.f16.gguf"

CARD = "ibm-granite--granite-embedding-small-english-r2-${@d.getVar('IBM_COMMIT')[:12]}-README.md"
SRC_URI = " \
    https://huggingface.co/${GGUF_REPO}/resolve/${GGUF_COMMIT}/${GGUF_FILE};name=gguf;unpack=0;downloadfilename=mradermacher--${GGUF_FILE} \
    https://huggingface.co/${IBM_REPO}/resolve/${IBM_COMMIT}/README.md;name=card;downloadfilename=${CARD} \
"
SRC_URI[gguf.sha256sum] = "6f5f7c70199658f54547b35174b50eef635ccc6d5b8e171dc635c201af4b2806"
SRC_URI[card.sha256sum] = "2cf921ebf63fc2421584205d1ad7c4eb2b3c6a0b3bfb964e84e3dfb82103e7fb"

PV = "2.0"
S = "${UNPACKDIR}"

inherit allarch
INHIBIT_DEFAULT_DEPS = "1"
do_configure[noexec] = "1"
do_compile[noexec] = "1"

MODELDIR = "${datadir}/rag/models"

do_install() {
	install -d ${D}${MODELDIR} ${D}${datadir}/doc/${PN}
	install -m 0644 ${UNPACKDIR}/mradermacher--${GGUF_FILE} ${D}${MODELDIR}/${GGUF_FILE}
	# rag's default embedding model path
	ln -s ${GGUF_FILE} ${D}${MODELDIR}/embed.gguf
	install -m 0644 ${UNPACKDIR}/${CARD} ${D}${datadir}/doc/${PN}/README.md
}

FILES:${PN} = "${MODELDIR} ${datadir}/doc/${PN}"
RPROVIDES:${PN} = "rag-embedding-model"
