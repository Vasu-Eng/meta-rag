SUMMARY = "IBM Granite 4.0 H 1B (hybrid Mamba-2/attention), Q4_K_M GGUF. Tier S (4 GB laptops)."
DESCRIPTION = "Pinned GGUF model from Hugging Face ibm-granite/granite-4.0-h-1b-GGUF. Deployed to a separate model partition, not packaged."
HOMEPAGE = "https://huggingface.co/ibm-granite/granite-4.0-h-1b-GGUF"

# The repo has no LICENSE file; the model card's front matter states "license: apache-2.0" (line 2).
# LIC_FILES_CHKSUM tracks that line, so a licence change upstream breaks the build.
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${GGUF_DLPREFIX}-README.md;beginline=2;endline=2;md5=8ff62a80f76b69e79d96253c175a98a5"

# Values from https://huggingface.co/api/models/ibm-granite/granite-4.0-h-1b-GGUF/revision/408580999f394d67b425c1e99ae9fe4a540c9672?blobs=true
# (size, LFS sha256); signature and README sha256 computed from the files at that commit.
# Signature: X.509 code-signing certificate of International Business Machines Corporation (DigiCert).
GGUF_REPO = "ibm-granite/granite-4.0-h-1b-GGUF"
GGUF_COMMIT = "408580999f394d67b425c1e99ae9fe4a540c9672"
GGUF_FILE = "granite-4.0-h-1b-Q4_K_M.gguf"
GGUF_SIZE = "901162208"
GGUF_SIG = "granite-4.0-h-1b-Q4_K_M.sig"
SRC_URI[gguf.sha256sum] = "da3d737121a96f3c9a316685212376257a7f167b74380855666dd488d6af3bcb"
SRC_URI[sig.sha256sum] = "1232532ee06d99c47cfa28f689b8aefbfccffa368c0fd245f555330ff9161bfe"
SRC_URI[card.sha256sum] = "7c6e0669a8e3dc4a3e7b8f7dab813ac25392b420df7f38ecef1848ae8e76f3d5"

PV = "4.0"

inherit gguf-model
