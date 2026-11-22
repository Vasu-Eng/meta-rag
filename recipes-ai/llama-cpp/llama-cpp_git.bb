SUMMARY = "LLM inference in C/C++ (llama.cpp / ggml), built for offline use"
DESCRIPTION = "llama.cpp runtime with all x86 CPU backend variants selected at run time \
(baseline x86-64 up to AVX-512), so the same package runs fast on new CPUs and still \
works on old or low-end ones. Network features are disabled at build time: no HTTPS \
model downloads (LLAMA_OPENSSL=OFF), no RPC backend, no embedded web UI."
HOMEPAGE = "https://github.com/ggml-org/llama.cpp"
BUGTRACKER = "https://github.com/ggml-org/llama.cpp/issues"
SECTION = "libs"

# llama.cpp/ggml and bundled code (all checked at tag b12634):
#   MIT          llama.cpp/ggml, nlohmann/json, cpp-httplib, rotate-bits, stb_image (MIT chosen)
#   BSD-2-Clause xxHash
#   Unlicense    sheredom/subprocess.h, miniaudio (Unlicense chosen; alternative MIT-0)
#   PD           sha1, sha256 (public domain)
LICENSE = "MIT & BSD-2-Clause & Unlicense & PD"
LIC_FILES_CHKSUM = " \
    file://LICENSE;md5=223b26b3c1143120c87e2b13111d3e99 \
    file://licenses/LICENSE-jsonhpp;md5=d9545308f01613f54de6f21134ec51f3 \
    file://vendor/cpp-httplib/LICENSE;md5=1321bdf796c67e3a8ab8e352dd81474b \
    file://vendor/hash/rotate-bits/LICENSE.md;md5=bcdfbfcc0d644320ff435b1acd3627e7 \
    file://vendor/hash/xxhash/LICENSE;md5=13be6b481ff5616f77dda971191bb29b \
    file://vendor/hash/sha256/LICENSE;md5=9023e9d96f2f04557d35e682b39ffd60 \
    file://vendor/sheredom/subprocess.h;beginline=1;endline=32;md5=f1475a07de46d2cd3f367f4ee781c9e8 \
"

# Release tag b12634 (git ls-remote --tags https://github.com/ggml-org/llama.cpp)
LLAMA_BUILD_NUMBER = "12634"
SRCREV = "42f6a58fd1bfd475d9f09ea3bf7ef671c059eaf2"
SRC_URI = "git://github.com/ggml-org/llama.cpp.git;protocol=https;branch=master;tag=b${LLAMA_BUILD_NUMBER}"
# Upstream CMake version (LLAMA_VERSION_MAJOR/MINOR/PATCH) + release build number
PV = "1.0.0+b${LLAMA_BUILD_NUMBER}"

inherit cmake pkgconfig

EXTRA_OECMAKE = " \
    -DBUILD_SHARED_LIBS=ON \
    -DGGML_NATIVE=OFF \
    -DGGML_BACKEND_DL=ON \
    -DGGML_CPU_ALL_VARIANTS=ON \
    -DGGML_BACKEND_DIR=${libdir}/ggml \
    -DGGML_OPENMP=ON \
    -DGGML_RPC=OFF \
    -DLLAMA_OPENSSL=OFF \
    -DLLAMA_BUILD_UI=OFF \
    -DLLAMA_BUILD_TESTS=OFF \
    -DLLAMA_BUILD_EXAMPLES=OFF \
    -DLLAMA_BUILD_TOOLS=ON \
    -DLLAMA_BUILD_SERVER=ON \
    -DLLAMA_BUILD_IS_DEV=OFF \
    -DLLAMA_BUILD_NUMBER=${LLAMA_BUILD_NUMBER} \
    -DLLAMA_BUILD_COMMIT=${@d.getVar('SRCREV')[:8]} \
"

# Packaging
# - CPU backend plugins (libggml-cpu-<variant>.so) are loaded with dlopen() from
#   GGML_BACKEND_DIR (${libdir}/ggml, compiled in), not linked: they belong in ${PN}.
# - libllama-<tool>-impl.so are unversioned shared libraries used by the tools
#   (upstream sets no SOVERSION for them): they belong in ${PN} too.
# - Only the real development symlinks of the versioned libraries go to -dev.
FILES_SOLIBSDEV = ""
FILES:${PN} += " \
    ${libdir}/ggml/libggml-*.so \
    ${libdir}/libllama-*-impl.so \
"
FILES:${PN}-dev += " \
    ${libdir}/libggml.so \
    ${libdir}/libggml-base.so \
    ${libdir}/libllama.so \
    ${libdir}/libllama-common.so \
    ${libdir}/libmtmd.so \
"
