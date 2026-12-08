SUMMARY = "Choose llama.cpp thread counts and CPU pinning from the CPU topology"
DESCRIPTION = "Reads the CPU topology from sysfs (physical cores, Intel hybrid P/E cores, \
low-power E-cores) and sets llama.cpp threads for generation (-t) and prompt processing \
(-tb), pinned with OpenMP places. Includes a wrapper to run llama.cpp tools with these \
settings, a login hook, and a llama-bench comparison mode."
HOMEPAGE = "https://github.com/Vasu-Eng/airenclave"
SECTION = "utils"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://llama-tune;beginline=2;endline=2;md5=b2dccaa94b3629a08bfb4f983cad6f89"

SRC_URI = " \
    file://llama-tune \
    file://llama-tune.sh \
"

S = "${UNPACKDIR}"

inherit allarch

do_install() {
	install -d ${D}${bindir} ${D}${sysconfdir}/profile.d
	install -m 0755 ${S}/llama-tune ${D}${bindir}/llama-tune
	install -m 0644 ${S}/llama-tune.sh ${D}${sysconfdir}/profile.d/llama-tune.sh
}

# "run" and "--bench" start llama.cpp tools
RDEPENDS:${PN} = "llama-cpp"
