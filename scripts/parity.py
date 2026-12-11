#!/usr/bin/env python3
"""Byte/exit-status differential tests, with independently recorded rg goldens."""
import argparse
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
BASE = ["--no-config", "--color", "never", "--no-heading", "--sort", "path"]
CASES = []
def case(name, *args, stdin=None, symlink=False):
    CASES.append(dict(name=name, args=list(args), stdin=stdin, symlink=symlink))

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
    write("links/plain", "foo\n")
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
    linked = True
    try:
        (root / "links/alias").symlink_to("plain")
        (root / "links/cycle").symlink_to(".", target_is_directory=True)
    except OSError:
        linked = False
    return linked


def json_mode(args):
    selected = False
    for argument in args:
        if argument == "--json": selected = True
        if argument in {"-c", "--count", "--count-matches", "-l", "--files-with-matches", "--files-without-match", "--files"}: selected = False
    return selected


def normalized(data, args):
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


def run(binary, args, cwd, stdin=None):
    env = dict(os.environ, LC_ALL="C", RIPGREP_CONFIG_PATH="", NO_COLOR="1")
    result = subprocess.run([str(binary), *BASE, *args], cwd=cwd, input=(stdin or "").encode(), capture_output=True, env=env, timeout=90)
    return result.returncode, result.stdout, result.stderr


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, default=ROOT / ".artifacts/kgrep")
    parser.add_argument("--record-goldens", action="store_true")
    parser.add_argument("--real", action="append", default=[])
    args = parser.parse_args()
    binary = args.binary.resolve()
    rg = shutil.which("rg")
    golden_path = ROOT / "tests/golden.json"
    goldens = {} if args.record_goldens else json.loads(golden_path.read_text())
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
            name, flags = entry["name"], entry["args"]
            if args.record_goldens:
                assert rg, "rg required to record independent expectations"
                code, output, _ = run(rg, flags, root, entry["stdin"])
                goldens[name] = dict(code=code, stdout=base64.b64encode(normalized(output, flags)).decode())
                continue
            code, output, error = run(binary, flags, root, entry["stdin"])
            actual = normalized(output, flags)
            expected = platform_expected(base64.b64decode(goldens[name]["stdout"]), flags, root)
            ok = code == goldens[name]["code"] and actual == expected
            if rg:
                refcode, reference, _ = run(rg, flags, root, entry["stdin"])
                ok = ok and code == refcode and actual == normalized(reference, flags)
            if not ok:
                failures.append(name)
                print("FAIL", name, "exit", code, "expected", goldens[name]["code"])
                print("actual  ", repr(actual[:800]))
                print("expected", repr(expected[:800]))
                if rg: print("rg      ", repr(normalized(reference, flags)[:800]))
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
                c1, o1, e1 = run(binary, ["-j", "1", *pf_flags, "parallel_readat.txt"], root)
                for jobs in (4, 8):
                    cj, oj, ej = run(binary, ["-j", str(jobs), *pf_flags, "parallel_readat.txt"], root)
                    ok = cj == c1 and oj == o1
                    if rg and jobs == 8:
                        cr, or_, _ = run(rg, [*pf_flags, "parallel_readat.txt"], root)
                        ok = ok and cj == cr and oj == or_
                    reports.append(dict(name=f"readat-{pf_name}-j{jobs}", passed=ok))
                    if not ok:
                        failures.append(f"readat-{pf_name}-j{jobs}")
                        print("FAIL readat", pf_name, jobs, "rc:", c1, cj, "lens:", len(o1), len(oj), ej[:300])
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
