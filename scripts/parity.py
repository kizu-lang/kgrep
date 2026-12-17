#!/usr/bin/env python3
"""Byte/exit-status differential tests, with independently recorded rg goldens."""
import argparse
import base64
import bz2
import gzip
import hashlib
import json
import lzma
import os
import re
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
BASE = ["--no-config", "--color", "never", "--no-heading", "--sort", "path"]
CASES = []
def case(name, *args, stdin=None, symlink=False, native_rg=True, posix_only=False, budget=None, repeat=1, pipes=()):
    CASES.append(dict(name=name, args=list(args), stdin=stdin, symlink=symlink, native_rg=native_rg, posix_only=posix_only or bool(pipes), budget=budget, repeat=repeat, pipes=dict(pipes)))

for name, flags in [
    ("literal", []), ("numbers", ["-n"]), ("filename", ["-H"]), ("no-filename", ["-I"]),
    ("ignore-case", ["-i"]), ("smart-case", ["-S"]), ("word", ["-w"]),
    ("invert", ["-v"]), ("only", ["-o"]), ("count", ["-c"]), ("count-matches", ["--count-matches"]),
    ("list", ["-l"]), ("without", ["--files-without-match"]), ("quiet", ["-q"]),
    ("after", ["-A2"]), ("before", ["-B2"]), ("context", ["-n", "-C2"]),
    ("max", ["-m1"]), ("max-zero", ["-m0"]), ("max-context", ["-m1", "-C1"]),
    ("column-offset", ["-n", "--column", "-b"]), ("only-offset", ["-o", "-b", "--column"]),
    ("vimgrep", ["--vimgrep"]), ("null", ["-0", "-H"]), ("null-list", ["-0", "-l"]),
    ("heading", ["--heading", "-n"]), ("json", ["--json"]),
]: case(name, *flags, "foo", "tree")
case("literal-fixed", "-F", "a.b", "tree")
case("line", "-x", "foo", "tree")
case("smart-uppercase", "-S", "Foo", "tree")
case("case-precedence", "-i", "-s", "Foo", "tree")
case("no-lines", "-nN", "foo", "tree")
case("multi", "-n", "-e", "foo", "-e", "struct", "tree")
case("multi-three", "-n", "fn |struct |enum ", "tree")
case("patterns", "-n", "-F", "-f", "patterns.txt", "tree")
case("regex", "-n", r"fn [a-z_]+\(", "tree")
case("alternation", "-o", "(?:foo|bar)+", "tree")
case("anchors", "-n", "^foo$", "tree")
case("bounded", "-o", r"[a-z]{2,4}", "tree")
case("shorthand", "-o", r"\b\w+\d\b", "tree")
case("negated", "-o", r"[^a-z\s]+", "tree")
case("lazy", "-o", r"f.*?o", "tree")
case("inline-case", "(?i)FOO", "tree")
case("empty", "-n", "", "tree")
case("empty-only", "-o", "a*", "tree")
case("empty-file", "foo", "empty")
case("no-final", "-n", "foo", "no-final")
case("crlf", "-n", "foo", "crlf")
case("crlf-anchor", "^foo$", "crlf")
case("hidden", "--hidden", "foo", "tree")
case("unrestricted", "-uu", "foo", "tree")
case("text", "-a", "foo", "binary")
case("binary-dir", "foo", "binary-tree")
case("binary-explicit", "foo", "binary")
case("binary-list", "-l", "foo", "binary")
case("ignore-default", "--files", "ignored")
case("ignore-none", "--files", "--no-ignore", "ignored")
case("ignore-dot", "--files", "--no-ignore-dot", "ignored")
case("ignore-vcs", "--files", "--no-ignore-vcs", "ignored")
case("glob", "-g", "*.rs", "foo", "tree")
case("negative-glob", "-g", "!*.rs", "foo", "tree")
case("iglob", "--iglob", "*.RS", "foo", "tree")
case("glob-override", "--files", "-g", "*.log", "ignored")
case("glob-double", "--files", "-g", "**/deep/**", "ignored")
case("type", "-t", "rust", "foo", "tree")
case("type-not", "-T", "rust", "foo", "tree")
case("files", "--files", "tree")
case("depth", "--files", "--max-depth", "1", "tree")
case("depth-zero", "--files", "--max-depth", "0", "tree")
case("reverse", "--files", "--sortr", "path", "tree")
case("stdin", "-n", "foo", "-", stdin="foo\nbar\nfoo foo\n")
case("stdin-only", "-o", "-b", "foo", "-", stdin="foo\nbar\nfoo foo\n")
case("gzip", "-z", "-n", "foo", "compressed.gz")
case("one-filesystem", "--one-file-system", "foo", "tree")
case("symlink", "-L", "--files", "links", symlink=True)
case("no-follow", "--files", "links", symlink=True)
case("no-match", "absent_needle", "tree")
case("bad-cli", "--unknown")
case("bad-regex", "[", "tree")
case("missing-file", "foo", "missing")
case("missing-value", "--regexp")
case("huge-line", "-c", "needle", "huge")
case("stream-offset", "-n", "-b", "needle", "stream")
case("stream-context", "-n", "-C2", "needle", "stream")
case("stream-list", "-l", "needle", "huge")
case("stream-quiet", "-q", "needle", "huge")
case("multiple-roots", "-n", "foo", "no-final", "crlf")

for name, flags in [
    ("color", []), ("color-prefixes", ["-n", "-H", "--column", "-b"]),
    ("color-heading", ["--heading", "-n", "-H"]), ("color-only", ["-o", "-n", "-H"]),
    ("color-list", ["-l"]), ("color-count", ["-c", "-H"]),
]: case(name, "--color", "always", *flags, "foo", "tree")
case("json-invalid-utf8", "--json", "foo", "invalid-utf8")
case("json-binary", "--json", "foo", "binary")
case("json-no-final", "--json", "foo", "no-final")
case("word-alternatives", "-wo", "foo|foobar", "tree")
case("word-fold-alternatives", "-iwo", "foo|foobar", "tree")
case("regex-count", "-c", "(?:foo|bar)+", "tree")
case("regex-quiet", "-q", "(?:foo|bar)+", "tree")
case("unknown-type", "-t", "unknown-type-name", "foo", "tree")
case("pattern-stdin", "-f", "-", "tree", stdin="foo\nstruct\n")
case("count-heading", "-c", "--heading", "foo", "tree")
case("list-context", "-l", "-C2", "foo", "tree")
case("quiet-precedence", "-q", "-l", "foo", "tree")
case("json-count", "--json", "-c", "foo", "tree")
case("count-json", "-c", "--json", "foo", "tree")
case("json-heading", "--json", "--heading", "foo", "tree")
case("empty-pattern-file", "-f", "empty", "tree")

PIPE_SMALL = b"+hi\nno\nhello world\n+again\nHELLO there\nworld hello\n"
PIPE_LARGE = b"".join((b"needle %06d hello\n" if i % 997 == 0 else b"filler line %06d padding text\n") % i for i in range(16000)) + b"tail needle"
PIPE_BINARY = b"hello one\n\x00binary hello\nhello two\n"
FD = "/dev/fd/63"
for name, flags in [
    ("plain", ["hello"]), ("numbers", ["-n", "hello"]), ("only", ["-o", "hello"]), ("count", ["-c", "hello"]),
    ("list", ["-l", "hello"]), ("without", ["--files-without-match", "hello"]), ("invert", ["-v", "hello"]),
    ("ignore-case", ["-i", "hello"]), ("word", ["-w", "hello"]), ("line", ["-x", "hello world"]), ("max", ["-m1", "hello"]),
    ("filename", ["-H", "hello"]), ("no-filename", ["-I", "hello"]), ("fixed", ["-F", "+"]), ("multiline", ["-U", r"hi\nno"]),
    ("regex", ["-n", "^\\+[a-z]+$"]), ("pike", ["-o", "(?:w|h)[a-z]{3,}"]), ("quiet", ["-q", "hello"]),
    ("context", ["-n", "-C1", "again"]), ("byte-offset", ["-b", "-o", "hello"]), ("json", ["--json", "hello"]),
]:
    case(f"fifo-{name}", *flags, "fifo/small", pipes=[("fifo/small", PIPE_SMALL)])
    case(f"devfd-{name}", *flags, FD, pipes=[(FD, PIPE_SMALL)])
case("devfd-plus", "^\\+", FD, pipes=[(FD, PIPE_SMALL)])
case("fifo-empty", "hello", "fifo/empty", pipes=[("fifo/empty", b"")])
case("fifo-empty-count", "-c", "hello", "fifo/empty", pipes=[("fifo/empty", b"")])
case("fifo-empty-without", "--files-without-match", "hello", "fifo/empty", pipes=[("fifo/empty", b"")])
case("devfd-empty", "-n", "", FD, pipes=[(FD, b"")])
case("devstdin", "-n", "foo", "/dev/stdin", stdin="foo\nbar\nfoo foo\n", posix_only=True)
case("devstdin-mix", "-c", "foo", "/dev/stdin", "no-final", stdin="foo\nbar\nfoo foo\n", posix_only=True)
case("fifo-no-final", "-n", "needle", "fifo/nofinal", pipes=[("fifo/nofinal", b"first\nneedle")])
case("fifo-crlf", "-n", "foo$", "fifo/crlf", pipes=[("fifo/crlf", b"foo\r\nbar\r\nfoo\n")])
for name, flags in [
    ("plain", ["needle"]), ("numbers", ["-n", "needle"]), ("count", ["-c", "needle"]), ("count-matches", ["--count-matches", "e"]),
    ("only", ["-n", "-o", "needle [0-9]+"]), ("invert-count", ["-v", "-c", "filler"]), ("list", ["-l", "tail needle"]),
    ("max", ["-n", "-m3", "needle"]), ("offset", ["-n", "-b", "needle"]), ("context", ["-n", "-C1", "needle 0159"]),
    ("regex", ["-c", "needle [0-9]{6} h"]), ("fold", ["-i", "-c", "NEEDLE"]), ("word", ["-w", "-c", "needle"]),
    ("empty", ["-c", ""]), ("multiline", ["-U", "-c", r"hello\nfiller"]),
]:
    case(f"fifo-large-{name}", *flags, "fifo/large", pipes=[("fifo/large", PIPE_LARGE)])
    case(f"devfd-large-{name}", *flags, FD, pipes=[(FD, PIPE_LARGE)])
case("fifo-binary", "hello", "fifo/bin", pipes=[("fifo/bin", PIPE_BINARY)])
case("fifo-binary-count", "-c", "hello", "fifo/bin", pipes=[("fifo/bin", PIPE_BINARY)])
case("fifo-binary-text", "-a", "-n", "hello", "fifo/bin", pipes=[("fifo/bin", PIPE_BINARY)])
case("devfd-binary", "hello", FD, pipes=[(FD, PIPE_BINARY)])
case("devfd-binary-text", "-a", "-o", "hello", FD, pipes=[(FD, PIPE_BINARY)])
case("fifo-mix-file", "-n", "hello", "fifo/small", "no-final", "tree/b.txt", pipes=[("fifo/small", PIPE_SMALL)])
case("fifo-mix-dir", "-n", "foo", "tree", "fifo/small", pipes=[("fifo/small", PIPE_SMALL + b"foo\n")])
case("fifo-mix-two", "-c", "hello", "fifo/a", "fifo/b", pipes=[("fifo/a", PIPE_SMALL), ("fifo/b", PIPE_LARGE)])
case("fifo-mix-no-filename", "-I", "hello", "fifo/small", "tree/b.txt", pipes=[("fifo/small", PIPE_SMALL)])
case("fifo-mix-list", "-l", "hello", "fifo/small", "tree", pipes=[("fifo/small", PIPE_SMALL)])
case("fifo-mix-missing", "hello", "fifo/small", "missing", pipes=[("fifo/small", PIPE_SMALL)])
case("devfd-mix-file", "-n", "foo", FD, "no-final", pipes=[(FD, PIPE_SMALL + b"foo\n")])
case("devfd-mix-dir-count", "-c", "foo", FD, "tree", pipes=[(FD, PIPE_SMALL + b"foo\n")])
case("devfd-stdin-mix", "-n", "foo", FD, "-", stdin="foo stdin\n", pipes=[(FD, b"foo pipe\n")])
case("fifo-files", "--files", "fifo/small", pipes=[("fifo/small", PIPE_SMALL)])
case("fifo-zip", "-z", "hello", "fifo/small", pipes=[("fifo/small", PIPE_SMALL)])
case("fifo-gzip", "-z", "-c", "foo", "fifo/c.gz", pipes=[("fifo/c.gz", gzip.compress(b"foo\nbar\nfoo foo\n", mtime=0))])
case("fifo-encoding", "-E", "utf-16le", "-c", "foo", "fifo/u16", pipes=[("fifo/u16", "foo\nbar\nfoo\n".encode("utf-16-le"))])
case("fifo-bom", "-n", "foo", "fifo/bom", pipes=[("fifo/bom", b"\xef\xbb\xbffoo bar\nbaz foo\n")])
case("fifo-null-data", "--null-data", "-c", "foo", "fifo/nul", pipes=[("fifo/nul", b"foo\0bar\0foo\0")])
case("fifo-replace", "-r", "X", "hello", "fifo/small", pipes=[("fifo/small", PIPE_SMALL)])
case("fifo-sort", "--sort", "path", "-c", "hello", "fifo/small", pipes=[("fifo/small", PIPE_SMALL)])
case("fifo-threads", "-j4", "-n", "needle 0159", "fifo/large", pipes=[("fifo/large", PIPE_LARGE)])
case("fifo-max-filesize", "--max-filesize", "10", "hello", "fifo/small", pipes=[("fifo/small", PIPE_SMALL)])
case("fifo-passthru", "--passthru", "-n", "hello", "fifo/small", pipes=[("fifo/small", PIPE_SMALL)])
case("fifo-stats", "--stats", "hello", "fifo/small", pipes=[("fifo/small", PIPE_SMALL)])
for name, flags in [
    ("devnull", ["foo", "/dev/null"]), ("devnull-count", ["-c", "foo", "/dev/null"]), ("devnull-without", ["--files-without-match", "foo", "/dev/null"]),
    ("devnull-mix", ["-H", "foo", "/dev/null", "no-final"]), ("devnull-invert", ["-v", "-c", "x", "/dev/null"]), ("devnull-empty", ["-c", "", "/dev/null"]),
]: case(name, *flags, posix_only=True)
for name, flags in [
    ("link-file", ["-n", "foo", "edge-links/file"]), ("link-dir", ["-n", "foo", "edge-links/dir"]),
    ("link-broken", ["foo", "edge-links/broken"]), ("link-walk", ["-n", "foo", "edge-links"]),
    ("link-walk-follow", ["-L", "-n", "foo", "edge-links"]), ("link-files-follow", ["-L", "--files", "edge-links"]),
    ("link-mix", ["-c", "foo", "edge-links/file", "edge-links/broken", "no-final"]),
]: case(name, *flags, symlink=True, posix_only=True)
for name, flags in [
    ("mixed-missing-first", ["-n", "foo", "missing", "no-final"]), ("mixed-missing-middle", ["-c", "foo", "no-final", "missing", "crlf"]),
    ("mixed-missing-list", ["-l", "foo", "missing", "tree/b.txt"]), ("mixed-missing-quiet", ["-q", "foo", "missing", "no-final"]),
    ("mixed-missing-nomatch", ["absent_needle", "missing", "no-final"]),
    ("empty-pattern-count", ["-c", "", "no-final"]), ("empty-pattern-line", ["-n", "-x", "", "tree/b.txt"]),
    ("empty-pattern-word", ["-n", "-w", "", "tree/b.txt"]), ("empty-pattern-invert", ["-v", "-c", "", "tree/b.txt"]),
    ("empty-pattern-empty-file", ["-c", "", "empty"]), ("empty-pattern-or", ["-n", "-e", "", "-e", "foo", "no-final"]),
    ("no-final-only", ["-o", "foo", "no-final"]), ("no-final-count", ["-c", "o", "no-final"]), ("no-final-invert", ["-v", "foo", "no-final"]),
    ("no-final-before", ["-n", "-B1", "foo", "no-final"]), ("no-final-dollar", ["-n", "foo$", "no-final"]),
    ("empty-pattern-word-none", ["-n", "-w", "", "tree/a.rs"]), ("empty-pattern-word-count", ["-c", "-w", "", "tree/b.txt"]),
    ("empty-pattern-word-fixed", ["-F", "-n", "-w", "", "tree/b.txt", "tree/a.rs"]),
    ("no-final-passthru", ["--passthru", "foo", "no-final"]), ("no-final-multi", ["-H", "-n", "o", "no-final", "no-final"]),
]: case(name, *flags)

case("parent-anchored", "--files", "parent/nest")
case("parent-disabled", "--files", "--no-ignore-parent", "parent/nest")
case("nested-repo", "--files", "nested")
case("nested-explicit", "--files", "nested/child")
case("worktree-exclude", "--files", "worktree")
case("repo-exclude", "--files", "excluded")
case("multi-four", "-n", "fn |struct |enum |foo", "tree")
case("multi-three-fold", "-in", "fn |struct |foo", "tree")
case("multi-overlap", "-o", "foo|foobar|oo", "tree")
case("regex-prefix-lines", r"fn [a-z_]+\(", "tree")
case("regex-prefix-count", "-c", r"fn [a-z_]+\(", "tree")
case("regex-prefix-list", "-l", r"fn [a-z_]+\(", "tree")
case("regex-prefix-only", "-o", r"fn [a-z_]+\(", "tree")
case("regex-prefix-fold", "-in", r"fn [a-z_]+\(", "tree")
case("regex-alt-prefix", "-n", r"(?:fn |struct |enum )[A-Za-z_]+", "tree")
case("chunk256k-literal", "-n", "-b", "fn ", "chunk256k")
case("chunk256k-multi3", "-n", "-b", "fn |struct |enum ", "chunk256k")
case("chunk256k-regex", "-n", "-b", r"fn [a-z_]+\(", "chunk256k")
case("chunk256k-regex-count", "-c", r"fn [a-z_]+\(", "chunk256k")
case("chunk256k-word", "-w", "-n", "foo", "chunk256k")
case("ignore-hidden-negation", "--files", "hidden-neg")
case("ignore-225-rules", "--files", "many-rules")
case("multi-five", "-n", "PyObject|PyDict|PyList|PyTuple|PyLong", "py-tree")
case("multi-five-fold", "-in", "PyObject|PyDict|PyList|PyTuple|PyLong", "py-tree")
case("multi-five-word", "-wn", "PyObject|PyDict|PyList|PyTuple|PyLong", "py-tree")
case("multi-eight", "-n", "fn |struct |enum |let |pub |const |match |return ", "tree")
case("regex-alt-five", "-n", r"(?:PyObject|PyDict|PyList|PyTuple|PyLong)_[A-Za-z]+", "py-tree")
case("chunk256k-multi5", "-n", "-b", "PyObject|PyDict|PyList|PyTuple|PyLong", "chunk256k")
case("chunk256k-multi5-list", "-l", "PyObject|PyDict|PyList|PyTuple|PyLong", "chunk256k")
case("common-prefix5-exact", "-n", "-b", "foo_a|foo_b|foo_c|foo_d|foo_e", "edge256k")
case("common-prefix5-fold", "-in", "-b", "foo_a|foo_b|foo_c|foo_d|foo_e", "edge256k")
case("common-prefix8-exact", "-n", "-b", "ns_item_a1|ns_item_b2|ns_item_c3|ns_item_d4|ns_item_e5|ns_item_f6|ns_item_g7|ns_item_h8", "edge256k")
case("common-prefix8-fold", "-in", "-b", "ns_item_a1|ns_item_b2|ns_item_c3|ns_item_d4|ns_item_e5|ns_item_f6|ns_item_g7|ns_item_h8", "edge256k")
case("multi5-list", "-l", "PyObject|PyDict|PyList|PyTuple|PyLong", "py-tree")
case("multi5-count", "-c", "PyObject|PyDict|PyList|PyTuple|PyLong", "py-tree")
case("multi5-whole-line", "-xn", "PyObject|PyDict|PyList|PyTuple|PyLong", "py-lines")
case("multi5-word-fold", "-iwn", "PyObject|PyDict|PyList|PyTuple|PyLong", "py-tree")
case("ignore-indexed-complex", "--files", "complex-ignore")
case("edge-sizes-search", "-n", "-b", "EDGE_MARKER", "size-edges")
case("edge-sizes-list", "-l", "EDGE_MARKER", "size-edges")
case("edge-sizes-count", "-c", "EDGE_MARKER", "size-edges")


for name, flags in [
    ("uni-word", ["-o", r"\w+"]), ("uni-digit", ["-o", r"\d+"]), ("uni-space", ["-o", r"\s+"]),
    ("uni-non-word", ["-o", r"\W+"]), ("uni-boundary", ["-o", r"\b\w"]), ("uni-dot", ["-o", "^.{3}"]),
    ("uni-letter", ["-o", r"\p{L}+"]), ("uni-not-letter", ["-o", r"\P{L}+"]), ("uni-short-prop", ["-o", r"\pN+"]),
    ("uni-hiragana", ["-o", r"\p{Hiragana}+"]), ("uni-han", ["-o", r"\p{Han}+"]), ("uni-greek", ["-o", r"\p{Greek}+"]),
    ("uni-cyrillic", ["-o", r"\p{Cyrillic}+"]), ("uni-negated", ["-o", "[^a-z ]+"]), ("uni-class-accent", ["-o", "[é]+"]),
    ("uni-fold-accent", ["-i", "-o", "ÉCOLE"]), ("uni-fold-fixed", ["-i", "-F", "-o", "ÉCOLE"]),
    ("uni-fold-kelvin", ["-i", "-o", "kelvin"]), ("uni-fold-kelvin-sign", ["-i", "-o", "KELVIN"]),
    ("uni-fold-long-s", ["-i", "-o", "strasse"]), ("uni-fold-long-s-sign", ["-i", "-o", "ſtra"]),
    ("uni-fold-greek", ["-i", "-o", "ΔΈΛΤΑ"]), ("uni-smart-lower", ["-S", "-o", "école"]),
    ("uni-smart-upper", ["-S", "-o", "École"]), ("uni-inline-fold", ["-o", "(?i)école"]),
    ("uni-no-unicode", ["--no-unicode", "-o", r"\w+"]), ("uni-inline-off", ["-o", r"(?-u)\w+"]),
    ("uni-inline-on", ["--no-unicode", "-o", r"(?u)\w+"]), ("uni-word-flag", ["-w", "-o", "δέλτα"]),
    ("uni-word-rejected", [r"\p{Word}"]), ("uni-count", ["-c", r"\w+"]), ("uni-column", ["-n", "--column", "-b", "é"]),
]: case(name, *flags, "uni.txt")
for name, flags in [
    ("pcre-backref", ["-o", r"(\w)\1"]), ("pcre-lookahead", ["-o", "foo(?= bar)"]), ("pcre-lookbehind", ["-o", r"(?<=\$)\d+"]),
    ("pcre-negative-look", ["-o", r"\b(?!foo)\w+"]), ("pcre-named", ["-o", r"(?<w>hello) \k<w>"]), ("pcre-python-named", ["-o", r"(?P<w>hello) (?P=w)"]),
    ("pcre-lazy", ["-o", "f.*?o"]), ("pcre-possessive", ["-o", r"\d++"]), ("pcre-atomic", ["-o", r"(?>a|ab)c"]),
    ("pcre-extended", ["-o", r"(?x) hello \s world"]), ("pcre-dollar", ["-n", r"\d$"]), ("pcre-unbounded-behind", ["(?<=a+)b"]),
    ("pcre-replace", ["-o", "-r", "<$1>", r"(\w+)o\b"]), ("pcre-no-unicode", ["--no-pcre2-unicode", "-o", r"\w+"]),
]: case(name, "-P", *flags, "rep.txt", native_rg=False)
case("engine-default-backref", r"(\w)\1", "rep.txt")
case("engine-auto-backref", "--engine", "auto", "-o", r"(\w)\1", "rep.txt", native_rg=False)
case("engine-pcre2", "--engine", "pcre2", "-o", r"(?<=\$)\d+", "rep.txt", native_rg=False)
case("engine-hybrid", "--auto-hybrid-regex", "-o", r"(\w+) \1", "rep.txt", native_rg=False)
case("engine-auto-plain", "--engine", "auto", "-n", "hello", "rep.txt", native_rg=False)
for name, flags in [
    ("replace-literal", ["-r", "X", "foo"]), ("replace-whole", ["-r", "[$0]", "o+"]), ("replace-groups", ["-r", "$2 $1", r"(\w+) (\w+)"]),
    ("replace-named", ["-r", "<$n>", r"(?P<n>\d+)"]), ("replace-braced", ["-r", "${1}x", r"(\d)"]), ("replace-dollar", ["-r", "$$", r"\$"]),
    ("replace-unknown", ["-r", "[$nope]", "foo"]), ("replace-only", ["-o", "-n", "-r", "<$0>", "o+"]), ("replace-context", ["-C1", "-n", "-r", "X", "hello"]),
    ("replace-json", ["--json", "-r", "$1!", r"(h\w+)"]), ("replace-count", ["-c", "-r", "X", "o"]), ("replace-vimgrep", ["--vimgrep", "-r", "X", "o"]),
]: case(name, *flags, "rep.txt")
for name, flags in [
    ("ml-lines", ["-n", r"foo\nbar"]), ("ml-column", ["-n", "--column", "-b", r"foo\nbar"]), ("ml-only", ["-o", "-n", "-b", r"foo\nbar"]),
    ("ml-count", ["-c", r"foo\nbar"]), ("ml-count-matches", ["--count-matches", r"foo\nbar"]), ("ml-invert", ["-v", "-n", r"foo\nbar"]),
    ("ml-context", ["-n", "-C1", r"foo\nbar"]), ("ml-after", ["-n", "-A1", r"foo\nbar"]), ("ml-before", ["-n", "-B1", r"foo\nbar"]),
    ("ml-json", ["--json", r"foo\nbar"]), ("ml-replace", ["-n", "-r", "X", r"foo\nbar"]), ("ml-replace-only", ["-o", "-r", "<$0>", r"foo\nbar"]),
    ("ml-replace-json", ["--json", "-r", "X", r"foo\nbar"]), ("ml-dot", ["-n", "foo.bar"]), ("ml-dotall", ["--multiline-dotall", "-n", "foo.bar"]),
    ("ml-lazy", ["-n", r"(?s)foo.*?bar"]), ("ml-text-start", ["-n", r"\Afoo"]), ("ml-text-end", ["-n", r"end\n\z"]),
    ("ml-vimgrep", ["--vimgrep", r"foo\nbar"]), ("ml-max", ["-n", "-m1", r"foo\nbar"]), ("ml-newline", ["-n", "-o", r"\n"]),
    ("ml-pcre", ["-n", "-P", r"foo\n(?=bar)"]), ("ml-merge", ["-n", r"[a-z]+\n[a-z]+"]),
]: case(name, "-U", *flags, "ml.txt", native_rg=flags[-1] != r"foo\n(?=bar)")
case("ml-adjacent", "-U", "-n", r"a\nb", "ml2.txt")
case("ml-adjacent-count", "-U", "-c", r"a\nb", "ml2.txt")
case("ml-adjacent-invert", "-U", "-n", "-v", r"a\nb", "ml2.txt")
for name, flags in [
    ("enc-auto", ["-n", "-b", "."]), ("enc-auto-column", ["-n", "--column", "o"]), ("enc-none", ["-E", "none", "-n", "foo", "enc/u8bom.txt"]),
    ("enc-utf16le-nobom", ["-E", "utf-16le", "-n", "foo", "enc/u16le-nobom.txt"]), ("enc-utf16-nobom", ["-E", "utf-16", "-n", "foo", "enc/u16le-nobom.txt"]),
    ("enc-utf16be", ["-E", "utf-16be", "-n", "-o", r"\w+", "enc/u16be.txt"]), ("enc-latin1", ["-E", "latin1", "-n", "€", "enc/cp1252.txt"]),
    ("enc-1252", ["-E", "windows-1252", "-n", "é", "enc/cp1252.txt"]), ("enc-cp1252", ["-E", "cp1252", "-o", r"\S+", "enc/cp1252.txt"]),
    ("enc-iso", ["-E", "iso-8859-1", "-n", "€", "enc/cp1252.txt"]), ("enc-utf8", ["-E", "utf-8", "-n", "caf", "enc/cp1252.txt"]),
    ("enc-reset", ["-E", "latin1", "--no-encoding", "-n", "foo", "enc"]), ("enc-unknown", ["-E", "bogus", "foo", "enc"]),
    ("enc-json", ["--json", "foo", "enc/u16le.txt"]), ("enc-multiline", ["-U", "-n", r"foo\n", "enc/u16be.txt"]),
]: case(name, *flags, *([] if flags[-1].startswith("enc") else ["enc"]))
for name, flags in [
    ("zip-walk", ["-n", "needle", "zip"]), ("zip-count", ["-c", "needle", "zip"]), ("zip-gz", ["-n", "-b", "needle", "zip/t.gz"]),
    ("zip-bz2", ["-n", "needle", "zip/t.bz2"]), ("zip-xz", ["-n", "needle", "zip/t.xz"]), ("zip-zst", ["-n", "needle", "zip/t.zst"]),
    ("zip-lz4", ["-n", "needle", "zip/t.lz4"]), ("zip-plain", ["-n", "needle", "zip/plain.txt"]), ("zip-json", ["--json", "needle", "zip/t.xz"]),
]: case(name, "-z", *flags, native_rg=False)
for name, flags in [
    ("nul-walk", ["-n"]), ("nul-binary", ["-n", "--binary"]), ("nul-binary-count", ["-c", "--binary"]), ("nul-text", ["-n", "-a"]),
    ("nul-count", ["-c"]), ("nul-count-matches", ["--count-matches"]), ("nul-list", ["-l"]), ("nul-without", ["--files-without-match"]),
    ("nul-json", ["--json"]), ("nul-binary-json", ["--json", "--binary"]), ("nul-only", ["-o", "-b"]), ("nul-multiline", ["-U", "-n"]),
]: case(name, *flags, "NEEDLE", "nulbin")
for name, flags in [
    ("invert-column", ["-n", "--column", "-v"]), ("invert-only", ["-o", "-v"]), ("invert-vimgrep", ["--vimgrep", "-v"]),
    ("invert-context-column", ["-n", "--column", "-v", "-C1"]), ("invert-context-color", ["--color", "always", "-n", "--column", "-v", "-C1"]),
    ("invert-json-context", ["--json", "-v", "-C1"]), ("invert-replace-context", ["-n", "-v", "-C1", "-r", "X"]),
    ("context-json-submatches", ["--json", "-C1"]), ("replace-only-offsets", ["-o", "-b", "--column", "-r", "<$0>"]),
]: case(name, *flags, "foo", "ml.txt")

for name, flags in [
    ("w2-maxfs-files", ["--files", "--max-filesize", "100", "w2/sizes"]), ("w2-maxfs-k", ["--files", "--max-filesize", "2K", "w2/sizes"]),
    ("w2-maxfs-m", ["--files", "--max-filesize", "1M", "w2/sizes"]), ("w2-maxfs-explicit", ["-l", "x", "--max-filesize", "1", "w2/sizes", "w2/sizes/s2k.txt"]),
    ("w2-maxfs-search", ["-c", "x", "--max-filesize", "1500", "w2/sizes"]), ("w2-maxfs-bad", ["--max-filesize", "1KB", "--files", "w2/sizes"]),
    ("w2-maxfs-fraction", ["--max-filesize", "0.5K", "--files", "w2/sizes"]),
    ("w2-depth-short", ["--files", "-d", "1", "w2/repo"]), ("w2-depth-attached", ["--files", "-d1", "w2/repo"]), ("w2-maxdepth", ["--files", "--maxdepth", "1", "w2/repo"]),
    ("w2-glob-ci", ["--files", "-g", "*.TXT", "--glob-case-insensitive", "w2/norepo"]), ("w2-glob-ci-neg", ["--files", "--glob-case-insensitive", "-g", "!*.TXT", "w2/norepo"]),
    ("w2-glob-ci-off", ["--files", "--glob-case-insensitive", "--no-glob-case-insensitive", "-g", "*.TXT", "w2/norepo"]),
    ("w2-ignore-file", ["--files", "--ignore-file", "w2/custom.ign", "w2/repo"]), ("w2-ignore-file-anchored", ["--files", "--ignore-file", "w2/anch.ign", "w2/repo"]),
    ("w2-ignore-file-search", ["-n", "x", "--ignore-file", "w2/custom.ign", "w2/repo"]),
    ("w2-ignore-file-multi", ["--files", "--ignore-file", "w2/custom.ign", "--ignore-file", "w2/rs.ign", "w2/repo"]),
    ("w2-no-ignore-files", ["--files", "--ignore-file", "w2/custom.ign", "--no-ignore-files", "w2/repo"]),
    ("w2-no-ignore-keeps-file", ["--files", "--no-ignore", "--ignore-file", "w2/custom.ign", "w2/repo"]),
    ("w2-ignore-ci", ["--files", "--ignore-file-case-insensitive", "w2/ci"]), ("w2-ignore-cs", ["--files", "w2/ci"]),
    ("w2-repo", ["--files", "w2/repo"]), ("w2-no-exclude", ["--files", "--no-ignore-exclude", "w2/repo"]),
    ("w2-require-git", ["--files", "w2/norepo"]), ("w2-no-require-git", ["--files", "--no-require-git", "w2/norepo"]),
    ("w2-require-git-last", ["--files", "--no-require-git", "--require-git", "w2/norepo"]),
    ("w2-no-require-git-search", ["-c", "x", "--no-require-git", "w2/norepo"]),
    ("w2-no-hidden", ["--files", "--hidden", "--no-hidden", "w2/norepo"]), ("w2-hidden-last", ["--files", "--no-hidden", "--hidden", "w2/norepo"]),
    ("w2-type-add", ["--files", "--type-add", "zz:*.TXT", "-t", "zz", "w2/norepo"]),
    ("w2-type-add-include", ["--files", "--type-add", "zz:include:rust,markdown", "-t", "zz", "w2/repo"]),
    ("w2-type-add-comma-glob", ["--files", "--type-add", "zz:*.md,*.rs", "-t", "zz", "w2/repo"]),
    ("w2-type-clear", ["-t", "rust", "--type-clear", "rust", "x", "w2/repo"]), ("w2-type-clear-readd", ["--files", "--type-clear", "rust", "--type-add", "rust:*.md", "-t", "rust", "w2/repo"]),
    ("w2-type-order-not-last", ["--files", "-t", "rust", "-T", "rust", "w2/repo"]), ("w2-type-order-sel-last", ["--files", "-T", "rust", "-t", "rust", "w2/repo"]),
    ("w2-type-all", ["--files", "-t", "all", "w2/norepo"]), ("w2-type-builtin-make", ["--files", "-t", "make", "w2/types"]),
    ("w2-type-builtin-license", ["--files", "-t", "license", "w2/types"]), ("w2-type-builtin-c", ["--files", "-t", "c", "w2/types"]),
    ("w2-type-builtin-not-c", ["--files", "-T", "c", "w2/types"]),
    ("w2-type-list", ["--type-clear", "kizu", "--type-list"]),
    ("w2-type-list-custom", ["--type-clear", "kizu", "--type-add", "foo:*.foo", "--type-add", "foo:include:rust,go", "--type-clear", "c", "--type-list"]),
    ("w2-type-bad-def", ["--type-add", "bad", "--type-list"]), ("w2-type-bad-include", ["--type-add", "zz:include:nope", "-t", "zz", "x", "w2/repo"]),
    ("w2-mmap", ["--mmap", "-n", "foo", "w2/a.txt"]), ("w2-no-mmap", ["--no-mmap", "-n", "foo", "w2/a.txt"]),
    ("w2-sort-files", ["--files", "--sort", "none", "--sort-files", "w2/repo"]), ("w2-no-sort-files", ["--files", "--no-sort-files", "--sort-files", "w2/repo"]),
]: case(name, *flags)
for name, flags in [
    ("passthru", ["--passthru", "-n", "foo", "w2/a.txt"]), ("passthru-prefix", ["--passthru", "-H", "-b", "foo", "w2/a.txt"]),
    ("passthru-only", ["--passthru", "-o", "foo", "w2/a.txt"]), ("passthru-count", ["--passthru", "-c", "foo", "w2/a.txt"]),
    ("passthru-invert", ["--passthru", "-v", "-n", "foo", "w2/a.txt"]), ("passthru-replace", ["--passthru", "-r", "X", "foo", "w2/a.txt"]),
    ("passthru-fields", ["--passthru", "-n", "--field-context-separator=|", "--field-match-separator=>>", "foo", "w2/a.txt"]),
    ("passthru-context-wins", ["--passthru", "-A1", "-n", "foo", "w2/a.txt"]), ("passthru-wins", ["-A1", "--passthru", "-n", "foo", "w2/a.txt"]),
    ("passthru-nomatch", ["--passthru", "absent_needle", "w2/a.txt"]), ("passthru-dir", ["--passthru", "-n", "foo", "w2"]),
    ("passthru-heading", ["--passthru", "--heading", "foo", "w2/a.txt", "w2/c.txt"]), ("passthru-color", ["--passthru", "--color", "always", "-n", "foo", "w2/a.txt"]),
    ("passthru-alias", ["--passthrough", "foo", "w2/a.txt"]),
    ("stats", ["--stats", "foo", "w2"]), ("stats-count", ["--stats", "-c", "foo", "w2"]), ("stats-list", ["--stats", "-l", "foo", "w2"]),
    ("stats-quiet", ["--stats", "-q", "foo", "w2"]), ("stats-files", ["--stats", "--files", "w2"]), ("stats-nomatch", ["--stats", "absent_needle", "w2/a.txt"]),
    ("stats-invert", ["--stats", "-v", "-c", "foo", "w2/a.txt"]), ("stats-only", ["--stats", "-o", "foo", "w2/d/e/long.txt"]),
    ("stats-context", ["--stats", "-A1", "-n", "foo", "w2/a.txt"]), ("stats-count-matches", ["--stats", "--count-matches", "foo", "w2/a.txt"]),
    ("stats-max", ["--stats", "-m1", "foo", "w2/a.txt"]), ("stats-json", ["--stats", "--json", "foo", "w2/a.txt"]),
    ("stats-regex", ["--stats", "-c", r"fo+ [a-z]+", "w2"]), ("stats-heading", ["--stats", "--heading", "-n", "foo", "w2"]),
    ("include-zero", ["-c", "--include-zero", "zz", "w2"]), ("include-zero-matches", ["--count-matches", "--include-zero", "zz", "w2"]),
    ("include-zero-list", ["-l", "--include-zero", "zz", "w2"]), ("include-zero-explicit", ["-c", "--include-zero", "zz", "w2/a.txt", "w2/d/b.txt"]),
    ("include-zero-none", ["-c", "--include-zero", "absent_needle", "w2/a.txt"]),
    ("w2-crlf-anchor", ["--crlf", "-n", "foo$|bar$", "w2/c.txt"]), ("w2-crlf-only", ["--crlf", "-o", "ba", "w2/c.txt"]),
    ("w2-crlf-count", ["--crlf", "-c", "o$", "w2/c.txt"]), ("w2-crlf-line", ["--crlf", "-x", "foo", "w2/c.txt"]), ("w2-crlf-word", ["--crlf", "-w", "foo", "w2/c.txt"]),
    ("w2-crlf-color", ["--crlf", "--color", "always", "bar", "w2/c.txt"]), ("w2-crlf-context", ["--crlf", "-A1", "foo", "w2/c.txt", "w2/a.txt"]),
    ("w2-crlf-heading", ["--crlf", "--heading", "foo", "w2/c.txt", "w2/a.txt"]), ("w2-crlf-list", ["--crlf", "-l", "foo", "w2/c.txt"]),
    ("w2-crlf-count-path", ["--crlf", "-c", "-H", "foo", "w2/c.txt"]), ("w2-crlf-off", ["-n", "bar$", "w2/c.txt"]),
    ("null-data", ["--null-data", "-n", "foo", "w2/nd.bin"]), ("null-data-count", ["--null-data", "-c", "foo", "w2/nd.bin"]),
    ("null-data-list", ["--null-data", "-l", "foo", "w2/nd.bin"]), ("null-data-heading", ["--null-data", "--heading", "foo", "w2/nd.bin", "w2/a.txt"]),
    ("null-data-context", ["--null-data", "-A1", "foo", "w2/a.txt", "w2/nd.bin"]), ("null-data-anchor", ["--null-data", "two$", "w2/nd.bin"]),
    ("null-data-offset", ["--null-data", "-b", "-o", "foo", "w2/nd.bin"]), ("null-data-stdin", ["--null-data", "-n", "b", "-"]),
    ("max-columns", ["-M", "20", "-n", "foo", "w2"]), ("max-columns-long", ["--max-columns", "20", "-n", "foo", "w2"]),
    ("max-columns-preview", ["-M", "20", "--max-columns-preview", "-n", "foo", "w2"]),
    ("max-columns-preview-only", ["-M", "20", "--max-columns-preview", "-o", "foo", "w2/d/e/long.txt"]),
    ("max-columns-only", ["-M", "3", "-o", "foo", "w2/d/e/long.txt"]), ("max-columns-only-cut", ["-M2", "-o", "foo", "w2/d/e/long.txt"]),
    ("max-columns-only-preview-cut", ["-M", "2", "--max-columns-preview", "-o", "foo", "w2/d/e/long.txt"]),
    ("max-columns-color", ["-M", "20", "--color", "always", "foo", "w2/d/e/long.txt"]),
    ("max-columns-preview-color", ["-M20", "--max-columns-preview", "--color", "always", "foo", "w2/d/e/long.txt"]),
    ("max-columns-preview-color-21", ["-M", "21", "--max-columns-preview", "--color", "always", "foo", "w2/d/e/long.txt"]),
    ("max-columns-preview-color-23", ["-M", "23", "--max-columns-preview", "--color", "always", "foo", "w2/d/e/long.txt"]),
    ("max-columns-preview-color-30", ["-M", "30", "--max-columns-preview", "--color", "always", "foo", "w2/d/e/long.txt"]),
    ("max-columns-count", ["-M", "20", "-c", "foo", "w2/d/e/long.txt"]), ("max-columns-stats", ["-M", "10", "--stats", "foo", "w2/d/e/long.txt"]),
    ("max-columns-context", ["-M", "6", "-A1", "-n", "foo", "w2/a.txt"]), ("max-columns-context-preview", ["-M6", "--max-columns-preview", "-A1", "-n", "foo", "w2/a.txt"]),
    ("max-columns-boundary-7", ["-M", "7", "foo", "w2/a.txt"]), ("max-columns-boundary-8", ["-M", "8", "foo", "w2/a.txt"]),
    ("max-columns-invert", ["-M", "6", "-v", "-n", "foo", "w2/a.txt"]), ("max-columns-column", ["-M", "10", "--column", "foo", "w2/d/e/long.txt"]),
    ("max-columns-zero", ["-M", "0", "foo", "w2/d/e/long.txt"]), ("max-columns-replace", ["-M", "20", "--max-columns-preview", "-r", "XYZ", "foo", "w2/d/e/long.txt"]),
    ("trim", ["--trim", "-n", "foo", "w2/d/b.txt"]), ("trim-only", ["--trim", "-o", "foo", "w2/d/b.txt"]), ("trim-column", ["--trim", "--column", "foo", "w2/d/b.txt"]),
    ("trim-offset", ["--trim", "-b", "foo", "w2/d/b.txt"]), ("trim-max-columns", ["--trim", "-M", "13", "foo", "w2/d/b.txt"]),
    ("trim-color", ["--trim", "--color", "always", "foo", "w2/d/b.txt"]), ("trim-vertical", ["--trim", "foo", "w2/d/ws.txt"]),
    ("trim-context", ["--trim", "-B1", "-n", "indented", "w2/d/ws.txt"]), ("trim-replace", ["--trim", "-r", "Z", "foo", "w2/d/b.txt"]),
    ("ctx-sep", ["-A1", "--context-separator", "##", "foo", "w2/a.txt", "w2/c.txt"]), ("ctx-sep-none", ["-A1", "--no-context-separator", "foo", "w2/a.txt", "w2/c.txt"]),
    ("ctx-sep-empty", ["-A1", "--context-separator=", "foo", "w2/a.txt"]), ("ctx-sep-escape", ["-A1", "--context-separator", r"a\tb\x41", "foo", "w2/a.txt"]),
    ("ctx-sep-heading", ["-A1", "--heading", "--context-separator=@@", "foo", "w2/a.txt", "w2/c.txt"]), ("ctx-sep-before", ["-B1", "--context-separator", "~~", "foo", "w2/a.txt"]),
    ("field-seps", ["-n", "-b", "--column", "-H", "-A1", "--field-match-separator", "=>", "--field-context-separator", r"\t", "foo", "w2/a.txt"]),
    ("field-vimgrep", ["--vimgrep", "--field-match-separator", "|", "foo", "w2/a.txt"]), ("field-count", ["-c", "--field-match-separator", "|", "-H", "foo", "w2/a.txt"]),
    ("field-only", ["-o", "--field-match-separator", "|", "-n", "foo", "w2/a.txt"]), ("field-empty", ["--field-match-separator=", "-n", "foo", "w2/a.txt"]),
    ("field-null", ["-0", "-H", "-n", "-b", "--field-match-separator=X", "foo", "w2/d/b.txt"]),
    ("pretty", ["-p", "foo", "w2/a.txt", "w2/c.txt"]), ("pretty-short-color-never", ["-p", "--color", "never", "foo", "w2/a.txt"]),
    ("pretty-overridden", ["--color", "never", "-p", "--no-heading", "-N", "foo", "w2/a.txt", "w2/c.txt"]), ("pretty-long", ["--pretty", "foo", "w2/a.txt"]),
    ("color-ansi", ["--color", "ansi", "-n", "foo", "w2/a.txt"]), ("color-vimgrep", ["--color", "always", "--vimgrep", "foo", "w2"]),
    ("block-buffered", ["--block-buffered", "-n", "foo", "w2/a.txt"]), ("block-line-buffered", ["--line-buffered", "--block-buffered", "-n", "foo", "w2"]),
    ("no-messages", ["--no-messages", "foo", "w2/missing", "w2/a.txt"]), ("no-messages-only-missing", ["--no-messages", "foo", "w2/missing"]),
]: case(name, *flags, stdin="foo\0bar\0baz\n" if flags[-1] == "-" else None)
for name, flags in [
    ("path-sep", ["--path-separator", "\\", "foo", "w2/d"]), ("path-sep-list", ["--path-separator", "#", "-l", "foo", "w2"]),
    ("path-sep-files", ["--files", "--path-separator", "#", "w2/d"]), ("path-sep-empty", ["--path-separator", "", "-l", "foo", "w2/d"]),
    ("path-sep-bad", ["--path-separator", "::", "-l", "foo", "w2"]), ("path-sep-count", ["--path-separator", "+", "-c", "foo", "w2"]),
    ("hyperlink-line", ["--color", "always", "--hyperlink-format", "file://{path}:{line}:{column}", "-H", "-n", "foo", "w2/a.txt"]),
    ("hyperlink-never", ["--color", "never", "--hyperlink-format", "file://{path}", "-H", "foo", "w2/a.txt"]),
    ("hyperlink-vscode", ["--color", "always", "--hyperlink-format", "vscode", "-H", "foo", "w2/a.txt"]),
    ("hyperlink-list", ["--color", "always", "--hyperlink-format", "file://{path}#{line}", "-l", "foo", "w2/d"]),
    ("hyperlink-count", ["--color", "always", "--hyperlink-format", "file://{path}", "-c", "foo", "w2/a.txt", "w2/d/b.txt"]),
    ("hyperlink-none", ["--color", "always", "--hyperlink-format", "none", "-l", "foo", "w2/a.txt"]),
    ("hyperlink-no-scheme", ["--color", "always", "--hyperlink-format", "x{path}", "-l", "foo", "w2/d"]),
    ("hyperlink-bad-var", ["--color", "always", "--hyperlink-format", "x:{path}{bad}", "-l", "foo", "w2/d"]),
    ("hyperlink-no-path", ["--color", "always", "--hyperlink-format", "x:{line}", "-l", "foo", "w2/d"]),
    ("hyperlink-grep-heading", ["--color", "always", "--hyperlink-format", "grep+", "--heading", "-n", "foo", "w2/a.txt", "w2/c.txt"]),
    ("hyperlink-path-heading", ["--color", "always", "--hyperlink-format", "file://{path}", "--heading", "-n", "foo", "w2/a.txt", "w2/c.txt"]),
    ("hyperlink-grep-heading-bare", ["--color", "always", "--hyperlink-format", "grep+", "--heading", "foo", "w2/a.txt", "w2/c.txt"]),
    ("hyperlink-column-offset", ["--color", "always", "--hyperlink-format", "grep+", "-H", "--column", "-b", "-0", "foo", "w2/a.txt"]),
    ("hyperlink-context", ["--color", "always", "--hyperlink-format", "file://{path}", "-H", "--column", "-b", "-0", "-A1", "foo", "w2/a.txt"]),
    ("hyperlink-vimgrep", ["--color", "always", "--hyperlink-format", "file://{path}", "--vimgrep", "foo", "w2/a.txt", "w2/d/b.txt"]),
    ("hyperlink-only", ["--color", "always", "--hyperlink-format", "file://{path}#{line}", "-o", "foo", "w2/a.txt", "w2/d/b.txt"]),
    ("hyperlink-single", ["--color", "always", "--hyperlink-format", "grep+", "-n", "foo", "w2/a.txt"]),
]: case(name, *flags, posix_only=True)

for name, flags in [
    ("qa-p0-parallel-list-nul", ["-j8", "-l", "^hit$", "qa/large-l"]), ("qa-p0-parallel-quiet-nul", ["-j8", "-q", "^hit$", "qa/large-l"]),
    ("qa-p0-serial-list-nul", ["-j1", "-l", "^hit$", "qa/large-l"]), ("qa-p0-serial-quiet-nul", ["-j1", "-q", "^hit$", "qa/large-l"]),
    ("qa-p0-parallel-count-nul", ["-j8", "-c", "^hit$", "qa/large-l"]), ("qa-p0-parallel-without-nul", ["-j8", "--files-without-match", "^hit$", "qa/large-l"]),
    ("qa-p0-ml-lookahead-only", ["-PUon", r"foo(?=\nbar)", "qa/look"]), ("qa-p0-ml-lookahead-json", ["-PU", "--json", r"foo(?=\nbar)", "qa/look"]),
    ("qa-p0-ml-lookahead-replace", ["-PU", "-r", "<$0>", r"foo(?=\nbar)", "qa/look"]), ("qa-p0-ml-lookbehind", ["-PUon", r"(?<=foo\n)bar", "qa/look"]),
    ("qa-p0-ml-crlf-only", ["-U", "--crlf", "-no", r"a\r?\nb$", "qa/cr"]), ("qa-p0-ml-crlf-json", ["-U", "--crlf", "--json", r"a\r?\nb$", "qa/cr"]),
    ("qa-p0-ml-crlf-start", ["-U", "--crlf", "-c", "^", "qa/cr"]), ("qa-p0-ml-crlf-dot", ["-U", "--crlf", "-n", r"a.?.?b", "qa/cr"]),
    ("qa-p0-nul-data-dot", ["--null-data", "-o", "a.b", "qa/plain-nul"]), ("qa-p0-nul-data-class", ["--null-data", "-o", r"[^\n]+", "qa/plain-nul"]),
    ("qa-p0-nul-data-utf16", ["-E", "utf-16le", "--null-data", "-H", "a", "qa/bomnull"]), ("qa-p0-nul-data-end", ["--null-data", "-n", "a$", "qa/plain-nul"]),
    ("qa-p0-nul-data-start", ["--null-data", "-n", "^b", "qa/plain-nul"]), ("qa-p0-nul-data-line", ["--null-data", "-x", "ab", "qa/nd2"]),
    ("qa-p0-nul-data-json", ["--null-data", "--json", "cd", "qa/nd2"]), ("qa-p0-nul-data-invert", ["--null-data", "-v", "xy", "qa/nd2"]),
    ("qa-p1-auto-named-backref", ["--engine", "auto", "-ino", r"(?P<n>\w+)\s+\k<n>", "qa/px"]),
    ("qa-p1-hybrid-named-backref", ["--auto-hybrid-regex", "-ino", r"(?P<n>\w+)\s+\k<n>", "qa/px"]),
    ("qa-p1-default-stacked", ["-n", "a++a", "qa/px"]), ("qa-p1-auto-stacked", ["--engine", "auto", "-n", "a++a", "qa/px"]),
    ("qa-p1-pcre-possessive", ["-P", "-n", "a++a", "qa/px"]), ("qa-p1-default-stacked-counted", ["-o", "a{2}{2}", "qa/px"]),
    ("qa-p1-default-stacked-star", ["-o", "a+*", "qa/px"]), ("qa-p1-auto-counted-possessive", ["--engine", "auto", "-o", "a{2}+", "qa/px"]),
    ("qa-p1-default-posix-class", ["-o", "[[:alpha:]]+", "qa/px"]), ("qa-p1-default-hex-brace", ["-o", r"\x{61}+", "qa/px"]),
    ("qa-p1-ml-passthru", ["-U", "--passthru", r"a\nb", "qa/pass"]), ("qa-p1-ml-passthru-numbers", ["-U", "--passthru", "-n", r"a\nb", "qa/pass"]),
    ("qa-p1-ml-trim", ["-U", "--trim", r"a\n b", "qa/trim"]), ("qa-p1-ml-max-columns", ["-U", "-M1", r"a\nb", "qa/two"]),
    ("qa-p1-ml-preview-replace", ["-U", "-M3", "--max-columns-preview", "-r", "1234", "abc", "qa/col"]),
    ("qa-p1-preview-replace", ["-M3", "--max-columns-preview", "-r", "1234", "abc", "qa/col"]),
    ("qa-p1-omit-replace", ["-M3", "-r", "1234", "ab", "qa/col"]),
    ("qa-p1-ml-empty-count", ["-U", "-c", "^|$", "qa/two"]), ("qa-p1-ml-empty-replace", ["-U", "-nob", "-r", "XX", "^|$", "qa/two"]),
    ("qa-p1-ml-empty-json", ["-U", "--json", "-r", "XX", "^|$", "qa/two"]), ("qa-p1-ml-eof-count", ["-U", "-c", "$", "qa/nn"]),
    ("qa-p1-ml-eof-lines", ["-U", "-n", "$", "qa/nn"]), ("qa-p1-ml-eof-json", ["-U", "--json", "$", "qa/nn"]),
    ("qa-p1-ml-adjacent-dedupe", ["-U", "-c", "a|$", "qa/two"]), ("qa-p1-ml-start-count", ["-U", "-c", "^", "qa/t3"]),
    ("qa-p1-parallel-text-bom", ["-j8", "-anob", "hit", "qa/parallel-bom"]), ("qa-p1-serial-text-bom", ["-j1", "-anob", "hit", "qa/parallel-bom"]),
    ("qa-p1-zip-plain-gz", ["-z", "hit", "qa/plain.gz"]), ("qa-p1-zip-bad-magic", ["-z", "hit", "qa/bad-magic.gz"]),
    ("qa-p1-zip-truncated", ["-zHn", "hit", "qa/truncate.gz"]),
    ("qa-p1-glob-max-filesize", ["-g", "long.bin", "--max-filesize", "100", "-l", "hit", "qa/walk"]),
    ("qa-p1-glob-max-filesize-fits", ["-g", "long.bin", "--max-filesize", "2000", "-l", "hit", "qa/walk"]),
    ("qa-p1-type-add-unknown-include", ["--type-add", "qa:include:qb", "hit", "qa/typo"]),
    ("qa-p1-type-add-bad-name", ["--type-add", "bad-name:*.txt", "-tbad-name", "hit", "qa/typo"]),
    ("qa-p1-type-add-empty-include", ["--type-add", "qa:include:", "-tqa", "hit", "qa/typo"]),
    ("qa-p1-type-add-trailing-comma", ["--type-add", "qa:include:rust,", "hit", "qa/typo"]),
    ("qa-p1-type-add-extra-colon", ["--type-add", "qa:*.x:y", "hit", "qa/typo"]),
    ("qa-p1-type-add-valid-include", ["--type-add", "qa:include:rust,c", "-tqa", "--files", "qa/walk"]),
    ("qa-p2-pcre-linebreak", ["-P", "-o", r"\R", "qa/px"]), ("qa-p2-pcre-linebreak-ml", ["-PU", "-o", r"a\Rb", "qa/cr"]),
    ("qa-p2-pcre-backtrack", ["-P", "-x", "(a+)+b", "qa/backtrack"]),
]: case(name, *flags,
        native_rg=not any(flag in {"-P", "-PU", "-PUon", "--engine", "--auto-hybrid-regex", "-z", "-zHn"} for flag in flags),
        posix_only="qa/large-l" in flags)
for name, flags in [
    ("qa2-p0-nul-ml-across", ["-U", "--null-data", "-Hnob", r"bar\x00baz", "qa2/embedded"]),
    ("qa2-p0-nul-ml-across-json", ["-U", "--null-data", "--json", r"bar\x00baz", "qa2/embedded"]),
    ("qa2-p0-nul-ml-lf", ["-U", "--null-data", r"foo\nbar", "qa2/embedded"]),
    ("qa2-p0-nul-ml-lf-json", ["-U", "--null-data", "--json", r"foo\nbar", "qa2/embedded"]),
    ("qa2-p0-nul-ml-count", ["-U", "--null-data", "-c", r"foo\nbar", "qa2/embedded"]),
    ("qa2-p0-nul-ml-count-matches", ["-U", "--null-data", "--count-matches", r"bar\x00baz", "qa2/embedded"]),
    ("qa2-p0-nul-ml-only", ["-U", "--null-data", "-o", r"a.\x00b", "qa2/embedded"]),
    ("qa2-p0-nul-ml-context", ["-U", "--null-data", "-n", "-A1", r"o\nb", "qa2/embedded"]),
    ("qa2-p0-nul-ml-literal", ["-U", "--null-data", "-n", "baz", "qa2/embedded"]),
    ("qa2-p0-nul-replace-lf", ["--null-data", "-r", "X\nY", "bar", "qa2/embedded"]),
    ("qa2-p0-nul-replace-lf-only", ["--null-data", "-o", "-r", "<$0>\n", "bar", "qa2/embedded"]),
    ("qa2-p0-nul-ml-replace-lf", ["-U", "--null-data", "-n", "-r", "X\nY", r"r\x00b", "qa2/embedded"]),
    ("qa2-p1-ml-lookahead-capture", ["-PUo", "-r", "<$1>", r"foo(?=\n(bar))", "qa/look"]),
    ("qa2-p1-ml-lookbehind-capture", ["-PUo", "-r", "<$1>", r"(?<=(foo)\n)bar", "qa/look"]),
    ("qa2-p1-ml-lookahead-capture-json", ["-PU", "--json", "-r", "<$1>", r"foo(?=\n(bar))", "qa/look"]),
    ("qa2-p1-ml-eof-only-count", ["-U", "-c", r"\z", "qa2/eof"]),
    ("qa2-p1-ml-eof-only-count-matches", ["-U", "--count-matches", r"\z", "qa2/eof"]),
    ("qa2-p1-ml-eof-only-lines", ["-U", "-n", "--column", r"\z", "qa2/eof"]),
    ("qa2-p1-ml-eof-only-only", ["-U", "-o", r"\z", "qa2/eof"]),
    ("qa2-p1-ml-eof-only-json", ["-U", "--json", r"\z", "qa2/eof"]),
    ("qa2-p1-ml-eof-alt-count", ["-U", "-c", r"foo|\z", "qa2/eof3"]),
    ("qa2-p1-ml-hits-list", ["-U", "-l", r"hit|\n", "qa2/hits"]),
    ("qa2-p1-ml-hits-quiet", ["-U", "-q", r"hit|\n", "qa2/hits"]),
    ("qa2-p1-ml-hits-without", ["-U", "--files-without-match", r"hit|\n", "qa2/hits"]),
    ("qa2-p1-ml-hits-count", ["-U", "-c", r"hit|\n", "qa2/hits"]),
    ("qa2-p1-ml-hits-count-matches", ["-U", "--count-matches", r"hit|\n", "qa2/hits"]),
    ("qa2-p1-zip-bz2-truncated", ["-zHn", "hit", "qa2/t5.bz2"]), ("qa2-p1-zip-bz2-flip", ["-zHn", "hit", "qa2/flip.bz2"]),
    ("qa2-p1-zip-bz2-second", ["-zHn", "hit", "qa2/two.bz2"]), ("qa2-p1-zip-zst-truncated", ["-zHn", "hit", "qa2/t5.zst"]),
    ("qa2-p1-zip-zst-flip", ["-zHn", "hit", "qa2/flip.zst"]), ("qa2-p1-zip-zst-second", ["-zHn", "hit", "qa2/two.zst"]),
    ("qa2-p1-zip-lz4-truncated", ["-zHn", "hit", "qa2/t5.lz4"]), ("qa2-p1-zip-lz4-flip", ["-zHn", "hit", "qa2/flip.lz4"]),
    ("qa2-p1-zip-lz4-second", ["-zHn", "hit", "qa2/two.lz4"]), ("qa2-p1-zip-xz-truncated", ["-zHn", "hit", "qa2/t5.xz"]),
    ("qa2-p1-zip-xz-flip", ["-zHn", "hit", "qa2/flip.xz"]), ("qa2-p1-zip-xz-second", ["-zHn", "hit", "qa2/two.xz"]),
    ("qa2-p1-trim-replace", ["--trim", "-r", "X", " +", "qa2/trimr"]),
    ("qa2-p1-ml-only-trim", ["-U", "-o", "--trim", r"a\n b", "qa/trim"]),
    ("qa2-p1-ml-only-trim-replace", ["-U", "-o", "--trim", "-r", "<$0>", r"a\n b", "qa/trim"]),
    ("qa2-p1-ml-omit-count", ["-U", "-r", "<$0|$1|$2|${n}|$$|${missing}>", "-M8", "^|$", "qa2/ml"]),
    ("qa2-p1-ml-omit-preview", ["-U", "-r", "XY", "-M8", "--max-columns-preview", "^|$", "qa2/ml"]),
    ("qa2-p1-type-add-emoji", ["--type-add", "\U0001F600:*.txt", "hit", "qa/typo"]),
    ("qa2-p1-type-add-accented", ["--type-add", "\u00e91:*.rs", "-t\u00e91", "--files", "qa/walk"]),
]: case(name, *flags,
        native_rg=not any(flag in {"-PUo", "-PU", "-zHn"} for flag in flags))
for name, flags in [
    ("qa3-p0-nul-ml-caret-tail", ["-U", "--null-data", "-nob", "^tail", "qa3/records"]),
    ("qa3-p0-nul-ml-caret-two", ["-U", "--null-data", "-nob", "^two", "qa3/records"]),
    ("qa3-p0-nul-ml-dollar-two", ["-U", "--null-data", "-nob", "two$", "qa3/records"]),
    ("qa3-p0-nul-ml-dollar-middle", ["-U", "--null-data", "-nob", "middle$", "qa3/records"]),
    ("qa3-p0-nul-ml-dollar-one", ["-U", "--null-data", "-nob", "one$", "qa3/records"]),
    ("qa3-p0-nul-ml-start-tail", ["-U", "--null-data", "-nob", r"\Atail", "qa3/records"]),
    ("qa3-p0-nul-ml-caret-short", ["-U", "--null-data", "-c", "^c", "qa3/short"]),
    ("qa3-p1-ml-only-omit", ["-U", "-o", "-M3", r"abcdef|\nQ", "qa3/columns"]),
    ("qa3-p1-ml-only-preview", ["-U", "-o", "-M3", "--max-columns-preview", r"abcdef|\nQ", "qa3/columns"]),
    ("qa3-p1-ml-only-omit-n", ["-U", "-on", "-M3", r"abcdef|\nQ", "qa3/columns"]),
    ("qa3-p1-ml-only-preview-color", ["-U", "-o", "-M3", "--max-columns-preview", "--color=always", r"abcdef|\nQ", "qa3/columns"]),
    ("qa3-p1-ml-only-fits", ["-U", "-o", "-M6", r"abcdef|\nQ", "qa3/columns"]),
    ("qa3-p2-ml-list-stats", ["-U", "-l", "--stats", r"hit|\nQ", "qa3/mult"]),
    ("qa3-p2-ml-quiet-stats", ["-U", "-q", "--stats", r"hit|\nQ", "qa3/mult"]),
    ("qa3-p2-ml-without-stats", ["-U", "--files-without-match", "--stats", r"hit|\nQ", "qa3/mult"]),
    ("qa3-p2-ml-count-stats", ["-U", "-c", "--stats", r"hit|\nQ", "qa3/mult"]),
    ("qa3-p2-ml-list-invert-stats", ["-U", "-l", "-v", "--stats", r"o\nb", "qa3/two"]),
    ("qa3-p2-pcre-nul-escape", ["-PU", "--null-data", "-nob", r"^two\0tail", "qa3/records"]),
    ("qa3-p2-pcre-nul-escape-match", ["-PU", "--null-data", "-nob", r"two\0", "qa3/records"]),
    ("qa3-p2-pcre-octal-escape", ["-P", "-c", r"a\011b", "qa3/octal"]),
    ("qa3-p2-pcre-octal-class", ["-P", "-ab", "-o", r"[\0-\07]", "qa3/octal"]),
]: case(name, *flags,
        native_rg=not (name.startswith("qa3-p0") or any(flag in {"-PU", "-P"} for flag in flags)))
for name, flags in [
    ("qa4-p0-nul-ml-caret-eats", ["-U", "--null-data", "-nob", r"^tail|two\x00", "qa4/mixed"]),
    ("qa4-p0-nul-ml-start-eats", ["-U", "--null-data", "-nob", r"\Atail|two\x00", "qa4/mixed"]),
    ("qa4-p0-nul-ml-caret-eats-count", ["-U", "--null-data", "-c", r"^tail|two\x00", "qa4/mixed"]),
    ("qa4-p0-nul-ml-start-eats-term", ["-U", "--null-data", "-nob", r"\Atail|zz\x00", "qa4/term"]),
    ("qa4-p0-nul-ml-dollar-eats", ["-U", "--null-data", "-nob", r"one$|two\x00", "qa4/mixed"]),
    ("qa4-p0-nul-ml-end-eats", ["-U", "--null-data", "-nob", r"one\z|two\x00", "qa4/mixed"]),
    ("qa4-p0-nul-ml-end-eats-tail", ["-U", "--null-data", "-nob", r"tail\z|two\x00", "qa4/mixed"]),
    ("qa4-p0-nul-ml-end-eats-term", ["-U", "--null-data", "-nob", r"tail\z|zz\x00", "qa4/term"]),
    ("qa4-p0-nul-ml-caret-eats-nl", ["-U", "--null-data", "-nob", r"^c|zz\x00", "qa4/nl"]),
    ("qa4-p0-nul-ml-dollar-eats-nl", ["-U", "--null-data", "-nob", r"b$|zz\x00", "qa4/nl"]),
    ("qa4-p0-nul-ml-multi-eats-nl", ["-U", "--null-data", "-nob", r"(?m)^c|zz\x00", "qa4/nl"]),
    ("qa4-p0-nul-ml-nul-then-caret", ["-U", "--null-data", "-nob", r"one\x00^tail", "qa4/mixed"]),
    ("qa4-p0-nul-ml-nul-then-start", ["-U", "--null-data", "-nob", r"one\x00\Atail", "qa4/mixed"]),
    ("qa4-p0-nul-ml-caret-lines", ["-U", "--null-data", "-nob", r"^c", "qa4/nl"]),
    ("qa4-p0-nul-ml-dollar-lines", ["-U", "--null-data", "-nob", r"b$", "qa4/nl"]),
    ("qa4-p0-nul-ml-end-lines", ["-U", "--null-data", "-nob", r"tail\z", "qa4/term"]),
    ("qa4-p0-nul-ml-pcre-caret-eats", ["-PU", "--null-data", "-nob", r"^tail|two\x00", "qa4/mixed"]),
    ("qa4-p0-nul-ml-pcre-start-eats", ["-PU", "--null-data", "-nob", r"\Atail|two\x00", "qa4/mixed"]),
    ("qa4-p0-nul-ml-pcre-caret", ["-PU", "--null-data", "-nob", r"^tail", "qa4/mixed"]),
    ("qa4-p0-nul-ml-pcre-end-eats", ["-PU", "--null-data", "-nob", r"one\z|two\x00", "qa4/mixed"]),
]: case(name, *flags, native_rg=False)
for name, flags in [
    ("qa-p1-hyperlink-file-encoded", ["-Hn", "--color=always", "--hyperlink-format", "file", "hit", "qa/strange #%.txt"]),
    ("qa-p1-hyperlink-path-encoded", ["--color", "always", "--hyperlink-format", "x://{path}", "-l", "hit", "qa/strange #%.txt", "qa/odd q?&=+,;@$!'()*[]~.txt"]),
]: case(name, *flags, posix_only=True)

for name, flags in [
    ("p1-glob-brace", ["--files", "-g", "*.{rs,go}", "p1/g"]),
    ("p1-glob-brace-nested", ["--files", "-g", "*.{r{s,x},go}", "p1/g"]),
    ("p1-glob-brace-negated", ["--files", "-g", "!*.{rs,go}", "p1/g"]),
    ("p1-glob-brace-chained", ["--files", "-g", "{a,b}b.{rs,go}", "p1/g"]),
    ("p1-glob-brace-empty-alt", ["--files", "-g", "a{,b}.rs", "p1/g"]),
    ("p1-glob-brace-path", ["--files", "-g", "{sub/d.rs,x.txt}", "p1/g"]),
    ("p1-iglob-brace", ["--files", "--iglob", "*.{RS,JAVA}", "p1/g"]),
    ("p1-type-add-brace", ["--files", "--type-add", "br:*.{rs,java}", "-t", "br", "p1/g"]),
    ("p1-type-add-brace-not", ["--files", "--type-add", "br:*.{rs,java}", "-T", "br", "p1/g"]),
    ("p1-glob-unclosed-class", ["--files", "-g", "[", "p1/g"]),
    ("p1-glob-unclosed-brace", ["--files", "-g", "*.{rs", "p1/g"]),
    ("p1-glob-bad-range", ["--files", "-g", "[z-a]", "p1/g"]),
    ("p1-gitignore-brace", ["--files", "--no-require-git", "p1/gi"]),
    ("p1-quiet-without-all-match", ["-q", "--files-without-match", "hit", "p1/g"]),
    ("p1-quiet-without-some-miss", ["-q", "--files-without-match", "rs", "p1/g"]),
    ("p1-count-only", ["-c", "-o", "hit", "p1/m.txt"]),
    ("p1-count-only-invert", ["-v", "--count-matches", "hit", "p1/m.txt"]),
    ("p1-class-intersect", ["-o", "[a-z&&b]", "p1/set.txt"]),
    ("p1-class-difference", ["-o", "[a-z--[aeiou]]", "p1/set.txt"]),
    ("p1-class-greek", ["-o", "[\\p{L}&&\\p{Greek}]+", "p1/set.txt"]),
    ("p1-class-greek-auto", ["--engine", "auto", "-o", "[\\p{L}&&\\p{Greek}]+", "p1/set.txt"]),
    ("p1-class-greek-hybrid", ["--auto-hybrid-regex", "-o", "[\\p{L}&&\\p{Greek}]+", "p1/set.txt"]),
    ("p1-class-symmetric", ["-o", "[a-c~~[b-d]]", "p1/set.txt"]),
    ("p1-class-nested-negated", ["-io", "[[^a]&&[a-c]]", "p1/set.txt"]),
    ("p1-class-dash-op", ["-o", "[!--]", "p1/set.txt"]),
    ("p1-class-pcre-literal", ["-P", "-o", "[[x&&]+", "p1/set.txt"]),
    ("p1-uuu-binary", ["-uuu", "-c", "hit", "p1/bin"]),
    ("p1-text-then-binary", ["-a", "--binary", "-c", "hit", "p1/bin"]),
    ("p1-binary-then-text", ["--binary", "-a", "-c", "hit", "p1/bin"]),
    ("p1-text-then-no-binary", ["-a", "--no-binary", "-c", "hit", "p1/bin"]),
    ("p1-multiline-late-nul-walk", ["-U", "-c", "hit", "p1/bin"]),
    ("p1-multiline-late-nul-explicit", ["-U", "-n", "hit", "p1/bin/big"]),
    ("p1-multiline-late-nul-binary", ["-U", "--binary", "-c", "hit", "p1/bin"]),
    ("p1-after-zero-context", ["-n", "-A0", "-C1", "hit", "p1/ctx.txt"]),
    ("p1-before-zero-context", ["-n", "-B0", "-C1", "hit", "p1/ctx.txt"]),
    ("p1-passthru-after-context", ["-n", "-A1", "--passthru", "hit", "p1/ctx.txt"]),
    ("p1-passthru-invert-max", ["-n", "-v", "-m1", "--passthru", "hit", "p1/ctx.txt"]),
    ("p1-passthru-max", ["-n", "-m1", "--passthru", "hit", "p1/ctx.txt"]),
    ("p1-invert-only", ["-v", "-o", "hit", "p1/ctx.txt"]),
    ("p1-vimgrep-no-line", ["--vimgrep", "-N", "hit", "p1/ctx.txt"]),
    ("p1-vimgrep-column-off", ["--vimgrep", "-b", "hit", "p1/m.txt"]),
    ("p1-column-quiet", ["--column", "-q", "hit", "p1/ctx.txt"]),
    ("p1-word-then-line", ["-w", "-x", "-c", "hit", "p1/m.txt"]),
    ("p1-line-then-word", ["-x", "-w", "-c", "hit", "p1/m.txt"]),
    ("p1-invert-max-count-only", ["-v", "-m1", "-c", "hit", "p1/ctx.txt"]),
]: case(name, *flags)

BT_ALPHA = ".{0,40}alpha_marker.{0,40}"
BT_ALTS = ".{0,60}(alpha_marker|beta_token|gamma_symbol|delta_flag).{0,60}"
for name, flags in [
    ("bt-alpha-only", ["-a", "-o", BT_ALPHA, "bt/blob.bin"]),
    ("bt-alpha-only-offset", ["-a", "-o", "-b", BT_ALPHA, "bt/blob.bin"]),
    ("bt-alpha-count", ["-a", "--count-matches", BT_ALPHA, "bt/blob.bin"]),
    ("bt-alpha-lines", ["-a", "-c", BT_ALPHA, "bt/blob.bin"]),
    ("bt-alpha-binary", ["-l", BT_ALPHA, "bt/blob.bin"]),
    ("bt-alpha-binary-tail", ["-l", "tail alpha_marker", "bt/blob.bin"]),
    ("bt-without-binary", ["--files-without-match", BT_ALPHA, "bt/miss.bin"]),
    ("bt-without-binary-nul", ["--files-without-match", "tail", "bt/nul.bin", "bt/blob.bin"]),
    ("bt-alts-only", ["-a", "-o", BT_ALTS, "bt/blob.bin"]),
    ("bt-alts-only-offset", ["-a", "-o", "-b", BT_ALTS, "bt/blob.bin"]),
    ("bt-alts-count", ["-a", "--count-matches", BT_ALTS, "bt/blob.bin"]),
    ("bt-alts-ascii-only", ["-a", "-o", "-b", BT_ALTS, "bt/nul.bin"]),
    ("bt-alpha-ascii-only", ["-a", "-o", "-b", BT_ALPHA, "bt/nul.bin"]),
    ("bt-close-alpha", ["-a", "-o", "-b", BT_ALPHA, "bt/close.bin"]),
    ("bt-close-alts", ["-a", "-o", "-b", BT_ALTS, "bt/close.bin"]),
    ("bt-close-short", ["-a", "-o", "-b", ".{0,12}(alpha_marker|beta_token|gamma_symbol|delta_flag).{0,12}", "bt/close.bin"]),
    ("bt-close-class", ["-a", "-o", "-b", "[a-z]{0,20}_(marker|token|symbol|flag)", "bt/close.bin"]),
    ("bt-miss-alpha", ["-a", "-o", BT_ALPHA, "bt/miss.bin"]),
    ("bt-miss-alts", ["-a", "-c", BT_ALTS, "bt/miss.bin"]),
    ("bt-bounded-only", ["-o", "-b", "a.{0,50}b", "bt/long.txt"]),
    ("bt-bounded-count", ["--count-matches", "a.{0,50}b", "bt/long.txt"]),
    ("bt-bounded-lazy", ["-o", "-b", "a.{0,50}?b", "bt/long.txt"]),
    ("bt-bounded-class", ["-o", "-b", "a[^b]{0,50}b", "bt/long.txt"]),
    ("bt-bounded-nested", ["-c", "(?:a.{0,8}){1,6}b", "bt/long.txt"]),
    ("bt-word-blob", ["-a", "-w", "-o", "-b", ".{0,8}gamma_symbol", "bt/blob.bin"]),
    ("bt-word-close", ["-a", "-w", "-o", "-b", "alpha_marker|beta_token|gamma_symbol|delta_flag", "bt/close.bin"]),
    ("bt-word-invalid", ["-a", "-w", "-o", "-b", "gamma_symbol|ab|cd", "bt/word.bin"]),
    ("bt-word-invalid-bounded", ["-a", "-w", "-o", "-b", ".{0,3}gamma_symbol.?", "bt/word.bin"]),
    ("bt-word-invalid-bytes", ["-a", "-w", "--no-unicode", "-o", "-b", "gamma_symbol", "bt/word.bin"]),
    ("bt-not-boundary-invalid", ["-a", "-o", "-b", r"\Bcd|\Bmma", "bt/word.bin"]),
    ("bt-half-boundary-invalid", ["-a", "-o", "-b", r"\b{start-half}[a-z]+\b{end-half}", "bt/word.bin"]),
]: case(name, *flags, budget=10.0)
case("bt-dfa-grow-parallel", "--sort", "none", "-j", "16", "-a", "-c", "a.{0,50}b", "bt/nul.bin", budget=10.0, repeat=40)
case("bt-dfa-grow-parallel-only", "--sort", "none", "-j", "8", "-a", "-o", "-b", "a.{0,50}b", "bt/nul.bin", budget=10.0, repeat=8)
case("bt-alts-parallel-only", "--sort", "none", "-j", "4", "-a", "-o", "-b", BT_ALTS, "bt/blob.bin", budget=10.0, repeat=4)

def bt_noise(seed, size):
    out = bytearray()
    counter = 0
    while len(out) < size:
        out += hashlib.sha256(f"{seed}:{counter}".encode()).digest()
        counter += 1
    return bytes(out[:size]).replace(b"\n", b"\x00")

def bt_fixture(write):
    words = [b"alpha_marker", b"beta_token", b"gamma_symbol", b"delta_flag"]
    parts = [b"\x00" * (2 * 1024 * 1024 + 4096)]
    for i in range(48):
        parts.append(bt_noise(f"pre{i}", 40 + i * 7))
        parts.append(words[i % 4])
        parts.append("\u00e9\u20ac\U0001f600".encode() if i % 3 == 0 else bt_noise(f"post{i}", 5 + i % 50))
        parts.append(b"\x00" * (1000 + i * 997))
        parts.append(bt_noise(f"bad{i}", 300 + i * 11))
    parts.append(b"\x00" * (1024 * 1024))
    parts.append(b"\ntail alpha_marker line\n")
    write("bt/blob.bin", b"".join(parts))
    nul = [b"\x00" * (2 * 1024 * 1024 + 7)]
    for i in range(24):
        nul.append(b"xx " + words[(i * 3) % 4] + b" y" * (i % 5) + b"\x00" * (500 + i * 301) + b"\x01\x7f" * (i % 7))
    nul.append(b"\x00" * 65536 + b"\n")
    write("bt/nul.bin", b"".join(nul))
    close = [b"\x00" * 4096]
    for i in range(400):
        close.append(words[i % 4])
        close.append(bt_noise(f"gap{i}", 10 + (i * 7) % 21))
        if i % 9 == 0:
            close.append("\u00fc\u65e5\u672c".encode())
    close.append(b"\x00" * 4096 + b"\n")
    write("bt/close.bin", b"".join(close))
    write("bt/miss.bin", b"\x00" * (3 * 1024 * 1024) + bt_noise("miss", 256 * 1024) + b"alpha_marke\x00beta_toke" + b"\x00" * 4096)
    long_lines = [
        b"a" * (512 * 1024) + b"b\n",
        "\u00e9".encode() + b"a" * (1024 * 1024) + b"x" * 60 + b"ab\n",
        "\u00e9".encode() + b"".join(b"a" + b"x" * (i % 70) + b"b" + b"z" * 9 for i in range(300)) + b"\n",
        b"".join(b"a" + b"x" * (i % 70) + b"b" + b"z" * 9 for i in range(300)) + b"\n",
    ]
    write("bt/long.txt", b"".join(long_lines))
    write("bt/word.bin", b"\n".join([
        b"gamma_symbol\xff", b"\x00gamma_symbol\x00", b"\xffgamma_symbol", b"\xff gamma_symbol\xff gamma_symbol",
        b"x\xc3gamma_symbol", b"\xe2\x82gamma_symbol!", b"gamma_symbol\xc3\xa9", b"\xc3\xa9gamma_symbol",
        b"\xff\xffab gamma_symbol\xff", b"ab\xffcd ab-cd", b"\xe2\x82\xacab\xe2\x82", b"",
    ]))

def fixture(root):
    def write(name, data):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode() if isinstance(data, str) else data)
    write("tree/a/b", "foo\nbar\nFoo food foo\n\nfn hello_world(x)\nstruct X {\nenum Z\nfoo\n")
    write("tree/a+", "foo +\n")
    write("tree/a.rs", "foo\nfoobar foo\nbar42\nfn alpha(x)\n")
    write("tree/b.txt", "head\nfoo\nmid\nmid2\nend\n\nfoo\n")
    write("tree/c.RS", "FOO\nFoo\nfoo\n")
    write("tree/.hidden", "foo hidden\n")
    write("tree/empty", "")
    write("tree/none", "a.b\nabc\n987!\n")
    write("patterns.txt", "foo\nbar\nstruct\nenum\nfn \n")
    write("invalid-utf8", b"\xff foo\n")
    write("empty", "")
    write("no-final", "first\nfoo")
    write("crlf", b"foo\r\nbar\r\nfoo foo\r\n")
    write("binary", b"\0foo\n")
    write("binary-tree/nul", b"\0foo\n")
    write("binary-tree/plain", b"foo\n")
    (root / "ignored/.git").mkdir(parents=True)
    write("ignored/.gitignore", "*.log\n!keep.log\ndeep/**/skip.txt\nonlydir/\n/anchored\nspace\\ name\n")
    write("ignored/.ignore", "*.tmp\n!allowed.tmp\nkeep.log\n")
    write("ignored/.rgignore", "!keep.log\n")
    for name in ["drop.log", "keep.log", "drop.tmp", "allowed.tmp", "plain", "anchored", "space name", "onlydir/x", "deep/skip.txt", "deep/more/skip.txt", "deep/more/keep", "deep/anchored"]:
        write("ignored/" + name, "foo\n")
    write("compressed.gz", gzip.compress(b"foo\nbar\nfoo foo\n", mtime=0))
    write("huge", "x" * 131070 + "needle" + "x" * 131070 + "\n")
    write("stream", "blank\n" * 21844 + "needle\n" + "after\n" * 4 + "blank\n" * 21844 + "needle\n")
    pad_a = "filler line padding 0123456789\n" * 8456
    pad_b = "x" * (262144 - len(pad_a) - 3) + "fn edge_256k(x) PyObject_HEAD\n"
    pad_c = "y" * (266240 - len(pad_a) - len(pad_b) - 4) + "struct Edge266k { PyTuple\n"
    pad_d = "z" * 4090 + "enum EdgeEnd PyLong\nfoo foobar foo\n"
    write("chunk256k", pad_a + pad_b + pad_c + pad_d)
    (root / "hidden-neg/.git").mkdir(parents=True)
    write("hidden-neg/.gitignore", ".idea/\n!/Platforms/Android/testbed/.idea/\n/Platforms/Android/testbed/.idea/*\n!/Platforms/Android/testbed/.idea/inspectionProfiles/\n*.pyc\n!keep.pyc\n")
    for name in ("Platforms/Android/testbed/.idea/inspectionProfiles/Project_Default.xml", "Platforms/Android/testbed/.idea/workspace.xml", "Other/.idea/x.xml", "keep.pyc", "drop.pyc", ".hidden_other", "plain.txt"):
        write("hidden-neg/" + name, "xml\n")
    (root / "many-rules/.git").mkdir(parents=True)
    rules_225 = [f"gen_exact_{i}" for i in range(100)] + [f"*.ext{i}" for i in range(90)] + [f"/anchor_dir/file_{i}" for i in range(20)] + [
        "*.pyc", "!keep.pyc", "!gen_exact_42", "gen_exact_42/", "libpython*.a", "!**/*.keep.ext5",
        ".idea/", "!/app/.idea/", "/app/.idea/*", "!/app/.idea/keep.xml",
        "tmp_pref_0*", "tmp_pref_1*", "tmp_pref_2*", "tmp_pref_3*", "tmp_pref_4*",
    ]
    assert len(rules_225) == 225
    write("many-rules/.gitignore", "\n".join(rules_225) + "\n")
    for name in ("gen_exact_7", "gen_exact_42", "sub/gen_exact_42/nested.txt", "a.ext88", "sub/b.keep.ext5", "drop.pyc", "keep.pyc", "anchor_dir/file_19", "sub/anchor_dir/file_19", "libpython3.14.a", "tmp_pref_3_x", "app/.idea/keep.xml", "app/.idea/drop.xml", "other/.idea/drop.xml", "plain.py"):
        write("many-rules/" + name, "ok\n")
    write("py-tree/mod.c", "Py_INCREF(x);\nPyObject *o;\nPyDict_New();\npylong_helper();\nPyList_Append(a, b);\nPyTuple_Pack(1, o);\nPyLong_FromLong(42);\nPyLonger_NotWord();\n")
    write("py-tree/other.py", "def f():\n    return 1\n# PyTuple comment\n# pyobject lower\n")
    write("py-lines/exact_lines.txt", "PyObject\nPyDict\nPyList extra\nPyTuple\nPyLong\npylong\n")
    edge_head = "foo_a ns_item_a1\n"
    edge_mid_pad = "foo_x ns_item_xx filler line 0123456789\n" * 6550
    edge_cross = "x" * (262144 - len(edge_head) - len(edge_mid_pad) - 2) + "foo_c FOO_D ns_item_e5 NS_ITEM_F6\n"
    edge_tail = "y" * 4096 + "\nfoo_e ns_item_h8"
    write("edge256k", edge_head + edge_mid_pad + edge_cross + edge_tail)
    (root / "complex-ignore/.git").mkdir(parents=True)
    write(
        "complex-ignore/.gitignore",
        "*~\n!keep~\n*.o.tmp\n*_pb2.py\n/prefix.*\n!/prefix.keep\ntmp_*\n!tmp_keep\nDoc/build/\nLib/site-packages/*\n!Lib/site-packages/keep.py\nbuild/*\n!build/keep/\n",
    )
    write("complex-ignore/sub/.gitignore", "!nested.o.tmp\n!drop~\nlocal_*\n")
    for name in (
        "drop~",
        "keep~",
        "a.o.tmp",
        "a.tmp",
        "proto_pb2.py",
        "prefix.log",
        "prefix.keep",
        "sub/prefix.log",
        "sub/nested.o.tmp",
        "sub/drop~",
        "sub/local_drop",
        "sub/plain.py",
        "tmp_drop",
        "tmp_keep",
        "Doc/build/index.html",
        "Doc/src/index.rst",
        "Lib/site-packages/drop.py",
        "Lib/site-packages/keep.py",
        "build/drop.o",
        "build/keep/kept.txt",
    ):
        write("complex-ignore/" + name, "ok\n")
    write("size-edges/empty.txt", b"")
    exact_256k = b"EDGE_MARKER start\n" + b"a" * (262144 - 18 - 16) + b"EDGE_MARKER end\n"
    assert len(exact_256k) == 262144
    write("size-edges/exact256k.txt", exact_256k)
    over_256k = b"b" * 262140 + b"\nEDGE_MARKER over\n" + b"c" * 16384 + b"\nEDGE_MARKER tail"
    assert len(over_256k) > 266240
    write("size-edges/over256k.txt", over_256k)
    write("size-edges/bin_early_nul.dat", b"EDGE_MARKER " + b"x" * 100 + b"\0" + b"EDGE_MARKER\n")
    write("size-edges/bin_7k_nul.dat", b"EDGE_MARKER\n" + b"y" * 7000 + b"\0" + b"z" * 2000 + b"\n")
    write("size-edges/small.txt", b"EDGE_MARKER small\n")
    write("uni.txt", "foo 日本語 bar\nΔέλτα δέλτα\nПривет мир\nÉcole école\nKelvin Kelvin kelvin\nſtraße STRASSE strasse\n123 ٣٤٥\nmixed\tspace x\nひらがな カタカナ 漢字\n")
    write("rep.txt", "foo bar foo\nhello hello world\nprice $5 and $10\nabc123def\naabb ccc\n")
    write("ml.txt", "one foo\nbar two\nthree\nfoo\nbar\nx foo\nbaz bar foo\nbar end\n")
    write("ml2.txt", "a\nb a\nb\nzz\na\nb\n")
    write("enc/u8bom.txt", b"\xef\xbb\xbffoo bar\nbaz foo\n")
    utf16_text = "foo Привет\nbar\nfoo €\n"
    write("enc/u16le.txt", b"\xff\xfe" + utf16_text.encode("utf-16-le"))
    write("enc/u16be.txt", b"\xfe\xff" + utf16_text.encode("utf-16-be"))
    write("enc/u16le-nobom.txt", utf16_text.encode("utf-16-le"))
    write("enc/cp1252.txt", b"price \x80 5\ncaf\xe9 foo\n")
    zip_text = b"alpha\nbeta needle\ngamma\nneedle again\n"
    write("zip/plain.txt", zip_text)
    write("zip/t.gz", gzip.compress(zip_text, mtime=0))
    write("zip/t.bz2", bz2.compress(zip_text))
    write("zip/t.xz", lzma.compress(zip_text, format=lzma.FORMAT_XZ))
    write("zip/t.zst", base64.b64decode("KLUv/SQlKQEAYWxwaGEKYmV0YSBuZWVkbGUKZ2FtbWEKbmVlZGxlIGFnYWluCtBbfck="))
    write("zip/t.lz4", base64.b64decode("BCJNGGRApyQAAADyCWFscGhhCmJldGEgbmVlZGxlCmdhbW1hCg0AcCBhZ2FpbgoAAAAAA6cdxw=="))
    write("nulbin/a100.txt", b"NEEDLE start\n" + b"x" * 100 + b"\0\nNEEDLE after\n")
    filler = b"".join(b"f filler line %06d padding\n" % i for i in range(500))
    write("nulbin/b16k.txt", b"NEEDLE first\n" + filler + b"y" * (16384 - 13 - len(filler)) + b"\0zz\nNEEDLE after16k\n")
    big = b"".join((b"NEEDLE middle %06d\n" if i in (3000, 9000) else b"g filler line %06d padding\n") % i for i in range(10000))
    write("nulbin/c300k.txt", b"NEEDLE first\n" + big + b"w" * (307200 - 13 - len(big)) + b"\0\nNEEDLE after300k\n")
    write("nulbin/plain.txt", b"NEEDLE plain\n")
    write("nulbin/utf16.txt", b"\xff\xfe" + "NEEDLE wide\nother\n".encode("utf-16-le"))
    write("links/plain", "foo\n")
    write("w2/a.txt", "foo one\nbar\nbaz\nqux\nfoo two\nzz\nzz\nzz\nfoo three\n")
    write("w2/c.txt", b"foo\r\nbar\r\n")
    write("w2/d/b.txt", "  \tfoo indented\nnone\n")
    write("w2/d/ws.txt", b" \x0b\x0cfoo\n\t\tindented line\n")
    write("w2/d/e/long.txt", "aaaaaaaaaaaaaaaaaaaa foo bbbbbbbbbbbbbbbbbbbbbbbbbbbbbb foo cccccccccc\n")
    write("w2/nd.bin", b"foo one\0bar\0foo\ntwo\0")
    write("w2/custom.ign", "*.md\n")
    write("w2/rs.ign", "*.rs\n")
    write("w2/anch.ign", "/w2/repo/sub\n")
    write("w2/norepo/.gitignore", "*.log\n")
    for name in ("a.log", "a.txt", "B.TXT", ".hid"):
        write("w2/norepo/" + name, "x\n")
    (root / "w2/repo/.git/info").mkdir(parents=True)
    write("w2/repo/.git/info/exclude", "*.tmp\n")
    write("w2/repo/.gitignore", "*.log\n")
    for name in ("a.log", "a.tmp", "a.txt", "sub/c.md", "sub/d.rs"):
        write("w2/repo/" + name, "x\n")
    write("w2/ci/.ignore", "*.TXT\n")
    write("w2/ci/a.txt", "x\n")
    write("w2/ci/b.md", "x\n")
    write("w2/sizes/s10.txt", "x" * 9 + "\n")
    write("w2/sizes/s1500.txt", "x" * 1499 + "\n")
    write("w2/sizes/s2k.txt", "x" * 2047 + "\n")
    write("w2/sizes/s3k.txt", "x" * 3071 + "\n")
    for name in ("Makefile", "GNUmakefile", "rules.mk", "LICENSE", "COPYING.txt", "main.c", "util.h", "x.cpp", "notes.txt"):
        write("w2/types/" + name, "x\n")
    (root / "parent/.git").mkdir(parents=True)
    write("parent/.gitignore", "/nest/drop.txt\n/nest/deep/drop.*\n")
    write("parent/nest/.gitignore", "local.txt\n")
    for name in ("keep.txt", "drop.txt", "local.txt", "deep/drop.txt", "deep/keep.txt"):
        write("parent/nest/" + name, "foo\n")
    (root / "nested/.git").mkdir(parents=True)
    (root / "nested/child/.git").mkdir(parents=True)
    write("nested/.gitignore", "*.log\n")
    write("nested/.ignore", "*.bak\n")
    write("nested/child/.gitignore", "*.tmp\n")
    for name in ("keep", "drop.log", "child/keep.log", "child/drop.tmp", "child/drop.bak"):
        write("nested/" + name, "foo\n")
    write("worktree/.git", "gitdir: " + str(root / "metadata/worktrees/demo") + "\n")
    write("metadata/worktrees/demo/commondir", "../..\n")
    write("metadata/info/exclude", "excluded.txt\n")
    write("worktree/keep.txt", "foo\n")
    write("worktree/excluded.txt", "foo\n")
    write("excluded/.git/info/exclude", "drop.txt\n")
    write("excluded/drop.txt", "foo\n")
    write("excluded/keep.txt", "foo\n")
    write("qa/large-l", b"x\n" * 150000 + b"a\0hit\0b\n" + b"x\n" * 1050000)
    write("qa/parallel-bom", b"\xef\xbb\xbfhit\n" + b"x\n" * 1100000)
    write("qa/look", "foo\nbar\n")
    write("qa/cr", b"a\r\nb\r\n")
    write("qa/two", "a\nb\n")
    write("qa/t3", "aa\nb\naa\n")
    write("qa/nn", "ab\ncd")
    write("qa/pass", "pre\na\nb\npost\n")
    write("qa/trim", " a\n b\n")
    write("qa/col", "abc\ndef\n")
    write("qa/px", "aaaa\nfoo foo\n")
    write("qa/typo", "hit\n")
    write("qa/plain.gz", "hit plain\n")
    write("qa/plain-nul", b"a\nb\0")
    write("qa/nd2", b"ab\ncd\0xy\0ab\0")
    write("qa/bomnull", b"\xff\xfe" + "a\0b\0".encode("utf-16le"))
    write("qa/walk/long.bin", b"just a hit\n" * 100)
    write("qa/walk/x.rs", "hit\n")
    write("qa/backtrack", b"a" * 30 + b"\n")
    write("qa2/embedded", b"foo\nbar\0baz\0")
    write("qa2/eof", b"foo\nbar")
    write("qa2/eof3", b"foo\nbar\nbaz")
    write("qa2/trimr", b"   a\n b\n")
    write("qa2/ml", "one\nfoo\nbar\nx\nfoo\nbar\nbaz foo\nbar\n\nend")
    write("qa2/hits", b"hit\n" * 160000)
    damaged = dict(
        bz2=bz2.compress(b"miss\nhit first\nhit second\n"),
        xz=lzma.compress(b"miss\nhit first\nhit second\n"),
        zst=base64.b64decode("KLUv/QRY0QAAbWlzcwpoaXQgZmlyc3QKaGl0IHNlY29uZAqTfvnr"),
        lz4=base64.b64decode("BCJNGGRApxkAAADhbWlzcwpoaXQgZmlyc3QKAHBzZWNvbmQKAAAAAHssHwU="),
    )
    for ext, whole in damaged.items():
        write(f"qa2/t5.{ext}", whole[:-5])
        write(f"qa2/flip.{ext}", whole[:-2] + bytes([whole[-2] ^ 0x80]) + whole[-1:])
        write(f"qa2/two.{ext}", whole + whole[:-5])
    write("qa4/mixed", b"one\0tail")
    write("qa4/term", b"one\0tail\0")
    write("qa4/nl", b"a\nb\0c\nd\0e")
    write("qa3/records", b"one\nmiddle\0two\0tail\nend")
    write("qa3/short", b"c\0c\nc\0\0c")
    write("qa3/columns", b"abcdef\nxyz abcdef\n")
    write("qa3/mult", b"x hit hit\nabc\nnext hit\n")
    write("qa3/two", b"foo\nbar\nbaz\n")
    write("qa3/octal", b"a\tb\nx\0y\nz\x018\nq\x07w\n")
    verified = dict(
        bz2=bz2.compress((b"x" * 71 + b"\nhit verified\n") * 16000, 1),
        zst=base64.b64decode(
            "KLUv/QRY/AAAiHh4CmhpdCB2ZXJpZmllZAp4AwBh/1jIgQFoFRS0AUwAAAh4AQD8/zkQAkwAAAh4AQD8/zkQAkwAAAh4AQD8/zkQ"
            "AkwAAAh4AQD8/zkQAkwAAAh4AQD8/zkQAkwAAAh4AQD8/zkQAkwAAAh4AQD8/zkQAkwAAAh4AQD8/zkQAkwAAAh4AQD8/zkQAk0A"
            "AAh4AQB8QB0IAVVGWNM="),
    )
    for ext, whole in verified.items():
        write(f"qa3/blocks.{ext}", whole[:-2] + bytes([whole[-2] ^ 0x80]) + whole[-1:])
    qa_gzip = gzip.compress(b"miss\nhit first\nhit second\n", mtime=0)
    write("qa/truncate.gz", qa_gzip[:-5])
    write("qa/bad-magic.gz", bytes([qa_gzip[0] ^ 1]) + qa_gzip[1:])
    if os.name != "nt":
        write("qa/strange #%.txt", "hit\n")
        write("qa/odd q?&=+,;@$!'()*[]~.txt", "hit\n")
    for name in ("a.rs", "b.go", "c.java", "x.txt", "sub/d.rs", "ab.rs", "bb.go"):
        write(f"p1/g/{name}", "hit\n")
    write("p1/gi/.gitignore", "*.{rs,go}\n[z-a]\nkeep{.txt\n")
    for name in ("a.rs", "b.go", "c.txt", "keep{.txt"):
        write(f"p1/gi/{name}", "hit\n")
    write("p1/set.txt", "foo\nbar\nbaz\n\u0395\u03bb\u03bb\u03ac\u03b4\u03b1 abc\nAbc-&~x\n")
    write("p1/m.txt", "x hit hit\nabc\nnext hit\n")
    write("p1/ctx.txt", "a\nhit\nb\nc\nhit\nd\ne\nhit\n")
    write("p1/bin/big", b"hit\n" + b"x" * 100000 + b"\0\nhit\n")
    write("p1/bin/t.txt", "hit\n")
    bt_fixture(write)
    linked = True
    try:
        (root / "links/alias").symlink_to("plain")
        (root / "links/cycle").symlink_to(".", target_is_directory=True)
        (root / "edge-links").mkdir()
        (root / "edge-links/file").symlink_to("../links/plain")
        (root / "edge-links/dir").symlink_to("../tree/a", target_is_directory=True)
        (root / "edge-links/broken").symlink_to("../missing-target")
    except OSError:
        linked = False
    return linked


def json_mode(args):
    selected = False
    for argument in args:
        if argument == "--json": selected = True
        if argument in {"-c", "--count", "--count-matches", "-l", "--files-with-matches", "--files-without-match", "--files"}: selected = False
    return selected


def normalized(data, args, root=None):
    if "--hyperlink-format" in args and os.name != "nt":
        host = socket.gethostname().encode()
        if host: data = data.replace(b"//" + host + b"/", b"//<HOST>/")
    if root is not None:
        for spelling in sorted({str(root), str(root.resolve())}, key=len, reverse=True):
            data = data.replace(spelling.encode(), b"<ROOT>")
    if "--stats" in args:
        data = re.sub(rb"[0-9]+\.[0-9]+ seconds", b"<T> seconds", data)
    if not json_mode(args):
        return data
    def clean(value):
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items() if k not in {"elapsed", "elapsed_total"}}
        if isinstance(value, list):
            return [clean(v) for v in value]
        return value
    return json.dumps([clean(json.loads(line)) for line in data.splitlines()], sort_keys=True, separators=(",", ":")).encode()


def platform_expected(data, flags, root):
    if os.name != "nt":
        return data
    roots = sorted((arg for arg in flags if "/" in arg and (root / arg).exists()), key=len, reverse=True)
    def native_path(path):
        for spelling in roots:
            if path == spelling or path.startswith(spelling + "/"):
                return spelling + path[len(spelling):].replace("/", "\\")
        return path.replace("/", "\\")
    if json_mode(flags):
        events = json.loads(data)
        file_extra = 0
        total_extra = 0
        for event in events:
            details = event["data"]
            if "path" in details and "text" in details["path"]:
                path = details["path"]["text"]
                converted = native_path(path)
                details["path"]["text"] = converted
                extra = converted.count("\\") - path.count("\\")
                if event["type"] == "begin": file_extra = 0
                if event["type"] in {"begin", "match", "context"}:
                    file_extra += extra
                    total_extra += extra
                if event["type"] == "end": details["stats"]["bytes_printed"] += file_extra
            if event["type"] == "summary": details["stats"]["bytes_printed"] += total_extra
        return json.dumps(events, sort_keys=True, separators=(",", ":")).encode()
    data = data.replace(b"\x1b[35m", b"\x1b[36m")
    paths = [p.relative_to(root).as_posix().encode() for p in root.rglob("*") if p.is_file() or p.is_symlink()]
    for path in sorted(paths, key=len, reverse=True):
        data = data.replace(path, native_path(path.decode()).encode())
    return data


def feed(path, data):
    try:
        with open(path, "wb") as sink:
            sink.write(data)
    except (BrokenPipeError, OSError):
        pass


def run(binary, args, cwd, stdin=None, pipes=None):
    env = dict(os.environ, LC_ALL="C", RIPGREP_CONFIG_PATH="", NO_COLOR="1", KGREP_BYPASS="1")
    env.pop("HOSTNAME", None)
    if not pipes:
        result = subprocess.run([str(binary), *BASE, *args], cwd=cwd, input=(stdin or "").encode(), capture_output=True, env=env, timeout=90)
        return result.returncode, result.stdout, result.stderr
    writers, fifos, inherited = [], [], []
    for name, data in pipes.items():
        if name.startswith("/dev/fd/"):
            number = int(name[len("/dev/fd/"):])
            read_end, write_end = os.pipe()
            os.dup2(read_end, number)
            os.close(read_end)
            inherited.append(number)
            writers.append(threading.Thread(target=feed, args=(write_end, data)))
        else:
            path = Path(cwd) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists(): path.unlink()
            os.mkfifo(path)
            fifos.append(path)
            writers.append(threading.Thread(target=feed, args=(path, data)))
    try:
        process = subprocess.Popen([str(binary), *BASE, *args], cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, pass_fds=inherited)
    finally:
        for number in inherited: os.close(number)
    for writer in writers: writer.daemon = True; writer.start()
    stdout, stderr = process.communicate((stdin or "").encode(), timeout=90)
    for path, writer in zip(fifos, writers):
        while writer.is_alive():
            try:
                os.close(os.open(path, os.O_RDONLY | os.O_NONBLOCK))
            except OSError:
                pass
            writer.join(timeout=0.05)
    for writer in writers: writer.join(timeout=30)
    for path in fifos:
        path.unlink()
        if not any(path.parent.iterdir()): path.parent.rmdir()
    return process.returncode, stdout, stderr


def timestamp_cases(root, linked):
    names = ["timestamps/b/z", "timestamps/a", "timestamps/c"]
    for path in names:
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"hit\n")
        time.sleep(0.05)
    for path, accessed, modified in zip(names, (3, 2, 1), (1, 3, 1)):
        os.utime(root / path, (2_000_000_000 + accessed, 2_000_000_000 + modified))

    explicit = [names[2], names[1], names[0]]
    for mode, ascending, descending in (
        ("modified", [names[2], names[0], names[1]], [names[1], names[2], names[0]]),
        ("accessed", explicit, names),
        ("created", names, explicit),
    ):
        for flag, expected in (("--sort", ascending), ("--sortr", descending)):
            yield f"{flag[2:]}-{mode}", [flag, mode, "-j8", "--files", *explicit], expected

    if linked:
        link = "timestamps/link"
        (root / link).symlink_to("b/z")
    yield "sort-created-directory", ["--sort", "created", "--files", "timestamps"], [
        path.replace("/", os.sep) for path in names
    ]
    if linked:
        yield "sort-created-follow", ["--sort", "created", "--files", "-L", "timestamps"], None
        yield "sort-created-explicit-link", ["--sort", "created", "--files", names[2], link], [link, names[2]]

    if sys.platform == "darwin":
        epoch = "timestamps/epoch"
        (root / epoch).write_bytes(b"hit\n")
        os.utime(root / epoch, (0, 0))
        if (root / epoch).stat().st_birthtime == 0:
            yield "sort-created-epoch", ["--sort", "created", "--files", names[0], epoch], [epoch, names[0]]


def check_sort_and_host(binary, rg, root, linked):
    for name, flags, paths in timestamp_cases(root, linked):
        actual = run(binary, flags, root)[:2]
        if rg:
            expected = run(rg, flags, root)[:2]
        elif paths is not None:
            expected = (0, "".join(f"{path}\n" for path in paths).encode())
        else:
            code, output = actual
            lines = output.decode().splitlines()
            yield name, code == 0 and len(lines) == 4 and set(lines[:2]) == {"timestamps/b/z", "timestamps/link"}, actual
            continue
        yield name, actual == expected, (actual, expected)
    for flag in ("--sort", "--sortr"):
        flags = [flag, "modified", "-H", "hit", "-", "timestamps/a"]
        actual = run(binary, flags, root, "hit\n")[:2]
        lines = [b"timestamps/a:hit", b"<stdin>:hit"]
        if flag == "--sortr":
            lines.reverse()
        expected = run(rg, flags, root, "hit\n")[:2] if rg else (0, b"\n".join(lines) + b"\n")
        yield f"{flag[2:]}-missing-timestamp", actual == expected, (actual, expected)
    hyperlink_root = root.resolve()
    for name, fmt in (("default", "default"), ("custom", "x://{host}{path}?host={host}")):
        flags = ["--color", "always", f"--hyperlink-format={fmt}", "-Hn", "hit", "timestamps/a"]
        actual = run(binary, flags, hyperlink_root)[:2]
        if rg:
            expected = run(rg, flags, hyperlink_root)[:2]
            yield f"hyperlink-host-{name}", actual == expected and actual[0] == 0 and b"\x1b]8;;" in actual[1], (actual, expected)
        else:
            code, output = actual
            host = b"" if os.name == "nt" and name == "default" else socket.gethostname().encode()
            scheme = b"file" if name == "default" else b"x"
            prefix = b"\x1b]8;;" + scheme + b"://" + host + b"/"
            yield f"hyperlink-host-{name}", code == 0 and prefix in output, actual


def pipe_run(binary, args, cwd, reader):
    env = dict(os.environ, LC_ALL="C", RIPGREP_CONFIG_PATH="", NO_COLOR="1", KGREP_BYPASS="1")
    command = [str(binary), "--no-config", "--color", "never", *args]
    if reader == "ebadf":
        fd = os.open(cwd / "broken-pipe/small.txt", os.O_RDONLY)
        try:
            result = subprocess.run(command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=fd, stderr=subprocess.PIPE, env=env, timeout=90)
        finally:
            os.close(fd)
        return result.returncode, b"", result.stderr
    read_end, write_end = os.pipe()
    if reader == "closed":
        os.close(read_end)
    try:
        process = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=write_end, stderr=subprocess.PIPE, env=env)
    finally:
        os.close(write_end)
    line = b""
    if reader == "line":
        with os.fdopen(read_end, "rb", buffering=0) as source:
            while not line.endswith(b"\n"):
                chunk = source.read(1)
                if not chunk:
                    break
                line += chunk
    _, error = process.communicate(timeout=90)
    return process.returncode, line, error


def broken_pipe_cases(binary, rg, root):
    base = root / "broken-pipe"
    (base / "tables").mkdir(parents=True, exist_ok=True)
    (base / "small.txt").write_bytes(b"fn get_value() {}\n" * 50)
    (base / "large.txt").write_bytes(b"fn get_value() {}\n" * 200000)
    for i in range(16):
        (base / "tables" / f"part{i:02}.csv").write_bytes(b"id,label\n1,needle\n" * 20000)
    single = ["fn (get_|set_)", "broken-pipe/small.txt"]
    large = ["fn (get_|set_)", "broken-pipe/large.txt"]
    tables = ["-n", "needle|missing", "broken-pipe/tables", "-g*.csv"]
    for name, flags, reader, first in (
        ("single-preclosed", single, "closed", b""),
        ("large-first-line", large, "line", b"fn get_value() {}\n"),
        ("large-preclosed", large, "closed", b""),
        ("tables-preclosed", tables, "closed", b""),
        ("tables-first-line", tables, "line", None),
        ("tables-first-line-j1", ["-j1", *tables], "line", None),
        ("help-preclosed", ["--help"], "closed", b""),
        ("files-preclosed", ["--files", "broken-pipe/tables"], "closed", b""),
    ):
        for attempt in range(3):
            code, line, error = pipe_run(binary, flags, root, reader)
            ok = code != 2 and error == b""
            if first is not None:
                ok = ok and line == first
            else:
                ok = ok and re.fullmatch(rb"broken-pipe[/\\]tables[/\\]part\d\d\.csv:2:1,needle\r?\n", line) is not None
            if rg:
                refcode, refline, referror = pipe_run(rg, flags, root, reader)
                ok = ok and code == refcode and referror == b"" and (first is None or line == refline)
            yield f"broken-pipe-{name}-{attempt}", ok, (code, line[:120], error[:300])
    if os.name != "nt":
        for name, flags in (("single", single), ("large", large), ("tables", tables)):
            code, _, error = pipe_run(binary, flags, root, "ebadf")
            ok = code == 2 and len(error.splitlines()) == 1 and error.startswith(b"kgrep: ")
            yield f"write-failure-ebadf-{name}", ok, (code, error[:300])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, default=ROOT / ".artifacts/kgrep")
    parser.add_argument("--record-goldens", action="store_true")
    parser.add_argument("--record-missing", action="store_true")
    parser.add_argument("--real", action="append", default=[])
    args = parser.parse_args()
    binary = args.binary.resolve()
    rg = shutil.which("rg")
    golden_path = ROOT / "tests/golden.json"
    goldens = {} if args.record_goldens else json.loads(golden_path.read_text())
    if args.record_missing:
        args.record_goldens = True
    if os.name == "nt" and not args.record_goldens:
        goldens.update(json.loads((ROOT / "tests/golden-windows.json").read_text()))
    reports = []
    failures = []
    with tempfile.TemporaryDirectory(prefix="kgrep-parity-") as tmp:
        root = Path(tmp)
        linked = fixture(root)
        for entry in CASES:
            if entry["symlink"] and not linked:
                print("SKIP symlinks unavailable:", entry["name"])
                continue
            if entry["posix_only"] and os.name == "nt":
                continue
            name, flags = entry["name"], entry["args"]
            if args.record_goldens:
                if name in goldens: continue
                assert rg, "rg required to record independent expectations"
                code, output, _ = run(rg, flags, root, entry["stdin"], entry["pipes"])
                goldens[name] = dict(code=code, stdout=base64.b64encode(normalized(output, flags, root)).decode())
                continue
            started = time.monotonic()
            code, output, error = run(binary, flags, root, entry["stdin"], entry["pipes"])
            elapsed = time.monotonic() - started
            actual = normalized(output, flags, root)
            expected = platform_expected(base64.b64decode(goldens[name]["stdout"]), flags, root)
            ok = code == goldens[name]["code"] and actual == expected
            if entry["budget"] is not None and elapsed > entry["budget"]:
                ok = False
                print("SLOW", name, f"{elapsed:.2f}s", "budget", entry["budget"])
            for _ in range(entry["repeat"] - 1):
                again, again_output, again_error = run(binary, flags, root, entry["stdin"], entry["pipes"])
                if again != code or again_output != output:
                    ok = False
                    print("UNSTABLE", name, "exit", again, again_error[:200])
                    break
            if rg and (entry["native_rg"] or os.name != "nt"):
                refcode, reference, _ = run(rg, flags, root, entry["stdin"], entry["pipes"])
                ok = ok and code == refcode and actual == normalized(reference, flags, root)
            if not ok:
                failures.append(name)
                print("FAIL", name, "exit", code, "expected", goldens[name]["code"])
                print("actual  ", repr(actual[:800]))
                print("expected", repr(expected[:800]))
                if rg and (entry["native_rg"] or os.name != "nt"): print("rg      ", repr(normalized(reference, flags, root)[:800]))
                if error: print("stderr  ", error[:500].decode(errors="replace"))
            reports.append(dict(name=name, passed=ok, bytes=len(output), sha256=hashlib.sha256(output).hexdigest()))
        if not args.record_goldens:
            for jobs in (1, 2, 4):
                for name, flags in [("files", ["--files", "tree"]), ("literal", ["-n", "foo", "tree"]), ("regex", ["-n", r"fn [a-z_]+\(", "tree"])]:
                    code, output, error = run(binary, ["--sort", "none", "-j", str(jobs), *flags], root)
                    reference = base64.b64decode(goldens[name]["stdout"])
                    if name == "literal": reference = base64.b64decode(goldens["numbers"]["stdout"])
                    reference = platform_expected(reference, flags, root)
                    ok = code == goldens[name]["code"] and sorted(output.splitlines()) == sorted(reference.splitlines())
                    if not ok: failures.append(f"parallel-{name}-{jobs}"); print("FAIL parallel", name, jobs, error[:300])
                    reports.append(dict(name=f"parallel-{name}-{jobs}", passed=ok))
        if not args.record_goldens:
            expected_paths = []
            for i in range(512):
                name = f"stress/d{i % 32:02}/f{i:04}.txt"
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"needle\n")
                expected_paths.append(name.replace("/", os.sep).encode())
            for i in range(8):
                path = root / f"blocks/f{i}.txt"
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(b"needle payload\n" * 4096)
            for jobs in (1, 4, 8, 16):
                for mode, flags in [("files", ["--files"]), ("search", ["-l", "needle"])]:
                    code, output, error = run(binary, ["--sort", "none", "-j", str(jobs), *flags, "stress"], root)
                    ok = code == 0 and sorted(output.splitlines()) == sorted(expected_paths)
                    reports.append(dict(name=f"stealing-{mode}-{jobs}", passed=ok))
                    if not ok: failures.append(f"stealing-{mode}-{jobs}"); print("FAIL stealing", mode, jobs, error[:300])
                code, output, error = run(binary, ["--sort", "none", "-j", str(jobs), "-q", "needle", "stress"], root)
                ok = code == 0 and output == b""
                reports.append(dict(name=f"quiet-cancellation-{jobs}", passed=ok))
                if not ok: failures.append(f"quiet-cancellation-{jobs}"); print("FAIL quiet", jobs, error[:300])
                code, output, error = run(binary, ["--sort", "none", "-j", str(jobs), "needle", "blocks"], root)
                lines = output.splitlines()
                counts = {}
                groups = []
                for line in lines:
                    name, text = line.split(b":", 1)
                    counts[name] = counts.get(name, 0) + 1
                    if not groups or groups[-1] != name: groups.append(name)
                ok = code == 0 and len(groups) == 8 and len(set(groups)) == 8 and len(lines) == 32768 and set(counts.values()) == {4096}
                reports.append(dict(name=f"file-atomic-output-{jobs}", passed=ok))
                if not ok: failures.append(f"file-atomic-output-{jobs}"); print("FAIL output blocks", jobs, error[:300])
            for name, flags, size, digest in [
                ("ml-stream-only-replace", ["-U", "-o", "-r", "longer replacement", r"hit|\n", "qa2/hits"], 6080000, "83db7ffeee9ef06fb47955fc325fd4b63e058614267ee5b411a5610b13bd8412"),
                ("ml-stream-lines", ["-U", "-n", r"hit|\n", "qa2/hits"], 1648895, "906e086afd828f1377c0a6c25e024b8256c27d96ef497c93e125897ff8800a89"),
                ("ml-stream-replace", ["-U", "-r", "longer replacement", r"hit|\n", "qa2/hits"], 5760001, "1f21d63a2d7a941eb57c3a07ec6d07d485743c16859658013db3d3a01693a67d"),
            ]:
                code, output, error = run(binary, flags, root)
                ok = code == 0 and len(output) == size and hashlib.sha256(output).hexdigest() == digest
                if rg:
                    refcode, reference, _ = run(rg, flags, root)
                    ok = ok and refcode == code and reference == output
                reports.append(dict(name=name, passed=ok))
                if not ok: failures.append(name); print("FAIL", name, len(output), error[:300])
            for name, flags, size, digest in [
                ("zip-bz2-blocks-damaged", ["-zHn", "hit", "qa3/blocks.bz2"], 536443, "57f1f4422a4622bdc99fdbb4f175dcf95ee1f0b00bf84bebe87878290f44efe2"),
                ("zip-zst-blocks-damaged", ["-zHn", "hit", "qa3/blocks.zst"], 518729, "6ee6b87b62bba0672b32afb61bdc0c801bb5dde9174e395af006ec27ed1e2d84"),
            ]:
                code, output, error = run(binary, flags, root)
                ok = code == 2 and len(output) == size and hashlib.sha256(output).hexdigest() == digest
                if rg and os.name != "nt":
                    refcode, reference, _ = run(rg, flags, root)
                    ok = ok and refcode == code and reference == output
                reports.append(dict(name=name, passed=ok))
                if not ok: failures.append(name); print("FAIL", name, len(output), error[:300])
            big_expected = []
            for i in range(200):
                name = f"bigdir/f{i:03}.txt"
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"line1\nPyTuple item\nline3\n")
                big_expected.append(f"{name.replace('/', os.sep)}:2:PyTuple item".encode())
            for jobs in (1, 4, 8):
                code, output, error = run(binary, ["--sort", "none", "-j", str(jobs), "-n", "PyObject|PyDict|PyList|PyTuple|PyLong", "bigdir"], root)
                ok = code == 0 and sorted(output.splitlines()) == sorted(big_expected)
                reports.append(dict(name=f"bigdir-steal-multi5-{jobs}", passed=ok))
                if not ok: failures.append(f"bigdir-steal-multi5-{jobs}"); print("FAIL bigdir", jobs, error[:300])
            for jobs in (1, 4):
                code, output, error = run(binary, ["--sort", "none", "-j", str(jobs), "--files", "hidden-neg"], root)
                ref = platform_expected(base64.b64decode(goldens["ignore-hidden-negation"]["stdout"]), ["--files", "hidden-neg"], root)
                ok = code == 0 and sorted(output.splitlines()) == sorted(ref.splitlines())
                reports.append(dict(name=f"parallel-hidden-neg-{jobs}", passed=ok))
                if not ok: failures.append(f"parallel-hidden-neg-{jobs}"); print("FAIL hidden-neg", jobs, error[:300])
            for suite_name, golden_key, suite_dir in [
                ("nested", "nested-repo", "nested"),
                ("many-rules", "ignore-225-rules", "many-rules"),
                ("ignored", "ignore-default", "ignored"),
                ("complex-ignore", "ignore-indexed-complex", "complex-ignore"),
            ]:
                ref = platform_expected(base64.b64decode(goldens[golden_key]["stdout"]), ["--files", suite_dir], root)
                for jobs in (1, 4, 8):
                    code, output, error = run(binary, ["--sort", "none", "-j", str(jobs), "--files", suite_dir], root)
                    ok = code == 0 and sorted(output.splitlines()) == sorted(ref.splitlines())
                    reports.append(dict(name=f"parallel-{suite_name}-{jobs}", passed=ok))
                    if not ok: failures.append(f"parallel-{suite_name}-{jobs}"); print("FAIL parallel", suite_name, jobs, error[:300])
            by_name = {entry["name"]: entry for entry in CASES}
            for golden_key in ("stats", "stats-count", "stats-list", "include-zero", "passthru-dir", "w2-ignore-file", "w2-ignore-file-search",
                               "w2-no-require-git-search", "w2-type-add-include", "w2-maxfs-search", "max-columns-preview", "w2-no-exclude", "w2-ignore-ci"):
                flags = by_name[golden_key]["args"]
                ref = normalized(platform_expected(base64.b64decode(goldens[golden_key]["stdout"]), flags, root), flags, root)
                for jobs in (1, 4, 8):
                    code, output, error = run(binary, ["--sort", "none", "-j", str(jobs), *flags], root)
                    ok = code == goldens[golden_key]["code"] and sorted(normalized(output, flags, root).splitlines()) == sorted(ref.splitlines())
                    reports.append(dict(name=f"parallel-{golden_key}-{jobs}", passed=ok))
                    if not ok: failures.append(f"parallel-{golden_key}-{jobs}"); print("FAIL parallel", golden_key, jobs, output[:300], error[:300])
            for name, ok, details in broken_pipe_cases(binary, rg, root):
                reports.append(dict(name=name, passed=ok))
                if not ok:
                    failures.append(name)
                    print("FAIL", name, details)
            for name, ok, details in check_sort_and_host(binary, rg, root, linked):
                reports.append(dict(name=name, passed=ok))
                if not ok:
                    failures.append(name)
                    print("FAIL", name, details)
            ref_edges = platform_expected(base64.b64decode(goldens["edge-sizes-search"]["stdout"]), ["-n", "-b", "EDGE_MARKER", "size-edges"], root)
            for jobs in (1, 4, 8):
                code, output, error = run(binary, ["--sort", "none", "-j", str(jobs), "-n", "-b", "EDGE_MARKER", "size-edges"], root)
                ok = code == 0 and sorted(output.splitlines()) == sorted(ref_edges.splitlines())
                reports.append(dict(name=f"parallel-size-edges-{jobs}", passed=ok))
                if not ok: failures.append(f"parallel-size-edges-{jobs}"); print("FAIL parallel size-edges", jobs, error[:300])
            bigfile = root / "parallel_readat.txt"
            unit = (
                "filler line 0123456789 abcdefghijklmnopqrstuvwxyz\n"
                "fn alpha_beta(x: i64) -> i64 { return x; }\n"
                "PyObject *o = PyDict_New(); PyList_New(0); PyTuple_Pack(1, o); PyLong_FromLong(1);\n"
                "struct Node { next: i64 } enum Kind { A, B } foo foobar oo\n"
                "k00 k07 k08 k15 OmIcRoN pyobject\n"
            )
            bigfile.write_bytes((unit * 10500 + "final line without newline fn tail_edge(z)").encode())
            assert bigfile.stat().st_size >= 2 * 1024 * 1024
            pf_cases = [
                ("normal", ["fn "]),
                ("line-num", ["-n", "fn "]),
                ("offset-col", ["-n", "-b", "--column", "fn "]),
                ("col-no-linenum", ["--column", "-N", "fn "]),
                ("count", ["-c", "fn "]),
                ("count-matches", ["--count-matches", "PyObject|PyDict|PyList|PyTuple|PyLong"]),
                ("list-hit", ["-l", "PyTuple"]),
                ("list-miss", ["-l", "ABSENT_NEEDLE_999"]),
                ("without-hit", ["--files-without-match", "PyTuple"]),
                ("without-miss", ["--files-without-match", "ABSENT_NEEDLE_999"]),
                ("quiet-hit", ["-q", "PyTuple"]),
                ("quiet-miss", ["-q", "ABSENT_NEEDLE_999"]),
                ("multi3", ["-n", "fn |struct |enum "]),
                ("multi5", ["-n", "PyObject|PyDict|PyList|PyTuple|PyLong"]),
                ("multi5-fold", ["-in", "pyobject|pydict|pylist|pytuple|pylong"]),
                ("multi16", ["-n", "k00|k01|k02|k03|k04|k05|k06|k07|k08|k09|k10|k11|k12|k13|k14|k15"]),
                ("overlap-only", ["-o", "foo|foobar|oo"]),
                ("regex", ["-n", r"fn [a-z_]+\("]),
                ("invert-count", ["-v", "-c", "filler"]),
            ]
            for pf_name, pf_flags in pf_cases:
                c1, o1, e1 = run(binary, ["--sort", "none", "-j", "1", *pf_flags, "parallel_readat.txt"], root)
                for jobs in (4, 8):
                    cj, oj, ej = run(binary, ["--sort", "none", "-j", str(jobs), *pf_flags, "parallel_readat.txt"], root)
                    ok = cj == c1 and oj == o1
                    if rg and jobs == 8:
                        cr, or_, _ = run(rg, [*pf_flags, "parallel_readat.txt"], root)
                        ok = ok and cj == cr and oj == or_
                    reports.append(dict(name=f"readat-{pf_name}-j{jobs}", passed=ok))
                    if not ok:
                        failures.append(f"readat-{pf_name}-j{jobs}")
                        print("FAIL readat", pf_name, jobs, "rc:", c1, cj, "lens:", len(o1), len(oj), ej[:300])
            opt4_uni = root / "opt4_uni"
            opt4_uni.mkdir(parents=True, exist_ok=True)
            ascii_filler = ("short_id = alpha + beta + 12345;\n" * 1200)
            ascii_match = "very_long_ascii_identifier_name = 9876543210;\nfoo bar baz\n"
            (opt4_uni / "pure_ascii.txt").write_bytes((ascii_filler + ascii_match + ascii_filler).encode())
            late_utf8 = (
                ("short_id = x + y;\n" * 4200)
                + "日本語識別子テスト文字列長い名前です十八文字以上\n"
                + "Ελληνικά_αναγνωριστικό_12345 = 1\n"
                + "Кириллица_идентификатор_99 = 2\n"
                + "Ελληνικά word\n"
                + "arabic_digits ١٢٣٤٥\n"
                + "nbsp\u00a0here\n"
                + "\u212aelvin_temp \u017fhort_word\n"
                + ("short_id = z + w;\n" * 12000)
                + "another_very_long_ascii_word_after_256k = 42;\n"
                + "foo\n"
            )
            (opt4_uni / "mixed_late_utf8.txt").write_bytes(late_utf8.encode("utf-8"))
            uni_cases = [
                ("uni-w18-count", ["-c", r"\w{18,}"]),
                ("uni-w18-lines", ["-n", r"\w{18,}"]),
                ("uni-w18-only", ["-o", r"\w{18,}"]),
                ("uni-wplus-count", ["-c", r"\w+"]),
                ("uni-dplus-count", ["-c", r"\d+"]),
                ("uni-splus-count", ["-c", r"\s+"]),
                ("uni-boundary-ascii", ["-n", r"\bfoo\b"]),
                ("uni-boundary-greek", ["-n", r"\bΕλληνικά\b"]),
                ("uni-fold-kelvin", ["-i", "-c", "kelvin"]),
                ("uni-fold-longs", ["-i", "-c", "short_word"]),
                ("nouni-bigW5", ["--no-unicode", "-c", r"\W{5,}"]),
            ]
            for uname, uflags in uni_cases:
                for target in ("opt4_uni/pure_ascii.txt", "opt4_uni/mixed_late_utf8.txt", "opt4_uni"):
                    c1, o1, e1 = run(binary, ["--sort", "none", "-j", "1", *uflags, target], root)
                    c8, o8, e8 = run(binary, ["--sort", "none", "-j", "8", *uflags, target], root)
                    ok = c1 == c8 and sorted(o1.splitlines()) == sorted(o8.splitlines())
                    if rg:
                        cr, or_, _ = run(rg, [*uflags, target], root)
                        ok = ok and c1 == cr and sorted(o1.splitlines()) == sorted(or_.splitlines())
                    tlabel = target.replace("/", "-")
                    reports.append(dict(name=f"opt4-{uname}-{tlabel}", passed=ok))
                    if not ok:
                        failures.append(f"opt4-{uname}-{tlabel}")
                        print("FAIL opt4-uni", uname, target, c1, c8, e1[:200], e8[:200])
            opt4_pcre = root / "opt4_pcre"
            opt4_pcre.mkdir(parents=True, exist_ok=True)
            pcre_text = (
                "filler line without hits\n" * 400
                + "PyObject_New(x)\n"
                + "PyObject *ptr = NULL;\n"
                + "PyDict_New()\n"
                + "foobar and bazbar and foobar\n"
                + "alpha_y alpha_x beta_z beta_x\n"
                + "PYOBJECT_UPPER\n"
                + "kelvin_1 and \u212aelvin_2\n"
                + "dup_word dup_word\n"
                + "dup_abc dup_abc\n"
                + "PyObject\n_next\n"
            )
            (opt4_pcre / "sample.txt").write_bytes(pcre_text.encode("utf-8"))
            rg_has_pcre2 = False
            if rg:
                rc_probe, _, _ = run(rg, ["-P", "a(?=b)", "opt4_pcre/sample.txt"], root)
                rg_has_pcre2 = rc_probe in (0, 1)
            pcre_cases = [
                ("la-count", ["-P", "-c", r"PyObject(?=_)"], 0, [b"1"]),
                ("la-lines", ["-P", "-n", r"PyObject(?=_)"], 0, [b"401:PyObject_New(x)"]),
                ("la-only", ["-P", "-o", r"PyObject(?=_)"], 0, [b"PyObject"]),
                ("lb-lines", ["-P", "-n", r"(?<=foo)bar"], 0, [b"404:foobar and bazbar and foobar"]),
                ("lb-only", ["-P", "-o", r"(?<=foo)bar"], 0, [b"bar", b"bar"]),
                ("alt-nla", ["-P", "-n", r"(?:alpha|beta)(?!_x)"], 0, [b"405:alpha_y alpha_x beta_z beta_x"]),
                ("fold-la", ["-P", "-i", "-n", r"pyobject(?=_)"], 0, [b"401:PyObject_New(x)", b"406:PYOBJECT_UPPER"]),
                ("fold-kelvin-la", ["-P", "-i", "-n", r"kelvin(?=_)"], 0, ["407:kelvin_1 and \u212aelvin_2".encode("utf-8")]),
                ("backref-plain", ["-P", "-n", r"(\w+) \1"], 0, [b"408:dup_word dup_word", b"409:dup_abc dup_abc"]),
                ("backref-pref", ["-P", "-n", r"dup_(\w+) dup_\1"], 0, [b"408:dup_word dup_word", b"409:dup_abc dup_abc"]),
                ("ml-la", ["-P", "-U", "-n", r"PyObject(?=\n_next)"], 0, [b"410:PyObject"]),
            ]
            for pname, pflags, exp_rc, exp_lines in pcre_cases:
                c1, o1, e1 = run(binary, ["-j", "1", *pflags, "opt4_pcre/sample.txt"], root)
                c8, o8, e8 = run(binary, ["-j", "8", *pflags, "opt4_pcre/sample.txt"], root)
                ok = c1 == exp_rc and c8 == exp_rc and o1.splitlines() == exp_lines and o8 == o1
                if rg_has_pcre2:
                    cr, or_, _ = run(rg, [*pflags, "opt4_pcre/sample.txt"], root)
                    ok = ok and c1 == cr and o1 == or_
                reports.append(dict(name=f"opt4-pcre-{pname}", passed=ok))
                if not ok:
                    failures.append(f"opt4-pcre-{pname}")
                    print("FAIL opt4-pcre", pname, c1, c8, o1[:200], e1[:200])
            opt4_nul = root / "opt4_nul"
            opt4_nul.mkdir(parents=True, exist_ok=True)
            (opt4_nul / "nul_16k.bin").write_bytes(b"hit_early\n" + b"a\n" * 8192 + b"\x00" + b"hit_after16k\n")
            (opt4_nul / "nul_300k.bin").write_bytes(b"hit_early\n" + b"a\n" * 150000 + b"\x00" + b"hit_after300k\n")
            (opt4_nul / "big_2m_clean.txt").write_bytes(b"a\n" * 1100000 + b"hit_tail\n")
            (opt4_nul / "big_2m_nul300k.bin").write_bytes(b"a\n" * 150000 + b"\x00" + b"a\n" * 950000 + b"hit_tail\n")
            nul_walk_cases = [
                ("walk-l-early", ["-l", "hit_early", "opt4_nul"]),
                ("walk-q-early", ["-q", "hit_early", "opt4_nul"]),
                ("walk-l-after16k", ["-l", "hit_after16k", "opt4_nul"]),
                ("walk-q-after16k", ["-q", "hit_after16k", "opt4_nul"]),
                ("walk-l-after300k", ["-l", "hit_after300k", "opt4_nul"]),
                ("walk-q-after300k", ["-q", "hit_after300k", "opt4_nul"]),
                ("walk-l-tail", ["-l", "hit_tail", "opt4_nul"]),
                ("walk-q-tail", ["-q", "hit_tail", "opt4_nul"]),
                ("walk-without-early", ["--files-without-match", "hit_early", "opt4_nul"]),
            ]
            if os.name != "nt":
                nul_walk_cases.extend([
                    ("explicit-l-nul16k", ["-l", "hit_early", "opt4_nul/nul_16k.bin"]),
                    ("explicit-q-nul16k", ["-q", "hit_early", "opt4_nul/nul_16k.bin"]),
                    ("explicit-l-nul300k", ["-l", "hit_after300k", "opt4_nul/nul_300k.bin"]),
                    ("explicit-l-2m-clean", ["-l", "hit_tail", "opt4_nul/big_2m_clean.txt"]),
                    ("explicit-l-2m-nul300k", ["-l", "hit_tail", "opt4_nul/big_2m_nul300k.bin"]),
                ])
            for nname, nflags in nul_walk_cases:
                c1, o1, e1 = run(binary, ["--sort", "none", "-j", "1", *nflags], root)
                c8, o8, e8 = run(binary, ["--sort", "none", "-j", "8", *nflags], root)
                ok = c1 == c8 and sorted(o1.splitlines()) == sorted(o8.splitlines())
                if rg:
                    cr, or_, _ = run(rg, [*nflags], root)
                    ok = ok and c1 == cr and sorted(o1.splitlines()) == sorted(or_.splitlines())
                reports.append(dict(name=f"opt4-nul-{nname}", passed=ok))
                if not ok:
                    failures.append(f"opt4-nul-{nname}")
                    print("FAIL opt4-nul", nname, c1, c8, o1[:200], e1[:200])
    if args.record_goldens:
        golden_path.write_text(json.dumps(goldens, indent=2) + "\n")
        print(f"Recorded {len(goldens)} independent goldens from {subprocess.check_output([rg, '--version']).decode().splitlines()[0]}")
        return
    if args.real:
        assert rg, "real differential checks require rg"
        for corpus in args.real:
            root = Path(corpus).resolve()
            for flags in (["--files", "."], ["-n", "-F", "fn ", "."], ["-l", r"fn [a-z_]+\(", "."], ["-c", "struct |enum |fn ", "."]):
                code, output, error = run(binary, flags, root)
                refcode, reference, _ = run(rg, flags, root)
                ok = code == refcode and output == reference
                if not ok: failures.append(f"real {root.name} {flags}"); print("FAIL real", root.name, flags, len(output), len(reference), error[:300])
                reports.append(dict(name=f"real {root.name} {flags}", passed=ok, bytes=len(output), sha256=hashlib.sha256(output).hexdigest(), reference_sha256=hashlib.sha256(reference).hexdigest()))
    (ROOT / ".artifacts").mkdir(exist_ok=True)
    (ROOT / ".artifacts/parity.json").write_text(json.dumps(reports, indent=2) + "\n")
    print(f"{len(reports) - len(failures)}/{len(reports)} parity cases passed; {len(failures)} failures; rg differential {'enabled' if rg else 'unavailable, golden verification only'}")
    if failures: raise SystemExit(1)

if __name__ == "__main__": main()
