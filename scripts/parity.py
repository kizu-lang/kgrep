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
case("json-no-final", "--json", "foo", "no-final")
case("word-alternatives", "-wo", "foo|foobar", "tree")
case("word-fold-alternatives", "-iwo", "foo|foobar", "tree")
case("regex-count", "-c", "(?:foo|bar)+", "tree")
case("regex-quiet", "-q", "(?:foo|bar)+", "tree")
case("unknown-type", "-t", "unknown-type-name", "foo", "tree")
case("pattern-stdin", "-f", "-", "tree", stdin="foo\nstruct\n")
case("empty-pattern-file", "-f", "empty", "tree")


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
    write("links/plain", "foo\n")
    linked = True
    try:
        (root / "links/alias").symlink_to("plain")
        (root / "links/cycle").symlink_to(".", target_is_directory=True)
    except OSError:
        linked = False
    return linked


def normalized(data, args):
    if "--json" not in args:
        return data
    def clean(value):
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items() if k not in {"elapsed", "elapsed_total"}}
        if isinstance(value, list):
            return [clean(v) for v in value]
        return value
    return json.dumps([clean(json.loads(line)) for line in data.splitlines()], sort_keys=True, separators=(",", ":")).encode()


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
            expected = base64.b64decode(goldens[name]["stdout"])
            ok = code == goldens[name]["code"] and actual == expected
            if rg:
                refcode, reference, _ = run(rg, flags, root, entry["stdin"])
                ok = ok and code == refcode and actual == normalized(reference, flags)
            if not ok:
                failures.append(name)
                print("FAIL", name, "exit", code, "expected", goldens[name]["code"])
                print("actual  ", repr(actual[:800]))
                print("expected", repr(expected[:800]))
                if error: print("stderr  ", error[:500].decode(errors="replace"))
            reports.append(dict(name=name, passed=ok, bytes=len(output), sha256=hashlib.sha256(output).hexdigest()))
        if not args.record_goldens:
            for jobs in (1, 2, 4):
                for name, flags in [("files", ["--files", "tree"]), ("literal", ["-n", "foo", "tree"]), ("regex", ["-n", r"fn [a-z_]+\(", "tree"])]:
                    code, output, error = run(binary, ["--sort", "none", "-j", str(jobs), *flags], root)
                    reference = base64.b64decode(goldens[name]["stdout"])
                    if name == "literal": reference = base64.b64decode(goldens["numbers"]["stdout"])
                    ok = code == goldens[name]["code"] and sorted(output.splitlines()) == sorted(reference.splitlines())
                    if not ok: failures.append(f"parallel-{name}-{jobs}"); print("FAIL parallel", name, jobs, error[:300])
                    reports.append(dict(name=f"parallel-{name}-{jobs}", passed=ok))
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
