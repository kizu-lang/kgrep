# kgrep

A searcher written in safe Kizu, with ripgrep-compatible command-line options.
Built with the **official Kizu v0.34.0** release. No application `unsafe`, no
source comments, no C source, and no PCRE2. OS libraries supply filesystem,
thread, and standard I/O services.

```sh
kgrep 'fn [a-z_]+\(' src
kgrep -n -i -w error .
kgrep -F -f patterns.txt -l .
kgrep --files -g '*.kizu' .
kgrep --sort path -C2 'TODO|FIXME' .
printf 'one\ntwo\n' | kgrep two -
```

This is a v0.1.0 implementation under review. It has not been tagged or
released. The compatibility limits below are part of its contract; this is
not a claim of complete ripgrep feature or Unicode compatibility.

## Install

After the first release and tap formula are published:

```sh
brew install kizu-lang/tap/kgrep
curl -fsSL https://raw.githubusercontent.com/kizu-lang/kgrep/main/install.sh | sh
```

The shell installer verifies the release archive against `SHA256SUMS.txt`
and installs to `~/.local/bin`. Set `KGREP_VERSION=v0.1.0` to pin a version or
`KGREP_INSTALL_DIR` to change the destination. Linux x86-64 selects the v3
build only when the required CPU flags are present; `KGREP_CPU=baseline`
forces the baseline build. macOS arm64 and Linux arm64 are also supported.

Windows x64, in PowerShell:

```powershell
irm https://raw.githubusercontent.com/kizu-lang/kgrep/main/install.ps1 | iex
```

The PowerShell installer verifies SHA-256 and installs to
`%LOCALAPPDATA%\Programs\kgrep\bin`. Both installers can be downloaded and
inspected first. Checksums share the release distribution channel.

## Options

| Purpose | Options |
| --- | --- |
| Patterns | positional pattern, repeated `-e/--regexp`, repeated `-f/--file`, `-F` |
| Matching | `-i`, `-s`, `-S`, `-w`, `-x`, `-v` |
| Prefixes | `-n`, `-N`, `--column`, `-b`, `-H`, `-I/--no-filename` |
| Output | `-l`, `--files-without-match`, `-c`, `--count-matches`, `--files`, `-q`, `-o` |
| Context | `-A`, `-B`, `-C`, `-m/--max-count` |
| Format | `--heading`, `--no-heading`, `--color`, `--vimgrep`, `--json`, `-0/--null` |
| Filtering | repeated `-g`, `--iglob`, `-t`, `-T`, `--hidden/-.`, `-u/-uu/-uuu` |
| Ignore policy | `--no-ignore`, `--no-ignore-vcs`, `--no-ignore-dot`, `--no-ignore-global`, `--no-ignore-parent` |
| Traversal | `-L`, `--max-depth`, `--one-file-system`, `-a`, `-z` for gzip |
| Execution | `-j`, `--sort path\|none`, `--sortr path`, `--no-config`, `--line-buffered` |
| Help | `-h/--help`, `-V/--version` |

Short options can be bundled, values can be attached, long options accept
`=value`, and `--` ends option parsing. Exit codes are **0** for a match,
**1** for no match, and **2** for an argument or I/O error. `--files` succeeds
when it prints a file. Explicit paths bypass traversal filters.

Regex supports byte literals, `.`, classes and negated classes, ranges,
`\d/\D/\w/\W/\s/\S`, `^/$/\b/\B`, groups, `(?:...)`, alternation,
`*`, `+`, `?`, `{n}`, `{n,}`, `{n,m}`, lazy repeats, `(?i)`, and
`\n/\r/\t/\xHH`. Built-in file types include Kizu, Rust, C/C++, Go, Zig,
Python, JavaScript, TypeScript, JSON, TOML, YAML, Markdown, shell, HTML, CSS,
SQL, Java, Ruby, Nix, and Blood.

## Architecture

- Register-resident 128-bit SIMD, unrolled to 64 bytes: one/two/three-byte
  search, NUL detection, newline popcount, and a rare-byte packed-pair
  literal filter. Two/three literals share a first-byte prefilter; larger
  sets use a compact edge-list Aho–Corasick automaton.
- Regex compiles to a bounded Thompson program. Ordered PikeVM execution
  preserves greedy/lazy and alternation priority without exponential
  backtracking. Eligible boolean searches use a bounded lazy DFA; assertions
  and cache saturation fall back to the VM. Literal-prefix and required-inner-literal
  extraction use the packed-pair scanner; first-byte-set extraction handles
  remaining candidates. Optional and branching expressions are extracted
  conservatively to avoid skipping valid matches.
- Unsorted `ReadDir` preserves entry kinds. Ordinary discovered files and
  directories need no per-entry metadata query. Unknown kinds, symlinks,
  explicit roots, and filesystem boundaries are checked when required.
- Long-lived scoped workers use separate scratch Regions and reusable
  128 KiB read buffers. Scanning uses byte offsets; lines are not allocated
  as Strings. Oversized lines grow the buffer within an explicit bound.
- Per-worker deques share a short scheduler mutex. Idle workers steal up to
  32 tasks at a time with constant-time swap-and-pop removal. Directory traversal and file searching overlap;
  batches contain up to 64 basenames in one slab rather than allocating a
  full path for each file. An outstanding-task counter and condition
  variable cover both queued and running work.
- A 32 KiB output batch threshold and file ownership prevent output from
  different files interleaving. Quiet search publishes an atomic stop flag.
  `--files` never opens file contents. Sorted mode uses single-threaded,
  per-directory heapsort traversal, including names where flat path sorting
  would disagree with ripgrep.

## Verification

```sh
scripts/check.sh
KGREP_REAL_CORPUS=/path/to/a/repository scripts/check.sh --real
# With llvm-mingw on PATH:
scripts/check.sh --cross-windows
```

The script verifies a pinned official compiler archive, runs lint and the
source policy, unit tests, installer tests, optimized compilation, stripping,
linkage checks, and parity tests. The workflow builds macOS arm64, Linux
amd64 baseline, Linux amd64 v3, Linux arm64, and Windows amd64, then runs the
Windows executable, unit tests, parity suite, and PowerShell installer on a
native Windows runner. Release publishing is restricted to `v*` tags.

The differential suite compares stdout bytes and exit status against
ripgrep when installed. Independently recorded ripgrep 15.2.0 expectations
also run on every platform. JSON compares all event and statistics fields
except elapsed times; elapsed times cannot be byte-identical between two
executions. Text output is compared without sorting or normalization.
Unsorted worker tests separately compare line multisets and verify that
large output batches preserve contiguous file blocks. Windows expectations
account for native separators, filename color, and binary JSON behavior.

Current local verification: **13 unit test groups and 136 fixture/parallel
checks plus 8 real-repository checks passed**, against ripgrep 15.2.0. Tests cover ignore precedence,
negation, globstar, sorted directory order, symlink loops, binary detection,
CRLF, empty input, final newline absence, stdin, gzip, context, output modes,
multiple patterns, and reads spanning 128 KiB. Results and output SHA-256
hashes are written to `.artifacts/parity.json`.

Manual byte-identical comparison:

```sh
LC_ALL=C rg --no-config --color never --no-heading --sort path -n -H -F 'fn ' src > /tmp/rg.out
LC_ALL=C .artifacts/kgrep --no-config --color never --no-heading --sort path -n -H -F 'fn ' src > /tmp/kgrep.out
cmp /tmp/rg.out /tmp/kgrep.out
shasum -a 256 /tmp/rg.out /tmp/kgrep.out
```

### Footprint

Measured locally with the official v0.34.0 compiler and `--opt`, then stripped:

| Target | Bytes | Dynamic linkage |
| --- | ---: | --- |
| macOS arm64 | 339,688 | `/usr/lib/libSystem.B.dylib` only |
| Windows amd64 cross-build | 373,248 | allowlisted system DLLs only |

```sh
wc -c .artifacts/kgrep
otool -L .artifacts/kgrep
# Linux:
ldd .artifacts/kgrep
```

No throughput superiority claim is made. A controlled Ryzen comparison with
ripgrep and bgrep remains to be measured on identical corpora, flags, output,
and thread counts.

### Compatibility limits

- Case folding, regex classes, and word boundaries currently use ASCII
  semantics. Non-ASCII literals preserve their original UTF-8 bytes. Unicode
  properties, UTF-16 transcoding, lookaround, backreferences, captures, and
  replacement are outside this release.
- Windows requires an explicit `-` path for piped stdin. The official Kizu
  API does not expose standard-handle kind or terminal detection. POSIX
  detection uses metadata on an opened `/dev/stdin`; explicit `-` is portable.
  Automatic terminal color/heading selection is not implemented.
- Ignore files support inherited directory rules, VCS boundaries, global
  excludes, and the documented wildcard forms. Git configuration includes,
  conditional includes, and arbitrary gitconfig syntax are not implemented.
- Regex compilation is capped at 4,096 AST nodes, 8,192 instructions, 64
  nested groups, and repeat bounds of 1,000. Lazy DFA storage has explicit
  state/member caps below 2 MiB; saturation selects the VM.
- The official compiler retains some redundant SIMD load bounds checks,
  despite the nonnegative-offset and remaining-length loop guards. SIMD
  vectors stay in registers; bounds-check elimination is not claimed.
- Individual lines, gzip input, and decompressed gzip output are capped at
  256 MiB. Gzip uses the pure-Kizu whole-buffer decoder. Other compression
  formats are rejected under `-z` rather than invoking external programs.
- Filesystem races and output failures are reported. Stderr ordering in
  parallel traversal is nondeterministic. Blocking OS reads are checked for
  cancellation between operations, not interrupted in progress.

[MIT license](LICENSE).
