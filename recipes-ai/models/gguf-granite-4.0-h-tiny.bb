SUMMARY = "IBM Granite 4.0 H Tiny (7B MoE, ~1B active, hybrid), Q4_K_M GGUF. Tier L-fast (16 GB laptops)."
DESCRIPTION = "Pinned GGUF model from Hugging Face ibm-granite/granite-4.0-h-tiny-GGUF. Deployed to a separate model partition, not packaged."
HOMEPAGE = "https://huggingface.co/ibm-granite/granite-4.0-h-tiny-GGUF"

# The repo has no LICENSE file; the model card's front matter states "license: apache-2.0" (line 2).
# LIC_FILES_CHKSUM tracks that line, so a licence change upstream breaks the build.
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${GGUF_DLPREFIX}-README.md;beginline=2;endline=2;md5=8ff62a80f76b69e79d96253c175a98a5"

# Values from https://huggingface.co/api/models/ibm-granite/granite-4.0-h-tiny-GGUF/revision/240a43d5efe7bdcfa4205b0019bb95e4cc6e5315?blobs=true
# (size, LFS sha256); signature and README sha256 computed from the files at that commit.
# Signature: X.509 code-signing certificate of International Business Machines Corporation (DigiCert).
GGUF_REPO = "ibm-granite/granite-4.0-h-tiny-GGUF"
GGUF_COMMIT = "240a43d5efe7bdcfa4205b0019bb95e4cc6e5315"
GGUF_FILE = "granite-4.0-h-tiny-Q4_K_M.gguf"
GGUF_SIZE = "4230976352"
GGUF_SIG = "granite-4.0-h-tiny-Q4_K_M.sig"
SRC_URI[gguf.sha256sum] = "5a38b08c441ae1adbafb1d2b8a7167e0d48734d83af68b268cefea1eec553dcd"
SRC_URI[sig.sha256sum] = "11f89ab528db438c5cc9a0171cac471b9b822a453f40f041df911ba969d33366"
SRC_URI[card.sha256sum] = "100976f24ceeb1fac53b0637be27a27147d81e32d6c68c8a284ef94b18deb404"

PV = "4.0"

inherit gguf-model
