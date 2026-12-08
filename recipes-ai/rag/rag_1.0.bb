SUMMARY = "Offline retrieval-augmented generation (RAG) over local documents with llama.cpp"
DESCRIPTION = "Indexes text, Markdown, HTML and (with pypdf or pdftotext) PDF documents into \
SQLite (embedding vectors + FTS5 keyword index) and answers questions with a local LLM, \
citing the source passages. Model servers listen on UNIX sockets only. \
Provides the 'rag' command and the ragcore Python module."
HOMEPAGE = "https://github.com/Vasu-Eng/airenclave"
SECTION = "utils"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://ragcore.py;beginline=1;endline=1;md5=b2dccaa94b3629a08bfb4f983cad6f89"

SRC_URI = " \
    file://ragcore.py \
    file://rag \
    file://rag.conf \
"
S = "${UNPACKDIR}"

inherit allarch

do_install() {
	install -d ${D}${bindir} ${D}${libdir}/rag ${D}${sysconfdir}
	install -m 0755 ${S}/rag ${D}${bindir}/rag
	install -m 0644 ${S}/ragcore.py ${D}${libdir}/rag/ragcore.py
	install -m 0644 ${S}/rag.conf ${D}${sysconfdir}/rag.conf
	sed -i 's#/usr/lib/rag#${libdir}/rag#' ${D}${bindir}/rag
}

FILES:${PN} += "${libdir}/rag"
CONFFILES:${PN} = "${sysconfdir}/rag.conf"

RDEPENDS:${PN} = " \
    llama-cpp \
    llama-tune \
    python3-core \
    python3-crypt \
    python3-io \
    python3-json \
    python3-netclient \
    python3-numpy \
    python3-sqlite3 \
"
# Default embedding model; PDF text extraction if a provider is available
RRECOMMENDS:${PN} = "rag-embedding-model"
