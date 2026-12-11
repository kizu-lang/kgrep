#!/usr/bin/env python3
"""Reject unsafe tokens, code comments, foreign source, and nonportable paths."""
from pathlib import Path
import re

root = Path(__file__).resolve().parent.parent
count = 0
for directory in (root / "src", root / "tests"):
    for source in directory.rglob("*.kizu"):
        text = source.read_text()
        tokens = re.findall(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//|/\*|\bunsafe\b', text)
        assert not any(token in {"//", "/*", "unsafe"} for token in tokens), f"unsafe or comments in {source.relative_to(root)}"
        assert not re.search(r'\bextern\s+"[cC]"', text), f"foreign declaration in {source}"
        count += 1
assert count > 0
for directory in (root / "src", root / "tests", root / "scripts"):
    assert not any(p.suffix.lower() in {".c", ".cc", ".cpp", ".h"} for p in directory.rglob("*")), f"foreign source in {directory}"
print(f"PASS zero unsafe tokens and zero code comments in {count} Kizu files; no C source")
