#!/usr/bin/env python3
"""Differential verification of src/unicode.kizu, src/encoding.kizu and src/decompress.kizu.

Builds tests/wave1/driver.kizu together with the three standalone modules and checks
them against independent ground truth:

* unicode:    Python unicodedata (every codepoint) and, when available, ripgrep's
              Unicode classes (\\p{..}, \\w, \\d, \\s, (?i) folding) over every scalar.
* encoding:   Python codecs (UTF-16LE/BE, Latin-1, WHATWG Windows-1252) at many
              chunk sizes, and ripgrep -E when available.
* decompress: real files produced by the system gzip, bzip2, xz, zstd and lz4 tools.

Usage: scripts/test_wave1_compat.py [--kizu PATH] [--strict]
--strict fails instead of skipping when rg or a compression tool is missing.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = "v0.35.0"
GC = ["Lu", "Ll", "Lt", "Lm", "Lo", "Mn", "Mc", "Me", "Nd", "Nl", "No", "Pc", "Pd", "Ps", "Pe",
      "Pi", "Pf", "Po", "Sm", "Sc", "Sk", "So", "Zs", "Zl", "Zp", "Cc", "Cf", "Cs", "Co", "Cn"]
GC_GROUPS = {"L": GC[0:5], "M": GC[5:8], "N": GC[8:11], "P": GC[11:18], "S": GC[18:22],
             "Z": GC[22:25], "C": GC[25:30], "LC": GC[0:3]}
UNICODE_16_GC_CHANGES = {0x1171E}
SURROGATES = range(0xD800, 0xE000)
HAYSTACK_SKIP = {0x0A, 0x0D}


class Checks:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.counts: dict[str, int] = {}

    def ok(self, area: str, count: int = 1) -> None:
        self.counts[area] = self.counts.get(area, 0) + count

    def fail(self, message: str) -> None:
        if len(self.failures) < 200:
            print("FAIL", message)
        self.failures.append(message)

    def expect(self, area: str, condition: bool, message: str) -> None:
        if condition:
            self.ok(area)
        else:
            self.fail(f"{area}: {message}")


def find_kizu(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    if os.environ.get("KGREP_KIZU"):
        return Path(os.environ["KGREP_KIZU"])
    found = shutil.which("kizu")
    if found:
        return Path(found)
    cache = Path(os.environ.get("KGREP_TOOLCHAIN_CACHE") or Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "kgrep-toolchain")
    for candidate in sorted((cache / VERSION).glob("kizu-*/bin/kizu")):
        return candidate
    raise SystemExit("kizu not found; pass --kizu or run scripts/check.sh first")


def build_driver(kizu: Path, work: Path) -> Path:
    package = work / "pkg"
    (package / "src").mkdir(parents=True)
    (package / "kizu.toml").write_text('[package]\nname = "wave1driver"\nversion = "0.0.0"\n\n[modules]\npaths = ["src"]\n')
    for name in ("unicode.kizu", "unicode_tables.kizu", "encoding.kizu", "decompress.kizu"):
        shutil.copy(ROOT / "src" / name, package / "src" / name)
    shutil.copy(ROOT / "tests" / "wave1" / "driver.kizu", package / "src" / "driver.kizu")
    env = dict(os.environ)
    env.setdefault("KIZU_LIB_DIR", str(kizu.parent.parent / "lib" / "kizu"))
    binary = work / ("driver.exe" if os.name == "nt" else "driver")
    subprocess.run([str(kizu), "build", "--target", "native", "--opt", "-o", str(binary), str(package)], check=True, env=env)
    return binary


def run(binary: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([str(binary), *args], capture_output=True)


def ranges_to_set(fields: list[str]) -> set[int]:
    members: set[int] = set()
    for item in fields:
        lo, hi = item.split("-")
        members.update(range(int(lo, 16), int(hi, 16) + 1))
    return members


def rg_set(rg: str, haystack: Path, pattern: str) -> set[int] | None:
    result = subprocess.run([rg, "--no-filename", "-N", "--no-config", "-a", "-o", "^[0-9a-f]+ " + pattern + "$", str(haystack)],
                            capture_output=True)
    if result.returncode == 2:
        return None
    return {int(line.split(b" ", 1)[0], 16) for line in result.stdout.splitlines()}


def check_unicode(checks: Checks, driver: Path, rg: str | None, work: Path) -> None:
    dump = run(driver, "unicode-dump")
    assert dump.returncode == 0, dump.stderr
    rows = dump.stdout.decode().splitlines()
    assert len(rows) == 0x110000
    gc_of = [0] * 0x110000
    script_of = [0] * 0x110000
    flags = [""] * 0x110000
    fold = [0] * 0x110000
    classes: list[set[int]] = [set()] * 0x110000
    for cp, row in enumerate(rows):
        fields = row.split()
        gc_of[cp] = int(fields[0], 16)
        script_of[cp] = int(fields[1], 16)
        flags[cp] = fields[2]
        fold[cp] = int(fields[3], 16)
        classes[cp] = {int(item, 16) for item in fields[4:]}
    by_fold: dict[int, set[int]] = {}
    for cp in range(0x110000):
        by_fold.setdefault(fold[cp], set()).add(cp)
    python_unicode = tuple(int(part) for part in unicodedata.unidata_version.split("."))
    comparable = (15, 0, 0) <= python_unicode <= (16, 0, 0)
    if not comparable:
        print(f"SKIP unicodedata differential (Python has Unicode {unicodedata.unidata_version}, tables are 16.0.0)")
    for cp in range(0x110000):
        char = chr(cp)
        category = unicodedata.category(char) if comparable else "Cn"
        if category != "Cn" and cp not in UNICODE_16_GC_CHANGES:
            checks.expect("unicode.gc-vs-unicodedata", GC[gc_of[cp]] == category, f"U+{cp:04X} gc {GC[gc_of[cp]]} != {category}")
            checks.expect("unicode.digit-vs-unicodedata", (flags[cp][1] == "1") == (category == "Nd"), f"U+{cp:04X} digit")
            if cp not in SURROGATES:
                folded = char.casefold()
                if len(folded) == 1:
                    checks.expect("unicode.fold-vs-casefold", fold[cp] == ord(folded), f"U+{cp:04X} fold {fold[cp]:X} != {ord(folded):X}")
        expected_class = by_fold[fold[cp]] if fold[cp] != cp or len(by_fold[cp]) > 1 else {cp}
        if cp < 0x80 and not chr(cp).isalpha():
            expected_class = {cp}
        checks.expect("unicode.fold-class-closure", classes[cp] == expected_class, f"U+{cp:04X} class {sorted(classes[cp])} != {sorted(expected_class)}")
    specials = {0x6B: {0x6B, 0x4B, 0x212A}, 0x4B: {0x6B, 0x4B, 0x212A}, 0x212A: {0x6B, 0x4B, 0x212A},
                0x73: {0x73, 0x53, 0x17F}, 0x17F: {0x73, 0x53, 0x17F}, 0x3C3: {0x3C3, 0x3A3, 0x3C2},
                0xDF: {0xDF, 0x1E9E}, 0x130: {0x130}, 0x131: {0x131}, 0x3B8: {0x3B8, 0x398, 0x3D1, 0x3F4},
                0x3B9: {0x3B9, 0x399, 0x345, 0x1FBE}, 0x410: {0x410, 0x430}, 0xC9: {0xC9, 0xE9}, 0x65E5: {0x65E5},
                0x1F600: {0x1F600}, 0x10400: {0x10400, 0x10428}}
    for cp, members in specials.items():
        checks.expect("unicode.fold-specials", classes[cp] == members, f"U+{cp:04X} class {sorted(classes[cp])}")
    for cp, value in ((0x41, 0x61), (0x212A, 0x6B), (0x17F, 0x73), (0x3C2, 0x3C3), (0x1E9E, 0xDF), (0x130, 0x130), (0xC0, 0xE0)):
        checks.expect("unicode.fold-specials", fold[cp] == value, f"simple_case_fold(U+{cp:04X}) = {fold[cp]:X}")
    script_names = run(driver, "script-names").stdout.decode().split()
    universe = {cp for cp in range(0x110000) if cp not in SURROGATES and cp not in HAYSTACK_SKIP}
    if rg is None:
        print("SKIP unicode ripgrep differential (rg not found)")
    haystack = work / "codepoints.txt"
    with open(haystack, "w", encoding="utf-8") as handle:
        for cp in range(0x110000):
            if cp in SURROGATES or cp in HAYSTACK_SKIP:
                continue
            handle.write(f"{cp:x} {chr(cp)}\n")
    queries: list[tuple[str, set[int]]] = []
    for index, name in enumerate(GC):
        queries.append((name, {cp for cp in universe if gc_of[cp] == index}))
    for group, members in GC_GROUPS.items():
        ids = {GC.index(name) for name in members}
        queries.append((group, {cp for cp in universe if gc_of[cp] in ids}))
    for index, name in enumerate(script_names):
        queries.append((name, {cp for cp in universe if script_of[cp] == index}))
    queries.append(("Alphabetic", {cp for cp in universe if flags[cp][3] == "1"}))
    queries.append(("Uppercase", {cp for cp in universe if flags[cp][4] == "1"}))
    queries.append(("Lowercase", {cp for cp in universe if flags[cp][5] == "1"}))
    variants = [("lowercase_letter", "Ll"), ("Lowercase Letter", "Ll"), ("isLu", "Lu"), ("gc=Lu", "Lu"),
                ("General_Category=Nd", "Nd"), ("sc=Greek", "Greek"), ("Script=Grek", "Greek"), ("Hira", "Hiragana"),
                ("Kana", "Katakana"), ("Hani", "Han"), ("Hang", "Hangul"), ("Zyyy", "Common"), ("Zinh", "Inherited"),
                ("Qaai", "Inherited"), ("letter", "L"), ("punct", "P"), ("digit", "Nd"), ("Decimal_Number", "Nd"),
                ("Combining_Mark", "M"), ("Separator", "Z"), ("Symbol", "S"), ("Number", "N"), ("Punctuation", "P"),
                ("Other", "C"), ("Cased_Letter", "LC"), ("Upper", "Uppercase"), ("Lower", "Lowercase"),
                ("Alpha", "Alphabetic"), ("Latn", "Latin"), ("cyrl", "Cyrillic"), ("ARAB", "Arabic"), ("Hebr", "Hebrew"),
                ("Deva", "Devanagari"), ("Thai", "Thai"), ("Format", "Cf"), ("cf", "Cf"), ("sc", "Sc"), ("lc", "LC"),
                ("Control", "Cc"), ("cntrl", "Cc"), ("Unassigned", "Cn"), ("Private_Use", "Co"), ("Space_Separator", "Zs")]
    names = {name: members for name, members in queries}
    extra_names = ["Cs", "Surrogate", "Zzzz", "Hrkt", "White_Space", "space", "WSpace", "ASCII", "ASCII_Hex_Digit", "AHex", "Any", "Assigned", "Join_Control", "Word",
                   "NoSuchProperty", "scx=Greek", "gc=Greek", "sc=Lu"]
    all_names = [name for name, _ in queries] + [variant for variant, _ in variants] + extra_names

    def our_set(name: str) -> tuple[str, set[int] | None]:
        output = run(driver, "unicode-props", name).stdout.decode().rstrip("\n")
        tokens = output[len(name):].split()
        if tokens == ["none"]:
            return name, None
        return name, ranges_to_set(tokens[1:]) & universe

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        ours = dict(pool.map(our_set, all_names))
    for name, members in queries:
        if name in ("Cs", "Unknown", "Katakana_Or_Hiragana"):
            continue
        checks.expect("unicode.props-vs-dump", ours.get(name) == members, f"\\p{{{name}}} ranges disagree with per-codepoint lookup")
    for variant, canonical in variants:
        checks.expect("unicode.name-aliases", ours.get(variant) == names.get(canonical, ours.get(canonical)), f"\\p{{{variant}}} != \\p{{{canonical}}}")
    for rejected in ("NoSuchProperty", "scx=Greek", "gc=Greek", "sc=Lu"):
        checks.expect("unicode.name-aliases", ours.get(rejected, 1) is None, f"{rejected} must be rejected")
    if rg is None:
        return
    rg_queries = [(name, f"\\p{{{name}}}", ours.get(name)) for name, _ in queries if ours.get(name) is not None]
    rg_queries += [(variant, f"\\p{{{variant}}}", ours.get(variant)) for variant, _ in variants]
    for rejected in ("Cs", "Surrogate", "Unknown", "Zzzz", "Katakana_Or_Hiragana", "Hrkt"):
        checks.expect("unicode.rg-rejected-names", ours.get(rejected, 1) is None and rg_set(rg, haystack, f"\\p{{{rejected}}}") is None, f"{rejected} must be rejected like ripgrep")
    rg_queries += [(name, f"\\p{{{name}}}", ours.get(name)) for name in ("White_Space", "space", "WSpace", "ASCII", "ASCII_Hex_Digit", "AHex", "Any", "Assigned", "Join_Control")]
    rg_queries += [("\\w", "\\w", {cp for cp in universe if flags[cp][0] == "1"}),
                   ("\\d", "\\d", {cp for cp in universe if flags[cp][1] == "1"}),
                   ("\\s", "\\s", {cp for cp in universe if flags[cp][2] == "1"})]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda query: (query, rg_set(rg, haystack, query[1])), rg_queries))
    for (name, pattern, expected), actual in results:
        if actual is None:
            checks.fail(f"unicode.rg: rg rejected {pattern}")
            continue
        if expected != actual:
            extra = sorted((expected or set()) - actual)[:5]
            missing = sorted(actual - (expected or set()))[:5]
            checks.fail(f"unicode.rg: {pattern} differs from ripgrep; ours-only {[hex(c) for c in extra]} rg-only {[hex(c) for c in missing]}")
        else:
            checks.ok("unicode.rg-property-sets")
    word = rg_set(rg, haystack, "\\p{Word}")
    checks.expect("unicode.rg-property-sets", word is None, "ripgrep unexpectedly accepts \\p{Word}")
    fold_haystack = work / "fold.txt"
    participants = sorted({cp for cp in universe if len(classes[cp]) > 1})
    with open(fold_haystack, "w", encoding="utf-8") as handle:
        for cp in participants:
            handle.write(f"{cp:x} {chr(cp)}\n")
        for cp in range(0x20, 0x7F):
            if cp not in classes[cp] or len(classes[cp]) == 1:
                handle.write(f"{cp:x} {chr(cp)}\n")
    representatives = sorted({min(classes[cp]) for cp in participants})

    def fold_query(rep: int) -> tuple[int, set[int] | None]:
        char = chr(rep)
        escaped = "\\x{%x}" % rep
        return rep, rg_set(rg, fold_haystack, "(?i:" + escaped + ")")

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for rep, actual in pool.map(fold_query, representatives):
            checks.expect("unicode.rg-case-fold-classes", actual == classes[rep], f"(?i)U+{rep:04X}: rg {sorted(actual or [])} ours {sorted(classes[rep])}")


def utf8_reference(data: bytes) -> list[tuple[int, int]]:
    steps = []
    at = 0
    while at < len(data):
        for width in (1, 2, 3, 4):
            try:
                text = data[at:at + width].decode("utf-8")
            except UnicodeDecodeError:
                continue
            if len(text) == 1:
                steps.append((ord(text), width))
                break
        else:
            steps.append((0xFFFD, 1))
            width = 1
        at += steps[-1][1]
    return steps


def check_utf8(checks: Checks, driver: Path, work: Path) -> None:
    rng = random.Random(20261212)
    samples = [
        "kgrep 日本語のテキスト Ελληνικά Кириллица 😀👍🏽 é Å ß ẞ İ ı K ſ".encode(),
        b"", b"plain ascii only " * 9,
        b"\xc0\x80\xe0\x80\x80\xed\xa0\x80\xf4\x90\x80\x80\xf8\x88\x80\x80\x80\xff\xfe",
        b"ok\xe3\x81\xe3\x81\x82\x80\x80\xf0\x9f\x98", b"\xe2\x82\xac\xc2\xa2\xf0\x90\x8d\x88",
    ]
    alphabet = [b"a", b"\xc3\xa9", b"\xe6\x97\xa5", b"\xf0\x9f\x98\x80", b"\x80", b"\xc3", b"\xe6\x97", b"\xff", b"\xed\xa0\x80"]
    for _ in range(300):
        samples.append(b"".join(rng.choice(alphabet) for _ in range(rng.randint(0, 40))))
    for _ in range(100):
        samples.append(bytes(rng.randrange(256) for _ in range(rng.randint(0, 64))))
    samples.append(b"x" * 200 + "é".encode() + b"y" * 50)
    path = work / "utf8.bin"
    for data in samples:
        path.write_bytes(data)
        result = run(driver, "utf8-walk", str(path))
        lines = result.stdout.decode().split("\n")
        checks.expect("utf8.ascii-chunk", (lines[0] == "1") == all(b < 0x80 for b in data), f"ascii flag for {data[:20]!r}")
        forward = [(int(cp, 16), int(width, 16)) for cp, width in (item.split(":") for item in lines[1].split())]
        checks.expect("utf8.decode-vs-codecs", forward == utf8_reference(data), f"decode mismatch for {data[:40]!r}")
        backward = [int(item, 16) for item in lines[2].split()]
        boundaries = [0]
        for _, width in forward:
            boundaries.append(boundaries[-1] + width)
        try:
            data.decode("utf-8")
            valid = True
        except UnicodeDecodeError:
            valid = False
        if valid:
            checks.expect("utf8.prev-start", backward == list(reversed(boundaries[:-1])), f"prev_start walk for {data[:40]!r}")
        else:
            previous = len(data)
            good = True
            for start in backward:
                if not (start < previous and (previous - start == 1 or utf8_reference(data[start:previous]) == [utf8_reference(data[start:])[0]])):
                    good = False
                previous = start
            checks.expect("utf8.prev-start", good and (not data or backward[-1] == 0), f"prev_start walk for {data[:40]!r}")


def cp1252_decode(data: bytes) -> str:
    return "".join(bytes([b]).decode("cp1252") if b not in (0x81, 0x8D, 0x8F, 0x90, 0x9D) else chr(b) for b in data)


def expected_transcode(label: str, data: bytes) -> bytes:
    if label == "none":
        return data
    if data.startswith(b"\xff\xfe"):
        return data[2:].decode("utf-16-le", "replace").encode()
    if data.startswith(b"\xfe\xff"):
        return data[2:].decode("utf-16-be", "replace").encode()
    rest = data[3:] if data.startswith(b"\xef\xbb\xbf") else data
    if label == "auto":
        return rest
    if label == "utf-8":
        return rest.decode("utf-8", "replace").encode()
    if label in ("utf-16", "utf-16le"):
        return rest.decode("utf-16-le", "replace").encode()
    if label == "utf-16be":
        return rest.decode("utf-16-be", "replace").encode()
    if label == "latin1":
        return rest.decode("latin-1").encode()
    if label == "windows-1252":
        return cp1252_decode(rest).encode()
    raise AssertionError(label)


def check_encoding(checks: Checks, driver: Path, rg: str | None, work: Path) -> None:
    text = "kgrep 日本語 Ελληνικά Кириллица 😀 👍🏽 𝄞 é́ ß\nsecond line ẞ İ ı\n"
    cases: list[tuple[str, bytes, list[str]]] = [
        ("utf16le-bom", b"\xff\xfe" + text.encode("utf-16-le"), ["auto", "utf-8", "utf-16", "utf-16le", "utf-16be", "latin1", "windows-1252", "none"]),
        ("utf16be-bom", b"\xfe\xff" + text.encode("utf-16-be"), ["auto", "utf-16", "utf-16be", "utf-16le", "none"]),
        ("utf16le-raw", text.encode("utf-16-le"), ["utf-16", "utf-16le", "auto"]),
        ("utf16be-raw", text.encode("utf-16-be"), ["utf-16be"]),
        ("utf8-bom", b"\xef\xbb\xbf" + text.encode(), ["auto", "utf-8", "utf-16le", "latin1", "none"]),
        ("utf8-raw", text.encode(), ["auto", "utf-8"]),
        ("utf8-invalid", b"a\x80b\xe3\x81c\xf0\x9f\x98\xed\xa0\x80\xc0\xaf\xf4\x90\x80\x80\xe6\x97\xa5\xff\n", ["auto", "utf-8", "utf-16le", "windows-1252"]),
        ("utf8-bom-invalid", b"\xef\xbb\xbfa\x80b\xe3\x81\n", ["auto", "utf-8", "utf-16be", "windows-1252", "none"]),
        ("utf8-tail", b"ok\xf0\x9f\x98", ["utf-8"]),
        ("unpaired-high", b"\xff\xfe" + b"A\x00\x3d\xd8B\x00\x3d\xd8\x3d\xd8\x00\xde\n\x00", ["auto", "utf-16le"]),
        ("unpaired-low", b"\xff\xfe" + b"\x00\xdcA\x00\x00\xdc\x00\xdc\n\x00", ["auto"]),
        ("high-at-eof", b"\xff\xfeA\x00\x3d\xd8", ["auto"]),
        ("odd-tail", b"\xff\xfeA\x00B", ["auto"]),
        ("high-odd-tail", b"\xff\xfeA\x00\x3d\xd8\x00", ["auto"]),
        ("be-unpaired", b"\xfe\xff\xd8\x3d\x00A\xdc\x00\x00\n", ["auto"]),
        ("all-bytes", bytes(range(256)), ["latin1", "windows-1252", "none", "auto"]),
        ("cp1252-high", bytes(range(0x80, 0xA0)) * 3 + b"\n", ["windows-1252", "latin1"]),
        ("tiny-1", b"\xff", ["auto", "utf-16le", "windows-1252"]),
        ("tiny-2", b"\xff\xfe", ["auto", "utf-16le"]),
        ("tiny-ef-bb", b"\xef\xbb", ["auto", "utf-16le"]),
        ("empty", b"", ["auto", "utf-16le", "latin1"]),
    ]
    path = work / "enc.bin"
    for name, data, labels in cases:
        path.write_bytes(data)
        for label in labels:
            expected = expected_transcode(label, data)
            for chunk in (0, 1, 2, 3, 4, 5, 7, 13, 4096):
                result = run(driver, "transcode", label, str(chunk), str(path))
                checks.expect("encoding.vs-python-codecs", result.returncode == 0 and result.stdout == expected,
                              f"{name} -E {label} chunk {chunk}: {result.stdout[:60]!r} != {expected[:60]!r}")
            if rg and label not in ("latin1",) and data:
                reference = subprocess.run([rg, "--no-config", "-a", "-N", "--no-filename", "-E", label, "", str(path)], capture_output=True).stdout
                expected_rg = expected if expected.endswith(b"\n") or not expected else expected + b"\n"
                checks.expect("encoding.vs-ripgrep", reference == expected_rg, f"{name} -E {label}: rg {reference[:60]!r} != {expected_rg[:60]!r}")
    for label, value in (("UTF-8", "utf8"), (" utf16 ", "utf16"), ("UTF-16LE", "utf16le"), ("csUnicode", "utf16le"),
                         ("UnicodeFFFE", "utf16be"), ("ISO-8859-1", "latin1"), ("l1", "latin1"), ("CP1252", "cp1252"),
                         ("us-ascii", "cp1252"), ("none", "none"), ("auto", "auto")):
        result = run(driver, "transcode", label, "0", str(path))
        checks.expect("encoding.labels", result.returncode == 0, f"label {label!r} rejected")
    for label in ("utf-32", "shift_jis", "", "latin9x"):
        result = run(driver, "transcode", label, "0", str(path))
        checks.expect("encoding.labels", result.returncode != 0, f"label {label!r} accepted")


TOOLS = {
    "gzip": [["gzip", "-c", "-1"], ["gzip", "-c", "-9"]],
    "bzip2": [["bzip2", "-c", "-1"], ["bzip2", "-c", "-9"]],
    "xz": [["xz", "-c", "-0"], ["xz", "-c", "-6"], ["xz", "-c", "--check=crc32"], ["xz", "-c", "--check=none"],
           ["xz", "-c", "--check=sha256"], ["xz", "-c", "--x86", "--lzma2=preset=1"], ["xz", "-c", "--delta=dist=4", "--lzma2"],
           ["xz", "-c", "-1", "--block-size=65536"], ["xz", "-c", "-9e", "-T2"]],
    "zstd": [["zstd", "-q", "-c", "-1"], ["zstd", "-q", "-c", "-19"], ["zstd", "-q", "-c", "--no-check"],
             ["zstd", "-q", "-c", "-3", "--long=24"], ["zstd", "-q", "-c", "--ultra", "-22"]],
    "lz4": [["lz4", "-q", "-c"], ["lz4", "-q", "-c", "-9"], ["lz4", "-q", "-c", "-BD"], ["lz4", "-q", "-c", "--no-frame-crc"],
            ["lz4", "-q", "-c", "-B4", "-BX"], ["lz4", "-q", "-c", "-l"], ["lz4", "-q", "-c", "--content-size"]],
}


def check_decompress(checks: Checks, driver: Path, strict: bool, work: Path) -> None:
    rng = random.Random(8878)
    corpus = b"".join(path.read_bytes() for path in sorted((ROOT / "src").glob("*.kizu")) if path.name != "unicode_tables.kizu")
    inputs = {
        "empty": b"",
        "tiny": b"a\n",
        "text": corpus,
        "repetitive": b"a" * 3_000_000 + b"xyz" * 100_000 + b"\n",
        "random": rng.randbytes(1_000_000),
        "multiblock": b"".join(corpus[:200_000] + rng.randbytes(50_000) for _ in range(12)),
        "runs": b"".join(bytes([rng.randrange(256)]) * rng.randint(1, 600) for _ in range(20_000)),
    }
    for tool, variants in TOOLS.items():
        if shutil.which(tool) is None:
            if strict:
                checks.fail(f"decompress: {tool} not installed")
            else:
                print(f"SKIP decompress {tool} (tool not installed)")
            continue
        for argv in variants:
            label = " ".join(argv)
            compressed = {}
            for name, data in inputs.items():
                if name in ("multiblock", "repetitive") and argv[-1] in ("-9e", "-22", "-19", "-T2") and tool in ("xz", "zstd"):
                    continue
                produced = subprocess.run(argv, input=data, capture_output=True, check=True).stdout
                compressed[name] = produced
                path = work / f"{tool}.{name}.bin"
                path.write_bytes(produced)
                result = run(driver, "decompress", str(path))
                checks.expect(f"decompress.{tool}", result.returncode == 0 and result.stdout == data,
                              f"{label} {name}: rc {result.returncode} {result.stderr.decode().strip()} size {len(result.stdout)} != {len(data)}")
            if "text" in compressed and "tiny" in compressed:
                path = work / f"{tool}.concat.bin"
                path.write_bytes(compressed["text"] + compressed["tiny"] + compressed["empty"])
                result = run(driver, "decompress", str(path))
                checks.expect(f"decompress.{tool}.concatenated", result.returncode == 0 and result.stdout == inputs["text"] + inputs["tiny"],
                              f"{label} concatenated: rc {result.returncode} {result.stderr.decode().strip()}")
                blob = compressed["text"]
                path = work / f"{tool}.truncated.bin"
                for cut in (len(blob) // 2, len(blob) - 1, 7):
                    path.write_bytes(blob[:cut])
                    result = run(driver, "decompress", str(path))
                    checks.expect(f"decompress.{tool}.truncated", result.returncode == 3,
                                  f"{label} truncated at {cut}: rc {result.returncode} {result.stderr!r}")
                for trial in range(12):
                    corrupt = bytearray(blob)
                    position = rng.randrange(len(corrupt) // 4, len(corrupt))
                    corrupt[position] ^= 1 << rng.randrange(8)
                    path.write_bytes(bytes(corrupt))
                    result = run(driver, "decompress", str(path))
                    checked = not (tool == "zstd" and "--no-check" in argv) and not (tool == "xz" and "--check=none" in argv) and not (tool == "lz4" and "--no-frame-crc" in argv) and not (tool == "lz4" and "-l" in argv)
                    good = result.returncode == 3 or (result.returncode == 0 and (result.stdout == inputs["text"] or not checked))
                    checks.expect(f"decompress.{tool}.corrupt", good, f"{label} bit flip at {position}: rc {result.returncode} {result.stderr!r}")
                path = work / f"{tool}.limit.bin"
                path.write_bytes(blob)
                result = run(driver, "decompress", str(path), "1000")
                checks.expect(f"decompress.{tool}.limit", result.returncode == 3 and (b"LimitExceeded" in result.stderr or tool == "gzip"),
                              f"{label} limit: rc {result.returncode} {result.stderr!r}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kizu")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    kizu = find_kizu(args.kizu)
    rg = shutil.which("rg")
    if rg is None and args.strict:
        raise SystemExit("--strict requires rg")
    checks = Checks()
    with tempfile.TemporaryDirectory(prefix="kgrep-wave1-") as temporary:
        work = Path(temporary)
        driver = build_driver(kizu, work)
        check_unicode(checks, driver, rg, work)
        check_utf8(checks, driver, work)
        check_encoding(checks, driver, rg, work)
        check_decompress(checks, driver, args.strict, work)
    for area in sorted(checks.counts):
        print(f"PASS {area}: {checks.counts[area]}")
    if checks.failures:
        print(f"FAIL {len(checks.failures)} wave 1 compatibility checks failed")
        return 1
    print(f"PASS wave 1 compatibility: {sum(checks.counts.values())} checks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
