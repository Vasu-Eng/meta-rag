SUMMARY = "Pure-Python PDF library (PDF text extraction for rag)"
DESCRIPTION = "pypdf reads, splits and merges PDF files and extracts their text. \
Pure Python, no native dependencies; used by rag to index PDF documents."
HOMEPAGE = "https://github.com/py-pdf/pypdf"
SECTION = "devel/python"
LICENSE = "BSD-3-Clause"
LIC_FILES_CHKSUM = "file://LICENSE;md5=15692a75ec5daafc92ff9e5505a17cc5"

SRC_URI[sha256sum] = "b2c637b6f0be3def1f762fd8be20118736bafdffc75badab80db003d7a9ed110"

inherit pypi python_flit_core

# Core features only: no crypto (encrypted PDFs), image or font extras
RDEPENDS:${PN} = " \
    python3-core \
    python3-compression \
    python3-crypt \
    python3-io \
    python3-logging \
    python3-math \
    python3-numbers \
    python3-datetime \
    python3-xml \
"
