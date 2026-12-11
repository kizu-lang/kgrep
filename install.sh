#!/bin/sh
set -eu

base=https://github.com/kizu-lang/kgrep
version=${KGREP_VERSION:-}
destination=${KGREP_INSTALL_DIR:-$HOME/.local/bin}
system=$(uname -s)
machine=$(uname -m)
if [ "$system" = Darwin ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null || true)" = 1 ]; then machine=arm64; fi
case "$system/$machine" in
    Darwin/arm64|Darwin/aarch64) target=darwin-arm64 ;;
    Linux/x86_64|Linux/amd64)
        target=linux-amd64
        if [ "${KGREP_CPU:-auto}" != baseline ] && [ -r /proc/cpuinfo ]; then
            flags=$(sed -n 's/^flags[[:space:]]*: //p' /proc/cpuinfo | head -n 1)
            compatible=1
            for flag in avx avx2 bmi1 bmi2 f16c fma lzcnt movbe xsave; do
                case " $flags " in *" $flag "*) ;; *) compatible=0 ;; esac
            done
            if [ "$compatible" = 1 ]; then target=linux-amd64-v3; fi
        fi
        ;;
    Linux/aarch64|Linux/arm64) target=linux-arm64 ;;
    *) echo "kgrep: unsupported platform $system/$machine" >&2; exit 1 ;;
esac
if ! command -v curl >/dev/null 2>&1; then echo 'kgrep: curl is required to download the release' >&2; exit 1; fi
if [ -z "$version" ]; then
    latest=$(curl -fLSs -I -o /dev/null -w '%{url_effective}' "$base/releases/latest")
    version=${latest##*/}
fi
case "$version" in v[0-9]*) ;; [0-9]*) version=v$version ;; *) echo 'kgrep: invalid KGREP_VERSION' >&2; exit 1 ;; esac
case "$version" in *[!a-zA-Z0-9._-]*) echo 'kgrep: invalid KGREP_VERSION' >&2; exit 1 ;; esac
temporary=$(mktemp -d "${TMPDIR:-/tmp}/kgrep-install.XXXXXXXX")
trap 'rm -rf "$temporary"' EXIT HUP INT TERM
archive=kgrep-$version-$target.tar.gz
release=$base/releases/download/$version
curl -fLSs --retry 3 -o "$temporary/$archive" "$release/$archive"
curl -fLSs --retry 3 -o "$temporary/SHA256SUMS.txt" "$release/SHA256SUMS.txt"
expected=$(awk -v file="$archive" '$2 == file || $2 == "*" file { print $1 }' "$temporary/SHA256SUMS.txt")
case "$expected" in ''|*[!a-fA-F0-9]*) echo 'kgrep: missing or invalid release checksum' >&2; exit 1 ;; esac
if [ "${#expected}" -ne 64 ]; then echo 'kgrep: invalid release checksum length' >&2; exit 1; fi
if command -v sha256sum >/dev/null 2>&1; then actual=$(sha256sum "$temporary/$archive" | awk '{print $1}');
elif command -v shasum >/dev/null 2>&1; then actual=$(shasum -a 256 "$temporary/$archive" | awk '{print $1}');
else echo 'kgrep: sha256sum or shasum is required' >&2; exit 1; fi
if [ "$actual" != "$expected" ]; then echo 'kgrep: SHA-256 verification failed' >&2; exit 1; fi
tar -xzf "$temporary/$archive" -C "$temporary" kgrep
mkdir -p "$destination"
install -m 755 "$temporary/kgrep" "$destination/kgrep"
printf 'Installed %s to %s/kgrep\n' "$version" "$destination"
case ":$PATH:" in *":$destination:"*) ;; *) printf 'Add this directory to PATH: %s\n' "$destination" ;; esac
