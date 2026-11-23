SUMMARY = "IBM Granite 4.2 3B (dense, reasoning), Q4_K_M GGUF. Tier M (8 GB laptops)."
DESCRIPTION = "Pinned GGUF model from Hugging Face ibm-granite/granite-4.2-3b-GGUF. Deployed to a separate model partition, not packaged."
HOMEPAGE = "https://huggingface.co/ibm-granite/granite-4.2-3b-GGUF"

# The repo has no LICENSE file; the model card's front matter states "license: apache-2.0" (line 2).
# LIC_FILES_CHKSUM tracks that line, so a licence change upstream breaks the build.
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${GGUF_DLPREFIX}-README.md;beginline=2;endline=2;md5=8ff62a80f76b69e79d96253c175a98a5"

# Values from https://huggingface.co/api/models/ibm-granite/granite-4.2-3b-GGUF/revision/c40945d71cd90f249a56985e8155551a9188dc30?blobs=true
# (size, LFS sha256); signature and README sha256 computed from the files at that commit.
# Signature: Sigstore keyless, identity Granite-sign@ibm.com. Covers this file and README.md.
GGUF_REPO = "ibm-granite/granite-4.2-3b-GGUF"
GGUF_COMMIT = "c40945d71cd90f249a56985e8155551a9188dc30"
GGUF_FILE = "granite-4.2-3b-Q4_K_M.gguf"
GGUF_SIZE = "2244011552"
GGUF_SIG = "model.sig"
SRC_URI[gguf.sha256sum] = "e0406663965846ae22a403456eb826ccce5f450840491f71952f18a7cb78e7d5"
SRC_URI[sig.sha256sum] = "b177d50e9a45db94e070da90b475c499b3ac01f2770f28d5af4b078b6f5a0ef4"
SRC_URI[card.sha256sum] = "366a634da286ca154ef41214dc503ce1dcb8e6de126bec73f80ae3216fb01c99"

PV = "4.2"

inherit gguf-model
