#!/usr/bin/env bash
# Linux x86-64. System prerequisites: GCC/G++, CMake, Python 3, curl, pkg-config,
# GLib 2 development headers, and the usual glibc/pthread development headers.
set -euo pipefail
adapter="$(cd "$(dirname "$0")" && pwd)"
revision=9fb64effd98517b3939f64b1da806be0ade518fa
dest="${HOME}/.cache/saf-libcachesim-9fb64eff"
work="${SAF_CACHE_BUILD_DIR:-$(mktemp -d)}"
mkdir -p "$work" "$dest"
cd "$work"

fetch() {
    local url="$1" path="$2" sha="$3"
    if ! test -s "$path"; then
        curl -fLsS --retry 2 "$url" -o "$path.part"
        mv "$path.part" "$path"
    fi
    printf '%s  %s\n' "$sha" "$path" | sha256sum -c -
}

fetch "https://codeload.github.com/1a1a11a/libCacheSim/tar.gz/$revision" \
    canonical.tar.gz 2201459077c4048c1a2b88b40679c55ad5a987f6df5c54b4fc8e25734dd92f09
fetch "https://codeload.github.com/microsoft/LightGBM/tar.gz/refs/tags/v4.6.0" \
    lgb.tar.gz 71d2c25855f10e82da8cb8b0c42bdf0da56e5556ff50a93b31c0592b8932eda3
fetch "https://files.pythonhosted.org/packages/f2/d8/7af18bb93d29580dc0f6aed06f7ce7fb6e197f9f85b15aa24a257b546602/libcachesim-0.3.5-cp310-cp310-manylinux_2_34_x86_64.whl" \
    runtime.whl cd34e913c52a0ce8492f5675624c05855219cb06f049589f7257a196debaa9ec
tar -xzf canonical.tar.gz
tar -xzf lgb.tar.gz --wildcards '*/include/LightGBM/*'
python3 - "$dest" <<'PY'
from pathlib import Path
from zipfile import ZipFile
import sys
with ZipFile("runtime.whl") as wheel:
    for lib in ("lib_lightgbm-e0b4301b.so", "libgomp-2af01464.so.1.0.0"):
        (Path(sys.argv[1]) / lib).write_bytes(wheel.read("libcachesim.libs/" + lib))
PY
src="$PWD/libCacheSim-$revision"
lightgbm="$dest/lib_lightgbm-e0b4301b.so"
export CPLUS_INCLUDE_PATH="$PWD/LightGBM-4.6.0/include${CPLUS_INCLUDE_PATH:+:$CPLUS_INCLUDE_PATH}"
cmake -S "$src" -B build -DENABLE_TESTS=OFF -DOPT_SUPPORT_ZSTD_TRACE=OFF \
    -DENABLE_3L_CACHE=ON -DENABLE_S4FIFO=ON -DLOG_LEVEL=WARN \
    -DLIGHTGBM_PATH="$PWD/LightGBM-4.6.0/include" -DLIGHTGBM_LIB="$lightgbm"
cmake --build build --target libCacheSim --parallel "${SAF_BUILD_JOBS:-8}"
flags=(-DENABLE_S4FIFO=1 -DOS_LINUX=1 "-I$src/libCacheSim/include")
gcc -O2 "${flags[@]}" "-I$src/libCacheSim/cache/eviction/S4FIFO" \
    -c "$adapter/audit.c" -o audit.o
g++ -std=c++17 -O2 "${flags[@]}" -DENABLE_3L_CACHE=1 \
    "$adapter/policy_native.cpp" audit.o build/liblibCacheSim.a "$lightgbm" \
    -Wl,--wrap=s4fifo_predict_auto,--wrap=LGBM_BoosterCreate \
    -Wl,--disable-new-dtags,-rpath,"$dest" -Wl,-rpath-link,"$dest" \
    -Wl,-l:libglib-2.0.so.0 -lm -ldl -pthread -o "$dest/policy_native.next"
mv "$dest/policy_native.next" "$dest/policy_native"
printf '[0,1,1,2,0]\n' | "$dest/policy_native" 3L 16 --counts
