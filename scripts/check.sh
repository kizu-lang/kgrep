#!/bin/sh
set -eu

cd "$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
version=v0.36.1
darwin_arm64_sha=0454d48d5cdd2b96f38776e32f7aa6e0b1748bcb9b7155957f5489732b690786
linux_amd64_sha=ac907c8559733954fb21acba9398a123ca35225bd2e93657b692eefec1228df4
linux_arm64_sha=fc5393f483cfd12e0c9d6a96f687d6b55dffa86f0e2048e775c5a406ed2f146a
windows_amd64_sha=15becd01d8056a46e67b2b02d388fa4b0e9f7d2252fd09d42df54c0fcd478de7
real=0
cross=0
case "${1:-}" in
    '') ;;
    --real) real=1 ;;
    --cross-windows) cross=1 ;;
    *) echo 'Usage: scripts/check.sh [--real|--cross-windows]' >&2; exit 2 ;;
esac

system=$(uname -s)
machine=$(uname -m)
if [ "$system" = Darwin ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null || true)" = 1 ]; then machine=arm64; fi
case "$system/$machine" in
    Darwin/arm64) target=darwin-arm64; expected=$darwin_arm64_sha ;;
    Linux/x86_64) target=linux-amd64; expected=$linux_amd64_sha ;;
    Linux/aarch64|Linux/arm64) target=linux-arm64; expected=$linux_arm64_sha ;;
    *) echo "Unsupported build host: $system/$machine" >&2; exit 2 ;;
esac
cache=${KGREP_TOOLCHAIN_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/kgrep-toolchain}
directory=$cache/$version
archive=kizu-$version-$target.tar.gz
mkdir -p "$directory" .artifacts
if [ ! -f "$directory/$archive" ]; then
    curl -fLSs --retry 3 -o "$directory/$archive.part" "https://github.com/kizu-lang/kizu/releases/download/$version/$archive"
    mv "$directory/$archive.part" "$directory/$archive"
fi
actual=$(python3 - "$directory/$archive" <<'PY'
import hashlib, sys
with open(sys.argv[1], "rb") as source:
    digest = hashlib.sha256()
    for block in iter(lambda: source.read(1024 * 1024), b""):
        digest.update(block)
    print(digest.hexdigest())
PY
)
if [ "$actual" != "$expected" ]; then echo "Kizu archive SHA-256 mismatch: $archive" >&2; exit 1; fi
tar -xzf "$directory/$archive" -C "$directory"
kizu=$directory/kizu-$version-$target/bin/kizu
KIZU_LIB_DIR=$directory/kizu-$version-$target/lib/kizu
export KIZU_LIB_DIR
"$kizu" version
"$kizu" lint src
python3 scripts/source-policy.py
python3 scripts/test-install.py

if [ "$cross" = 1 ]; then
    "$kizu" build --target native --triple x86_64-w64-windows-gnu --opt -o .artifacts/kgrep.exe .
    "$kizu" test --triple x86_64-w64-windows-gnu --opt -o .artifacts/unit-tests.exe .
    x86_64-w64-mingw32-strip .artifacts/kgrep.exe
    llvm-readobj --coff-imports .artifacts/kgrep.exe > .artifacts/linkage-windows.txt
    python3 scripts/linkage.py windows .artifacts/linkage-windows.txt
    echo "Cross-build verified; run unit-tests.exe and scripts/parity.py on Windows."
    exit 0
fi

"$kizu" test --opt .
if [ "$real" = 1 ]; then
    python3 scripts/gen_unicode_tables.py --check
    python3 scripts/test_wave1_compat.py --kizu "$kizu" --strict
else
    python3 scripts/test_wave1_compat.py --kizu "$kizu"
fi
"$kizu" build --target native --opt --cpu "${KGREP_CPU:-baseline}" -o .artifacts/kgrep .
strip .artifacts/kgrep
if [ "$system" = Darwin ]; then
    otool -L .artifacts/kgrep > .artifacts/linkage.txt
    python3 scripts/linkage.py darwin .artifacts/linkage.txt
else
    ldd .artifacts/kgrep > .artifacts/linkage.txt
    python3 scripts/linkage.py linux .artifacts/linkage.txt
fi
cat .artifacts/linkage.txt
wc -c .artifacts/kgrep
.artifacts/kgrep --version
python3 scripts/parity.py
if [ "$real" = 1 ]; then
    python3 scripts/parity.py --real "$PWD" ${KGREP_REAL_CORPUS:+--real "$KGREP_REAL_CORPUS"}
fi
