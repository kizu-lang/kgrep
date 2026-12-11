#!/usr/bin/env python3
"""Generate src/unicode_tables.kizu from pinned Unicode 16.0.0 UCD files.

Usage: scripts/gen_unicode_tables.py [--check] [--ucd DIR]

The UCD files are downloaded once into $KGREP_UCD_CACHE (default
~/.cache/kgrep-unicode/16.0.0) and verified against pinned SHA-256 digests, so
the generated file is byte-for-byte reproducible. --check regenerates in memory
and fails if src/unicode_tables.kizu differs.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
import urllib.request
from pathlib import Path

UNICODE_VERSION = "16.0.0"
PINNED = {
    "UnicodeData.txt": "ff58e5823bd095166564a006e47d111130813dcf8bf234ef79fa51a870edb48f",
    "Scripts.txt": "9e88f0a677df47311106340be8ede2ecdacd9c1c931831218d2be6d5508e0039",
    "PropList.txt": "53d614508e2a0b2305a8aa21cd60d993de9326cdf65993660dfcce4503548583",
    "DerivedCoreProperties.txt": "39d35161f2954497f69e08bdb9e701493f476a3d30222de20028feda36c1dabd",
    "CaseFolding.txt": "6f1f9c588eb4a5c718d9e8f93b782685e5c7fec872cf05e8e6878053599e09bb",
    "PropertyValueAliases.txt": "440fd3e5460b9bfe31da67b6f923992e1989d31fe2ed91e091c4b8f8e2620bf9",
    "PropertyAliases.txt": "33a9f2266ad6b8e8de05c0ea3dfac411ac62cf8839ff1c94057471e4c5f6a2b3",
}
ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "src" / "unicode_tables.kizu"

GC_MINOR = ["Lu", "Ll", "Lt", "Lm", "Lo", "Mn", "Mc", "Me", "Nd", "Nl", "No", "Pc", "Pd", "Ps", "Pe",
            "Pi", "Pf", "Po", "Sm", "Sc", "Sk", "So", "Zs", "Zl", "Zp", "Cc", "Cf", "Cs", "Co", "Cn"]
GC_MAJOR = ["L", "M", "N", "P", "S", "Z", "C", "LC"]
PROP_ALPHABETIC = 40
PROP_WHITE_SPACE = 41
PROP_ASCII = 42
PROP_ASCII_HEX = 43
PROP_WORD = 44
PROP_ANY = 45
PROP_ASSIGNED = 46
PROP_UPPERCASE = 47
PROP_LOWERCASE = 48
PROP_JOIN_CONTROL = 49
SCRIPT_BASE = 100
UNMATCHABLE_GC = {"Cs"}
UNMATCHABLE_SCRIPTS = {"Unknown", "Katakana_Or_Hiragana"}
BINARY_PROPS = {
    "Alphabetic": PROP_ALPHABETIC,
    "White_Space": PROP_WHITE_SPACE,
    "ASCII_Hex_Digit": PROP_ASCII_HEX,
    "Uppercase": PROP_UPPERCASE,
    "Lowercase": PROP_LOWERCASE,
    "Join_Control": PROP_JOIN_CONTROL,
}


def ucd_dir(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    base = os.environ.get("KGREP_UCD_CACHE") or str(Path.home() / ".cache" / "kgrep-unicode" / UNICODE_VERSION)
    return Path(base)


def fetch(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, digest in PINNED.items():
        path = directory / name
        if not path.exists():
            url = f"https://www.unicode.org/Public/{UNICODE_VERSION}/ucd/{name}"
            with urllib.request.urlopen(url) as response:
                data = response.read()
            path.with_suffix(".part").write_bytes(data)
            path.with_suffix(".part").rename(path)
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != digest:
            raise SystemExit(f"SHA-256 mismatch for {path}: {actual}")


def data_lines(path: Path):
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            yield [field.strip() for field in line.split(";")]


def parse_range(text: str) -> tuple[int, int]:
    if ".." in text:
        lo, hi = text.split("..")
        return int(lo, 16), int(hi, 16)
    value = int(text, 16)
    return value, value


def normalize(name: str) -> str:
    return "".join(ch.lower() for ch in name if ch not in " _-")


def load(directory: Path) -> dict:
    gc = ["Cn"] * 0x110000
    first = None
    for fields in data_lines(directory / "UnicodeData.txt"):
        cp = int(fields[0], 16)
        name, category = fields[1], fields[2]
        if name.endswith(", First>"):
            first = cp
            continue
        if name.endswith(", Last>"):
            for value in range(first, cp + 1):
                gc[value] = category
            continue
        gc[cp] = category

    value_aliases: dict[str, list[list[str]]] = {}
    for fields in data_lines(directory / "PropertyValueAliases.txt"):
        value_aliases.setdefault(fields[0], []).append(fields[1:])
    script_long = {}
    script_names = []
    for entry in value_aliases["sc"]:
        script_long[entry[0]] = entry[1]
        script_names.append(entry)
    longs = sorted({entry[1] for entry in script_names})
    longs.remove("Unknown")
    longs.insert(0, "Unknown")
    script_index = {name: index for index, name in enumerate(longs)}

    script = [0] * 0x110000
    for fields in data_lines(directory / "Scripts.txt"):
        lo, hi = parse_range(fields[0])
        index = script_index[fields[1]]
        for value in range(lo, hi + 1):
            script[value] = index

    binary: dict[str, set[int]] = {name: set() for name in BINARY_PROPS}
    for file in ("PropList.txt", "DerivedCoreProperties.txt"):
        for fields in data_lines(directory / file):
            if fields[1] in binary and len(fields) == 2:
                lo, hi = parse_range(fields[0])
                binary[fields[1]].update(range(lo, hi + 1))

    fold = {}
    for fields in data_lines(directory / "CaseFolding.txt"):
        if fields[1] in ("C", "S"):
            fold[int(fields[0], 16)] = int(fields[2], 16)

    property_names = set()
    for fields in data_lines(directory / "PropertyAliases.txt"):
        for alias in fields:
            property_names.add(normalize(alias))

    return {
        "gc": gc, "script": script, "scripts": longs, "script_index": script_index,
        "script_names": script_names, "value_aliases": value_aliases, "binary": binary,
        "fold": fold, "property_names": property_names,
    }


def runs(values: list[int]) -> list[tuple[int, int]]:
    result = []
    previous = None
    for cp, value in enumerate(values):
        if value != previous:
            result.append((cp, value))
            previous = value
    return result


def toggles(members: set[int]) -> list[int]:
    result = []
    inside = False
    for cp in range(0x110001):
        now = cp in members
        if now != inside:
            result.append(cp)
            inside = now
    return result


def cp3(value: int) -> bytes:
    return bytes([(value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF])


def literal(data: bytes) -> str:
    return '"' + "".join(f"\\x{byte:02x}" for byte in data) + '"'


def build_names(model: dict) -> list[tuple[str, int]]:
    names: dict[str, int] = {}
    blocked = set(model["property_names"]) - {"cf", "sc", "lc"}

    def add(alias: str, prop: int, override: bool = False) -> None:
        key = normalize(alias)
        if not key:
            return
        if key in names and not override:
            return
        names[key] = prop

    for alias, prop in (("any", PROP_ANY), ("assigned", PROP_ASSIGNED), ("ascii", PROP_ASCII)):
        add(alias, prop)
    for fields in model["value_aliases"]["gc"]:
        short = fields[0]
        if short in UNMATCHABLE_GC:
            continue
        if short in GC_MINOR:
            prop = GC_MINOR.index(short)
        elif short in GC_MAJOR:
            prop = 30 + GC_MAJOR.index(short)
        else:
            continue
        for alias in fields:
            if normalize(alias) in blocked:
                continue
            add(alias, prop)
    for fields in model["script_names"]:
        if fields[1] in UNMATCHABLE_SCRIPTS:
            continue
        prop = SCRIPT_BASE + model["script_index"][fields[1]]
        for alias in fields:
            if normalize(alias) in blocked:
                continue
            add(alias, prop)
    for fields in (["Alphabetic", "Alpha"], ["White_Space", "WSpace", "space"], ["ASCII_Hex_Digit", "AHex"],
                   ["Uppercase", "Upper"], ["Lowercase", "Lower"], ["Join_Control", "Join_C"]):
        prop = BINARY_PROPS[fields[0]]
        for alias in fields:
            add(alias, prop, override=True)
    add("word", PROP_WORD)
    return sorted(names.items())


def generate(model: dict) -> tuple[str, dict]:
    gc_ids = [GC_MINOR.index(value) for value in model["gc"]]
    gc_runs = runs(gc_ids)
    sc_runs = runs(model["script"])
    gc_bytes = b"".join(cp3(cp) + bytes([value]) for cp, value in gc_runs)
    sc_bytes = b"".join(cp3(cp) + bytes([value]) for cp, value in sc_runs)
    toggle_bytes = {name: b"".join(cp3(cp) for cp in toggles(model["binary"][name])) for name in BINARY_PROPS}
    fold = model["fold"]
    fold_bytes = b"".join(cp3(src) + cp3(dst) for src, dst in sorted(fold.items()))
    reverse = sorted((dst, src) for src, dst in fold.items())
    reverse_bytes = b"".join(cp3(dst) + cp3(src) for dst, src in reverse)
    classes: dict[int, set[int]] = {}
    for src, dst in fold.items():
        classes.setdefault(dst, {dst}).add(src)
    widest = max(len(members) for members in classes.values())
    assert widest <= 4, widest
    for dst in classes:
        assert dst not in fold, f"fold target {dst:x} folds again"
    names = build_names(model)
    name_bytes = b"".join(bytes([len(key)]) + key.encode() + bytes([prop >> 8, prop & 0xFF]) for key, prop in names)
    script_display = b"".join(bytes([len(name)]) + name.encode() for name in model["scripts"])
    lines = [
        f'const uc_unicode_version = "{UNICODE_VERSION}";',
        f"const uc_script_count = {len(model['scripts'])};",
        f"fn uc_gc_runs() -> []u8 {{ return {literal(gc_bytes)}; }}",
        f"fn uc_sc_runs() -> []u8 {{ return {literal(sc_bytes)}; }}",
        f"fn uc_alphabetic() -> []u8 {{ return {literal(toggle_bytes['Alphabetic'])}; }}",
        f"fn uc_white_space() -> []u8 {{ return {literal(toggle_bytes['White_Space'])}; }}",
        f"fn uc_ascii_hex() -> []u8 {{ return {literal(toggle_bytes['ASCII_Hex_Digit'])}; }}",
        f"fn uc_uppercase() -> []u8 {{ return {literal(toggle_bytes['Uppercase'])}; }}",
        f"fn uc_lowercase() -> []u8 {{ return {literal(toggle_bytes['Lowercase'])}; }}",
        f"fn uc_join_control() -> []u8 {{ return {literal(toggle_bytes['Join_Control'])}; }}",
        f"fn uc_fold() -> []u8 {{ return {literal(fold_bytes)}; }}",
        f"fn uc_fold_reverse() -> []u8 {{ return {literal(reverse_bytes)}; }}",
        f"fn uc_names() -> []u8 {{ return {literal(name_bytes)}; }}",
        f"fn uc_script_names() -> []u8 {{ return {literal(script_display)}; }}",
    ]
    stats = {
        "gc_runs": len(gc_runs), "script_runs": len(sc_runs), "fold_pairs": len(fold), "names": len(names),
        "table_bytes": len(gc_bytes) + len(sc_bytes) + sum(len(v) for v in toggle_bytes.values())
        + len(fold_bytes) + len(reverse_bytes) + len(name_bytes) + len(script_display),
    }
    return "\n".join(lines) + "\n", stats


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--ucd")
    args = parser.parse_args()
    directory = ucd_dir(args.ucd)
    fetch(directory)
    text, stats = generate(load(directory))
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text() != text:
            print(f"FAIL {OUTPUT.relative_to(ROOT)} is stale; run scripts/gen_unicode_tables.py", file=sys.stderr)
            return 1
        print(f"PASS {OUTPUT.relative_to(ROOT)} reproduces from Unicode {UNICODE_VERSION} ({stats})")
        return 0
    OUTPUT.write_text(text)
    print(f"wrote {OUTPUT.relative_to(ROOT)} from Unicode {UNICODE_VERSION}: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
