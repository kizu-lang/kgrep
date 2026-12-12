#!/bin/sh
set -eu

cd "$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
version=v0.36.0
darwin_arm64_sha=ae23b9d3d3fe7dc1d6b31cea4caf48f054c42968dc99e08cc01ed743eddfeea7
linux_amd64_sha=31ed6628cb49383ea209423b31d0e936afde36210826567cdf0762bb3ba66ab3
linux_arm64_sha=2d59378b359cd900b348eb6f3e31210c0b6199ed8ae418b664bb17a5cda8b118
windows_amd64_sha=41997c9231737b8e5a8390c02edca1e24af424ebb6e34116734bb81254fedd0b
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
