SUMMARY = "IBM Granite 4.2 8B (dense, reasoning), Q4_K_M GGUF. Tier L-quality (16 GB laptops / GPU)."
DESCRIPTION = "Pinned GGUF model from Hugging Face ibm-granite/granite-4.2-8b-GGUF. Deployed to a separate model partition, not packaged."
HOMEPAGE = "https://huggingface.co/ibm-granite/granite-4.2-8b-GGUF"

# The repo has no LICENSE file; the model card's front matter states "license: apache-2.0" (line 2).
# LIC_FILES_CHKSUM tracks that line, so a licence change upstream breaks the build.
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${GGUF_DLPREFIX}-README.md;beginline=2;endline=2;md5=8ff62a80f76b69e79d96253c175a98a5"

# Values from https://huggingface.co/api/models/ibm-granite/granite-4.2-8b-GGUF/revision/3dee2fba46c6cb7a87905c923a86a6fd64dea0cf?blobs=true
# (size, LFS sha256); signature and README sha256 computed from the files at that commit.
# Pinned to the signed 2026-08-14 build (commit 3dee2fba), NOT the current main: on 2026-08-21 IBM re-uploaded
# the files (sha256 16a9369d...) without re-signing, so model.sig on main does not match them. The re-upload
# only added metadata (base_model, tags, languages); chat template unchanged, same tensor count (363).
# Signature: Sigstore keyless, identity Granite-sign@ibm.com. Covers this file and README.md.
GGUF_REPO = "ibm-granite/granite-4.2-8b-GGUF"
GGUF_COMMIT = "3dee2fba46c6cb7a87905c923a86a6fd64dea0cf"
GGUF_FILE = "granite-4.2-8b-Q4_K_M.gguf"
GGUF_SIZE = "5347917344"
GGUF_SIG = "model.sig"
SRC_URI[gguf.sha256sum] = "4730224a8cb6177b821bb9061277b997d6f75499bf2620ce7da12ba60dd9d209"
SRC_URI[sig.sha256sum] = "fad45f6be6de20c9647cd4277f4174712a27e354b84397425c4a0e4e56fc2ca0"
SRC_URI[card.sha256sum] = "98729954a5728ab99f743158d3a912f7250bb6fa9ba9026192b998404fc316eb"

PV = "4.2"

inherit gguf-model
