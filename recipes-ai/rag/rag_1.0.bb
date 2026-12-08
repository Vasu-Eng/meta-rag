SUMMARY = "Offline retrieval-augmented generation (RAG) over local documents with llama.cpp"
DESCRIPTION = "Indexes text, Markdown, HTML and (with pypdf or pdftotext) PDF documents into \
SQLite (embedding vectors + FTS5 keyword index) and answers questions with a local LLM, \
citing the source passages; general questions are answered by the LLM alone; follow-up \
questions use the conversation. Model servers listen on UNIX sockets only. \
Provides the 'rag' command and the ragcore Python module; rag-vault adds the ragvault \
module (encrypted index and saved conversations, AES-256-GCM)."
HOMEPAGE = "https://github.com/Vasu-Eng/meta-rag"
SECTION = "utils"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://ragcore.py;beginline=1;endline=1;md5=b2dccaa94b3629a08bfb4f983cad6f89"

SRC_URI = " \
    file://ragcore.py \
    file://ragvault.py \
    file://rag \
    file://rag.conf \
"
S = "${UNPACKDIR}"

inherit allarch

do_install() {
	install -d ${D}${bindir} ${D}${libdir}/rag ${D}${sysconfdir}
	install -m 0755 ${S}/rag ${D}${bindir}/rag
	install -m 0644 ${S}/ragcore.py ${D}${libdir}/rag/ragcore.py
	install -m 0644 ${S}/ragvault.py ${D}${libdir}/rag/ragvault.py
	install -m 0644 ${S}/rag.conf ${D}${sysconfdir}/rag.conf
	sed -i 's#/usr/lib/rag#${libdir}/rag#' ${D}${bindir}/rag
}

PACKAGES =+ "${PN}-vault"
FILES:${PN}-vault = "${libdir}/rag/ragvault.py"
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
# Default embedding model and PDF text extraction
RRECOMMENDS:${PN} = "rag-embedding-model python3-pypdf"

# ragvault: AES-256-GCM (python3-cryptography, OpenSSL backend), scrypt from hashlib
RDEPENDS:${PN}-vault = " \
    ${PN} \
    python3-cryptography \
    python3-crypt \
    python3-json \
    python3-sqlite3 \
"
