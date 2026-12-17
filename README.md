# kgrep

A searcher written in safe Kizu, with ripgrep-compatible command-line options.
Built with the **official Kizu v0.36.1** release. No application `unsafe`, no
source comments, no C source, no external package dependencies, and no
`libpcre2`. OS libraries supply filesystem, thread, and standard I/O services.

```sh
kgrep 'fn [a-z_]+\(' src
kgrep -n -i -w error .
kgrep -F -f patterns.txt -l .
kgrep --files -g '*.kizu' .
kgrep --sort path -C2 'TODO|FIXME' .
printf 'one\ntwo\n' | kgrep two -
```

Release `v0.2.5` builds cleanly with official Kizu `v0.36.1` and passes
**1062/1062 ripgrep differential parity tests** plus **1,982,657 Wave-1
Unicode 16.0 / text-encoding / 5-format decompression checks**. The
[compatibility limits](#compatibility-limits) below are part of its contract;
kgrep is **not** a 100% drop-in replacement for ripgrep, PCRE2, or
`encoding_rs`.

## Install

```sh
brew install kizu-lang/tap/kgrep
curl -fsSL https://raw.githubusercontent.com/kizu-lang/kgrep/main/install.sh | sh
```

The shell installer verifies the release archive against `SHA256SUMS.txt`
and installs to `~/.local/bin`. Set `KGREP_VERSION=v0.2.5` to pin a version or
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

## Benchmarks

Measured on **AMD Ryzen 7 9700X (8 cores / 16 threads), Linux 6.6.87 (NixOS
WSL2), warm page cache, `hyperfine` medians (25 runs, 5 warmups)**.
These measurements are the `v0.2.0` baseline. Release `v0.2.5` was
verified for output parity against ripgrep 15.2.0.

Binaries compared:
- `kgrep 0.2.0` (`linux-amd64-v3` release, built with official Kizu `v0.35.0`
  `--target native --opt --cpu x86-64-v3`, dynamically linked glibc,
  stripped): **`1.07 MiB`** (`1,117,264 B`)
- `bgrep 0.1.7` (`linux-x86_64`, official non-baseline release, dynamically
  linked glibc, stripped): `2.97 MiB` (`3,116,040 B`, `2.79×` kgrep)
- `ripgrep 16.0.0` (official upstream releases, stripped): `4.98 MiB`
  `linux-musl` static-pie (`5,220,648 B`, `4.67×`; runtime AVX2 dispatch;
  **the binary used for all timings**) / `4.43 MiB` `linux-gnu` dynamic
  (`4,646,440 B`, `4.16×`; size reference only)

**Summary:** kgrep is faster than ripgrep 16.0.0 on **15/17** workloads
(`1.09×`–`3.37×`) and slower on 2 (`\w{18,}` at `0.56×`, single-core
`54.0 MiB -j1 rare` at `0.95×`). Against bgrep 0.1.7 it wins **10/17**
(`1.04×`–`4.05×`), is tied within 1% on **2/17** (`0.99×`–`1.00×`), and is
slower on **5/17** (`0.59×`–`0.95×`: `\w{18,}`, both `--files` walks, `-l`,
and `54.0 MiB -j1 rare`). kgrep has the lowest Peak RSS on **16/17**
workloads, not all of them (bgrep uses less on `54.0 MiB -j8 'fn '`).

### 1. Search Speed & Peak RSS (`hyperfine` median, ms)

| Workload | `kgrep 0.2.0` | `bgrep 0.1.7` | `ripgrep 16.0.0` | kgrep vs `bgrep` | kgrep vs `rg` | Peak RSS (`kgrep / bgrep / rg`) |
|---|---:|---:|---:|---:|---:|---|
| `cpython -j8 --files` | `2.90` | `2.37` | `8.06` | `0.82×` | `2.78×` | `3.9 / 5.5 / 8.4 MiB` |
| `cpython -j8 -l PyObject` | `6.83` | `5.97` | `12.45` | `0.87×` | `1.82×` | `7.1 / 7.2 / 10.9 MiB` |
| `cpython -j8 -c PyObject` | `7.10` | `8.28` | `13.11` | `1.17×` | `1.85×` | `7.1 / 8.5 / 10.8 MiB` |
| `cpython -j8 -n PyObject` | `7.58` | `7.89` | `12.75` | `1.04×` | `1.68×` | `8.6 / 9.1 / 12.0 MiB` |
| `cpython -j8 5-way` | `8.20` | `8.83` | `14.64` | `1.08×` | `1.79×` | `8.7 / 9.5 / 12.4 MiB` |
| `cpython -j8 regex 'def [a-z_]+\('` | `9.27` | `9.23` | `13.30` | `1.00×` | `1.43×` | `8.8 / 9.1 / 11.5 MiB` |
| `cpython -j8 -n PyObject > /tmp/out` | `9.70` | `10.85` | `21.66` | `1.12×` | `2.23×` | `8.6 / 9.1 / 12.2 MiB` |
| `cpython [default] -n PyObject`§ | `7.78` | `9.45` | `12.45` | `1.21×` | `1.60×` | `8.7 / 10.8 / 14.2 MiB` |
| `kizu -j8 --files` | `2.30` | `2.18` | `6.40` | `0.95×` | `2.79×` | `3.9 / 5.5 / 7.0 MiB` |
| `kizu -j8 -n 'fn '` | `4.56` | `5.39` | `8.49` | `1.18×` | `1.86×` | `6.4 / 7.5 / 8.0 MiB` |
| `54.0 MiB -j1 rare 'X25519MLKEM'` | `4.51` | `3.91` | `4.26` | `0.87×` | `0.95×` | `3.2 / 5.0 / 57.9 MiB†` |
| `54.0 MiB -j8 rare 'X25519MLKEM'`* | `2.34` | `4.04` | `4.20` | `1.73×` | `1.80×`* | `4.8 / 6.5 / 57.9 MiB†` |
| `54.0 MiB -j8 'fn '`* | `4.88` | `19.75` | `15.09` | `4.05×` | `3.09×`* | `10.7 / 7.6 / 57.9 MiB†` |
| `54.0 MiB -j1 5-way` | `19.14` | `18.96` | `32.52` | `0.99×` | `1.70×` | `4.2 / 5.4 / 58.0 MiB†` |
| `cpython -j8 -P -c 'PyObject(?=_)'` | `6.93` | `7.45` | `23.39` | `1.07×` | `3.37×` | `7.1 / 8.5 / 11.4 MiB` |
| `cpython -j8 -c '\w{18,}'` (Unicode) | `59.37` | `35.12` | `33.27` | `0.59×` | `0.56×` | `7.4 / 8.9 / 19.4 MiB` |
| `startup --version` | `0.47` | `0.61` | `0.52` | `1.29×` | `1.09×` | `3.2 / 4.2 / 3.4 MiB` |

Ratios are `other / kgrep` (above `1.00×` means kgrep is faster) and are
computed from unrounded `hyperfine` medians, so a ratio can differ in the last
digit from dividing the rounded milliseconds shown. Corpora: `python/cpython`
(5,740 files), `kizu-lang/kizu` (3,773 files), and one 54.0 MiB (56.7 MB)
single file.

### 2. Footprint & Whole-Tool Build Time (same Ryzen 7 9700X)

| Metric | `kgrep 0.2.0` | `bgrep 0.1.7` | `ripgrep 16.0.0` |
|---|---:|---:|---:|
| Stripped binary (`linux-x86_64`) | **`1.07 MiB`** (`1,117,264 B`; `.text 989 KiB`, `.rodata 79 KiB`; `.tar.gz 410 KiB`) | `2.97 MiB` (`3,116,040 B`, `2.79×`) | `4.43 MiB` gnu (`4,646,440 B`, `4.16×`) / `4.98 MiB` musl static-pie (`5,220,648 B`, `4.67×`) |
| Source | `13,602` prod LOC (`14,375` LOC in 25 `src/*.kizu` files, plus a `184`-LOC Wave-1 test driver); `0 unsafe`, `0 comments`, `0 C`, `0` external dependencies | — | ~50-crate Rust workspace, default features |
| Whole-tool cold release build | **`1.06 s`** (`kizu v0.35.0`, fresh `XDG_CACHE_HOME`, no LLVM) | omitted‖ | `11.6 s` (`rustc 1.99.1`, `--release`) |
| Whole-tool 1-file edit release rebuild | **`0.69 s`** | omitted‖ | `3.65 s` |
| Whole-tool typecheck | `165 ms` (`kizu check .`, fresh cache) | omitted‖ | `158 ms` (`cargo check`, warm dependencies) |

kgrep build flags: `--target native --opt --cpu x86-64-v3`. The 1-file edit
rebuild mutates `src/main.kizu` on every run.

### Benchmark fairness notes

- **Output parity**: every search and walk workload produces identical output in
  all three tools, verified as **14/14 sorted line-multiset SHA-256 parity**
  (`LC_ALL=C sort | sha256sum`). Multi-thread (`-j8`) directory walks schedule
  files nondeterministically across threads in all three tools, so raw output
  order differs run to run; sorted comparison is the fair check.
- `*` **Single-file `-j8` vs ripgrep's single-thread design**: for explicit
  regular files `>= 2 MiB` with more than one thread, kgrep splits the file
  into line-aligned chunks across worker threads via `pread`
  (`std::fs::File.read_at`) with deterministic chunk-ordered output. ripgrep
  intentionally searches a single file on one thread. The `54.0 MiB -j1` rows
  are the single-core apples-to-apples comparison.
- `†` **Single-file Peak RSS (`mmap` vs streaming)**: ripgrep maps large single
  files with `mmap(2)` by default, so resident page-cache pages count toward
  `ru_maxrss` (`~58 MiB`; `rg --no-mmap` uses ~4 MiB). kgrep streams through
  fixed `260 KiB` `pread`/`read` buffers.
- `§` **Default thread counts differ**: with `-j` omitted on this 8C/16T CPU,
  kgrep uses `min(8, cpu_count) = 8` threads, ripgrep `min(12, cpu_count) = 12`,
  and bgrep more (visible in RSS: `8.7 / 10.8 / 14.2 MiB`). The `-j8` rows are
  the equal-thread-count comparison.
- **Harness**: `hyperfine -i -N` (25 runs, 5 warmups) for 16 workloads;
  `hyperfine -S` for the `> /tmp/out` shell-redirection row. Binaries and
  linkage are listed above (kgrep `x86-64-v3` dynamic glibc; bgrep
  non-baseline dynamic glibc; ripgrep musl static-pie with runtime AVX2
  dispatch). Measured on **WSL2** (Linux 6.6.87); sub-10 ms medians carry
  roughly `0.2`–`0.6 ms` of WSL2 jitter, and absolute numbers differ on
  bare-metal Linux.
- **`-P` and where ripgrep's engines win**: kgrep has **no PCRE2 JIT**. For
  `-P 'PyObject(?=_)'`, kgrep extracts the literal `PyObject_` across the
  positive lookahead and prefilters 256 KiB chunks with fused AVX2 SIMD before
  running its pure-Kizu bytecode VM; `rg -P` hands the pattern to `libpcre2`
  JIT without that outer cross-lookahead prefilter, hence `3.37×`. This is a
  prefilter win, not a faster regex VM: on regexes with no extractable ASCII
  literal or with heavy backtracking, `libpcre2`'s native JIT is faster, and
  ripgrep's native UTF-8 byte DFA wins Unicode `\w{18,}` (`33.27 ms` vs
  `59.37 ms`, `1.78×`), because kgrep falls back to per-line Unicode scanning
  on every 256 KiB chunk that contains non-ASCII UTF-8.
- **Build times are whole-tool latency**, not per-LOC compiler throughput:
  kgrep (`13,602` prod LOC, 0 dependencies, direct Kizu native code generation
  without LLVM) versus ripgrep's ~50-crate Rust workspace on `rustc 1.99.1`.
  The codebases and dependency graphs differ greatly in size.
- `‖` **bgrep build time is omitted** because the Blood compiler is
  closed-source and not publicly released.

## Options

| Purpose | Options |
| --- | --- |
| Patterns | positional pattern, repeated `-e/--regexp`, repeated `-f/--file`, `-F`, `-P/--pcre2`, `--engine`, `--auto-hybrid-regex` |
| Matching | `-i`, `-s`, `-S`, `-w`, `-x`, `-v`, `-U/--multiline`, `--multiline-dotall`, `--crlf`, `--null-data`, `--no-unicode` |
| Prefixes | `-n`, `-N`, `--column`, `-b`, `-H`, `-I/--no-filename`, `--trim`, `--path-separator` |
| Output | `-l`, `--files-without-match`, `-c`, `--count-matches`, `--include-zero`, `--files`, `-q`, `-o`, `-r/--replace`, `--passthru`, `--stats` |
| Context | `-A`, `-B`, `-C`, `-m/--max-count`, `--context-separator`, `-M/--max-columns`, `--max-columns-preview` |
| Format | `--heading`, `--no-heading`, `--color`, `--vimgrep`, `--json`, `-0/--null`, `--hyperlink-format`, `--field-match-separator` |
| Filtering | repeated `-g`, `--iglob`, `-t`, `-T`, `--type-add`, `--type-clear`, `--type-list`, `--hidden/-.`, `-u/-uu/-uuu`, `--max-filesize` |
| Ignore policy | `--no-ignore`, `--no-ignore-vcs`, `--no-ignore-dot`, `--no-ignore-global`, `--no-ignore-parent`, `--no-ignore-exclude`, `--ignore-file`, `--no-require-git` |
| Traversal & input | `-L`, `--max-depth`, `--one-file-system`, `-a`, `--binary`, `-E/--encoding`, `-z/--search-zip` (gzip, bzip2, xz, zstd, lz4) |
| Execution | `-j`, `--sort` / `--sortr` with `path\|modified\|accessed\|created\|none`, `--no-config`, `--line-buffered`, `--block-buffered` |
| Help | `-h/--help`, `-V/--version` |

Short options can be bundled, values can be attached, long options accept
`=value`, and `--` ends option parsing. Exit codes are **0** for a match,
**1** for no match, and **2** for an argument or I/O error. `--files` succeeds
when it prints a file. Explicit paths bypass traversal filters.

The default regex engine is Unicode-aware (Unicode 16.0 tables) and supports
literals, `.`, classes and negated classes, ranges, `\d/\D/\w/\W/\s/\S`,
`\p{..}/\P{..}`, `^/$/\b/\B`, groups, `(?:...)`, alternation,
`*`, `+`, `?`, `{n}`, `{n,}`, `{n,m}`, lazy repeats, inline flags such as `(?i)`, and
`\n/\r/\t/\xHH`. `-P` selects the pure-Kizu PCRE-style engine described under
[compatibility limits](#compatibility-limits). `--type-list` follows
ripgrep's built-in type table and adds `kizu: *.kizu`.

## Architecture

Built with official **Kizu `v0.36.1`** (`0 unsafe`, `0 C`, `0` external dependencies, no `libpcre2`, no LLVM):

- **256-bit `std::simd::u8x32` SIMD & Hardware 256-bit Teddy**: Hot search
  loops run 128-byte-unrolled (4×32B) register-resident `u8x32` scans with zero
  inner-loop bounds checks and zero stack spills on `linux-amd64-v3`:
  one/two/three/four-byte search, backward newline scan, newline popcount, and
  rare-byte packed-pair literal filters (exact and case-folded). Pattern
  scanners are fused with NUL and non-ASCII detection in the same pass, so
  ripgrep's buffer-level binary detection and the Unicode fallback cost no
  extra scan; all-ASCII chunks take byte and nibble-table class-run fast paths,
  and any chunk containing non-ASCII UTF-8 falls back to full Unicode matching.
  Multi-literal alternations (2–64 patterns) use hardware 256-bit Teddy via
  `lookup_nibble_u8x32` (AVX2 `vpshufb` / NEON `tbl`) and `shr4_u8x32` across
  1-byte, 2-byte, 3-byte, and shared-prefix `eq1+vpshufb` leaf scanners with
  inline verification; larger literal sets (>64) use a compact edge-list
  Aho–Corasick automaton.
- **Regex Engine & Bounded Lazy DFA**: Regexes compile to a bounded Thompson
  program. Ordered PikeVM execution preserves greedy/lazy and alternation
  priority without exponential backtracking. Eligible boolean searches—including
  `Mode::Lines` when match spans are not needed—use a bounded lazy DFA that
  flushes and reuses its 256-state cache on saturation (with a thrash guard
  falling back to the VM on pathological state blowup). Literal-prefix,
  case-folded prefix, 2–64 way prefix alternation, and required-inner-literal
  extraction drive chunk-wide `u8x32` / hardware Teddy prefiltering across
  256 KiB buffers, jumping straight into the DFA on prefix hits. For patterns
  with a bounded match length, the VM starts threads only inside the window
  that can reach the next required literal or inner literal alternation, so
  `.{0,40}needle.{0,40}` stays linear and fast on multi-MiB binary lines.
- **Lock-Free Root Ignore & 8-Bucket $O(1)$ `.gitignore` Index**: Unsorted
  `ReadDir` preserves `d_type` entry kinds and observes `.git`, `.gitignore`,
  `.ignore`, and `.rgignore` in the same pass, avoiding failed probes on
  directories without ignore files. Ancestor, global, and root ignore rules
  preload into an immutable lock-free `root_ig` store before worker threads
  spawn—so directories without nested ignore files take zero locks—while nested
  ignore files chain lazily in `RwLock<IgStore>`. Each layer compiles once into
  an $O(1)$ indexed structure with bitset prefilters across 8 lookup buckets
  (exact basenames, single-dot extensions, anchored paths, and 5 character-indexed
  fallback glob buckets), preserving exact Gitignore and hidden-directory
  negation precedence.
- **Safe `File.read_at` Single-File & Scoped Directory Concurrency**:
  Single-thread (`-j 1`) invocations run inline on the main thread with zero
  thread creation or mutex locking. Multi-thread (`jobs > 1`) searches on
  explicit regular files `>= 2 MiB` split the file into line-aligned windows and
  chunks across worker threads using immutable `std::fs::File.read_at` (`pread`)
  with deterministic chunk-ordered output. Multi-file walks use scoped workers
  (worker 0 on the main thread), per-worker scratch Regions, reusable read and
  path buffers, and dynamic directory + file-batch work stealing. Walked
  regular files under `-l`, `-q`, and `--files-without-match` skip `fstat`.
- **Pure-Kizu `-P`, Encodings & Archives**: `-P` compiles to a pure-Kizu
  backtracking bytecode VM; literals extracted across positive lookaheads and
  alternations drive the same SIMD chunk prefilters before the VM runs. The
  same bytecode serves Unicode-sensitive default-engine patterns on non-ASCII
  lines. Programs without lookaround, backreferences, atomic groups, or `\R` run the
  backtracker under a step budget proportional to the remaining input and fall
  back to a UTF-8-aware PikeVM over the same bytecode, so they never hit the
  backtracking limit.
  UTF-16/Latin-1/Windows-1252 transcoding and gzip/bzip2/xz/zstd/lz4
  decompression are pure Kizu and run in memory.
- **Contiguous Output & Sorted Mode**: A 64 KiB per-worker output batch buffer
  and per-file ownership prevent output from different files interleaving while
  minimizing `write()` syscalls. Quiet search publishes an atomic stop flag.
  A closed stdout pipe (`std::io::Error::BrokenPipe`) also publishes the stop
  flag: workers waiting to write discard their batches, nothing is printed to
  stderr, and the exit status follows ripgrep (a match counts unless the pipe
  closed while its file was still being searched in sequential or single-file
  mode). Other write failures print one diagnostic and exit 2.
  `--files` never opens file contents or allocates read buffers. Sorted mode
  runs single-threaded. Path sorting orders entries during traversal.
  Timestamp sorting orders files across all roots, preserves traversal order
  for ties, and uses the millisecond precision exposed by Kizu. Missing
  timestamps sort last with `--sort` and first with `--sortr`.
- **Hyperlink Hostname**: Formats that use `{host}` look up the OS hostname
  when hyperlinks are enabled. A failed lookup expands to an empty string.

## Verification

```sh
scripts/check.sh
KGREP_BYPASS=1 KGREP_REAL_CORPUS=/path/to/a/repository scripts/check.sh --real
# With llvm-mingw on PATH:
scripts/check.sh --cross-windows
```

The script verifies a pinned official Kizu `v0.36.1` compiler archive, runs lint
and the source policy (`0 unsafe`, `0 comments`, `0 C`), unit tests, installer
tests, optimized compilation, stripping, linkage checks, and parity tests. The
workflow builds macOS arm64, Linux amd64 baseline, Linux amd64 v3, Linux arm64,
and Windows amd64, then runs the Windows executable, unit tests, parity suite,
and PowerShell installer on a native Windows runner. Release publishing is
restricted to `v*` tags.

The differential suite compares stdout bytes and exit status against
ripgrep when installed. Independently recorded ripgrep expectations
also run on every platform. JSON compares all event and statistics fields
except elapsed times; elapsed times cannot be byte-identical between two
executions. Text output is compared without sorting or normalization.
Unsorted worker tests separately compare line multisets and verify that
large output batches preserve contiguous file blocks. Windows expectations
account for native separators, filename color, and binary JSON behavior.

On macOS arm64, `v0.2.5` passed **1058 fixture and 4 repository parity cases**
against ripgrep 15.2.0, including timestamp sorting and raw hostname hyperlink
output with `HOSTNAME` unset. The Wave-1 suite covers Unicode 16.0 properties,
case folding and word boundaries, UTF-16/Latin-1/Windows-1252 transcoding and
BOM handling, and gzip/bzip2/xz/zstd/lz4 decompression. Coverage includes `u8x32` 128B/32B
boundary edges, 2–64-way hardware Teddy (overlapping matches and `-i`),
multi-threaded `File.read_at` single-file parity across output modes,
indexed ignore precedence, hidden-directory negation, globstar, sorted
directory order, symlink loops, buffer-level binary detection, CRLF,
`--null-data`, multiline `-U`, `-P` lookaround and backreferences, empty input,
final newline absence, stdin, named pipes and `/dev/fd/N` process substitution
(including multi-chunk input), `/dev/null`, broken symlinks, context, DFA
cache flushing and thrash fallback, reads spanning 256 KiB boundaries, and
closed-pipe output (stdout pipes closed before launch or after one line, for a
small file, a 200,000-line parallel `File.read_at` file, and a 16-file parallel
walk) with exit status compared against ripgrep. Results and output SHA-256 hashes are
written to `.artifacts/parity.json`.

Manual byte-identical comparison:

```sh
KGREP_BYPASS=1 LC_ALL=C rg --no-config --color never --no-heading --sort path -n -H -F 'fn ' src > /tmp/rg.out
LC_ALL=C .artifacts/kgrep --no-config --color never --no-heading --sort path -n -H -F 'fn ' src > /tmp/kgrep.out
cmp /tmp/rg.out /tmp/kgrep.out
shasum -a 256 /tmp/rg.out /tmp/kgrep.out
```

### Footprint

Release `v0.2.0` (the benchmarked build), built with the official Kizu
`v0.35.0` compiler and `--opt --cpu x86-64-v3`, then stripped:

| Target | Bytes | Sections | Dynamic linkage |
| --- | ---: | --- | --- |
| Linux amd64 v3 | 1,117,264 (`1.07 MiB`; `.tar.gz` `410 KiB`) | `.text 989 KiB`, `.rodata 79 KiB` | standard libc/libm/libpthread only |

Source: `13,602` production LOC (`14,375` LOC across 25 `src/*.kizu` files,
including two unit-test modules) plus a `184`-LOC Wave-1 test driver in
`tests/wave1`; `0 unsafe`, `0 comments`, `0 C`, `0` external package
dependencies (`python3 scripts/source-policy.py`).

```sh
wc -c .artifacts/kgrep
otool -L .artifacts/kgrep
# Linux:
ldd .artifacts/kgrep
```

### Compatibility limits

- Regex syntax is Unicode-aware by default (UTF-8 `.`, Unicode `\w \d \s \b`,
  `\p{..}`/`\P{..}` from Unicode 16.0 tables, simple case folding for `-i`,
  `-S`, and `(?i)`); `--no-unicode` and `(?-u)` select byte semantics. ASCII
  patterns keep the SIMD byte fast paths and never decode UTF-8.
- `-P`/`--pcre2` uses a pure-Kizu backtracking engine; it does **not** link
  `libpcre2` and has no JIT. It supports lookahead, bounded lookbehind (up to
  65,535 code points), numbered and named captures and backreferences, atomic
  groups `(?>...)`, possessive quantifiers, `\R`, `\0`, `(?#...)`, and inline
  `(?imsxu)` flags. A 20,000,000-step backtracking guard exits 2 on
  pathological superlinear backtracking; it applies only to patterns that use
  lookaround, backreferences, atomic groups, possessive quantifiers, or `\R`,
  or that mix `(?-u)` byte items with Unicode items. All other patterns, with or
  without `-P`, run in linear time. PCRE2 recursion/subroutines,
  conditionals, backtracking verbs such as `(*SKIP)`/`(*FAIL)`, `\K`, and `\G`
  are not implemented.
- `-E`/`--encoding` and BOM sniffing use a pure-Kizu transcoder supporting
  `auto` (UTF-8/UTF-16 BOM), `none`, `utf-8`, `utf-16`, `utf-16le`,
  `utf-16be`, `latin1`, and `windows-1252`. Other `encoding_rs` encodings
  (for example `shift_jis`, `euc-jp`, `gbk`, `big5`, `windows-1251`) are not
  supported (exit 2).
- `-z`/`--search-zip` decodes gzip, bzip2, xz (LZMA2 with BCJ x86 and Delta
  filters), zstd (no external dictionaries), and lz4 with pure-Kizu in-memory
  decoders; compressed input and decompressed output are capped at 256 MiB and
  no external programs are invoked. `.Z`, `.br`, `.7z`, and `.zip` are not
  supported. A compressed file suffix whose contents are not in one of those
  formats is reported as an error, as is corrupt or truncated data (after
  searching any decoded prefix).
- `-U`, `-r`, and `--null-data` follow ripgrep's output semantics. Non-`-o`
  multiline replacement (`-U -r`) and `-U --json` buffer each contiguous match
  block in memory (`-U -o -r` streams). Under `-U --null-data`, an alternation
  mixing `\A` and `^` anchors has one documented anchor edge case.
- Binary detection follows ripgrep's buffer-level NUL scan: walked files
  stop at the buffer holding the first NUL, explicit files and `--binary`
  print the "binary file matches" notice, and `-a` searches as text.
- Windows requires an explicit `-` path for piped stdin. The official Kizu
  API does not expose standard-handle kind or terminal detection. POSIX
  detection uses metadata on an opened `/dev/stdin`; explicit `-` is portable.
  Automatic terminal color/heading selection (`isatty`) is not implemented.
- `--type-list` includes `kizu: *.kizu` in addition to ripgrep's built-in
  types. `RIPGREP_CONFIG_PATH` configuration files are not loaded.
- Ignore files support inherited directory rules, VCS boundaries, global
  excludes, and the documented wildcard forms. Git configuration includes
  (`[include]`, `[includeIf]`) and arbitrary gitconfig syntax are not
  implemented.
- The legacy byte regex engine is capped at 4,096 AST nodes, 8,192
  instructions, 64 nested groups, and repeat bounds of 1,000; patterns beyond
  it use the PCRE-style engine, which caps group depth at 128, AST nodes at
  65,536, and emitted instructions at 200,000. Lazy DFA storage has explicit
  state/member caps below 2 MiB; saturation selects the VM. Individual lines
  are capped at 256 MiB.
- Filesystem races and output failures are reported. A closed stdout pipe
  ends the search silently like ripgrep. Other stdout write failures, such as
  `EBADF` from a read-only descriptor, print one diagnostic and exit 2, while
  ripgrep ignores `EBADF` on stdout. Stderr ordering in
  parallel traversal is nondeterministic. Blocking OS reads are checked for
  cancellation between operations, not interrupted in progress.

[MIT license](LICENSE).
