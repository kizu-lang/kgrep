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

## Benchmarks

Measured on **AMD Ryzen 7 9700X (8 cores / 16 threads), Linux x86-64 (WSL2), warm page cache, 9-round interleaved medians**.

Binaries compared:
- `kgrep 0.1.0` (`linux-amd64-v3`, built with official Kizu `v0.34.0`, safe 128-bit `std::simd::u8x16`, 0 `unsafe`, 0 C, 0 PCRE2) — **403 KiB** stripped
- `bgrep 0.1.6` (`linux-x86_64`, non-baseline release binary) — **2.98 MiB** stripped
- `ripgrep 16.0.0` (official stripped release binary) — **4.43 MiB** gnu / **4.98 MiB** musl

Corpus: `kizu-lang/kizu` repository (3,773 files) + 54.0 MiB (56.7 MB) concatenated source file (`big50m.txt`). Every workload below was verified for **9/9 byte-exact SHA-256 output parity** (`kgrep == bgrep == ripgrep`) under `--sort path --color never --no-heading` (and `--no-config` for `rg`). Scope note: `kgrep` uses ASCII/byte-regex semantics (no Unicode properties or Unicode case folding), whereas `ripgrep` provides full Unicode regex support.

### 1. Real Repository Workloads (default flags, 3,773 files)

| Workload | `kgrep 0.1.0` | `bgrep 0.1.6` | `ripgrep 16.0.0` | vs `ripgrep` | vs `bgrep` |
|---|---:|---:|---:|---:|---:|
| `literal 'fn '` | **5.90 ms** | 6.88 ms | 8.22 ms | **1.39× faster** | **1.17× faster** |
| `-l 'fn '` | **5.29 ms** | 6.74 ms | 7.18 ms | **1.36× faster** | **1.27× faster** |
| `-c 'fn '` | **5.82 ms** | 6.96 ms | 7.40 ms | **1.27× faster** | **1.19× faster** |
| `3-way 'fn \|struct \|enum '` | **6.68 ms** | 8.06 ms | 7.51 ms | **1.12× faster** | **1.21× faster** |
| `regex 'fn [a-z_]+\('` | **6.63 ms** | 8.51 ms | 7.71 ms | **1.16× faster** | **1.28× faster** |
| `--files` | **2.13 ms** | 3.98 ms | 5.10 ms | **2.39× faster** | **1.87× faster** |

### 2. Single-Core Large File (54.0 MiB / 56.7 MB, `-j 1`)

| Workload | `kgrep 0.1.0` | `bgrep 0.1.6` | `ripgrep 16.0.0` | vs `ripgrep` | vs `bgrep` |
|---|---:|---:|---:|---:|---:|
| `literal 'fn '` | **7.26 ms** | 5.83 ms | 7.58 ms | **1.04× faster** | 0.80× |
| `-c 'fn '` | **6.51 ms** | 5.02 ms | 6.97 ms | **1.07× faster** | 0.77× |
| `rare 'X25519MLKEM'` (~12.5 GB/s) | **4.52 ms** | 3.37 ms | 4.59 ms | **1.02× faster** | 0.75× |
| `3-way 'fn \|struct \|enum '` | 14.39 ms | 9.94 ms | 12.19 ms | 0.85× | 0.69× |
| `regex 'fn [a-z_]+\('` | **9.31 ms** | 9.74 ms | 8.39 ms | 0.90× | **1.05× faster** |

### 3. Startup & Footprint (Linux x86-64)

| Metric | `kgrep 0.1.0` | `bgrep 0.1.6` | `ripgrep 16.0.0` |
|---|---:|---:|---:|
| Stripped binary size | **403 KiB** | 2.98 MiB (7.6×) | 4.43 MiB gnu / 4.98 MiB musl (11.2× / 12.6×) |
| Empty startup (`--version`) | **0.53 ms** | 0.70 ms | 0.93 ms |
| `-j 1 --files` total syscalls | **1,977** (11 `write`, 0 `clone3`) | 2,320 | — |

**Honest Notes:**
- Measured under Linux x86-64 on **WSL2**; absolute numbers vary on bare-metal Linux.
- `kgrep` implements ASCII/byte-oriented regexes and case folding rather than full Unicode regexes, which keeps the engine and binary small compared to `ripgrep`.
- Single-core raw throughput uses safe 128-bit `std::simd::u8x16` + 256 KiB `read()` (no `mmap`, no 256-bit AVX2 yet), so on single-file raw scans `kgrep` matches or edges `ripgrep` on literals (`~12.5 GB/s` rare scan) while trailing `bgrep`'s AVX2 raw scan and `ripgrep` on 3-way alternation / regex.
- Thread scaling: default flags cap workers sensibly for low-contention repository walks and stay smooth up to `-j 16` (`7.35 ms` vs `ripgrep 8.48 ms` vs `bgrep 10.73 ms` on `literal 'fn '`), while at explicit `-j 4` `bgrep` runs `4.12 ms` vs `kgrep 6.56 ms` vs `ripgrep 7.23 ms`.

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

- Register-resident 128-bit SIMD (`std::simd::u8x16`), unrolled to 64 bytes:
  one/two/three/four-byte search, backward newline scan, NUL detection, newline
  popcount, and rare-byte packed-pair literal filters (exact and case-folded).
  Two-to-four literal alternations use 64-byte-unrolled multi-byte SIMD
  prefilters; 5–64 literal alternations use 64-byte-unrolled `u8x16` multi-set
  SIMD prefilters with inline 3-byte bucket verification; larger literal sets (>64) use
  a compact edge-list Aho–Corasick automaton.
- Regex compiles to a bounded Thompson program. Ordered PikeVM execution
  preserves greedy/lazy and alternation priority without exponential
  backtracking. Eligible boolean searches—including `Mode::Lines` when match
  spans are not needed—use a bounded lazy DFA that flushes and reuses its
  256-state cache on saturation (with a thrash guard falling back to the VM on
  pathological state blowup). Literal-prefix, case-folded prefix, 2–64 way
  prefix alternation, and required-inner-literal extraction drive chunk-wide
  SIMD prefiltering directly across 256 KiB buffers, jumping straight into the
  DFA on prefix hits.
- Unsorted `ReadDir` preserves entry kinds and observes `.git`, `.gitignore`,
  `.ignore`, and `.rgignore` in the same pass, avoiding failed probes on
  directories without ignore files. Each ignore file compiles once into an
  immutable O(1) indexed layer (hash tables for exact basenames, single-dot
  extensions, and anchored paths, plus a compact fallback slice for complex
  globs) chained by parent ID inside a shared `RwLock<IgStore>` with zero
  per-directory rule copying and exact Gitignore/hidden-directory negation
  precedence.
- Single-thread and single-file invocations run inline on the main thread with
  zero thread creation or mutex locking. Parallel runs use long-lived scoped
  workers (with worker 0 on the main thread), per-worker scratch Regions,
  reusable 256 KiB 4096-aligned read buffers, per-worker local directory stacks
  with dynamic directory and mid-loop file-batch donation when idle workers
  exist, and flat reusable scheduler buffers.
- A 64 KiB per-worker output batch buffer and file ownership prevent output
  from different files interleaving while minimizing `write()` syscalls. Quiet
  search publishes an atomic stop flag. `--files` never opens file contents or
  allocates read buffers. Sorted mode uses single-threaded, per-directory
  heapsort traversal, matching ripgrep's directory ordering.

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

Current local verification: **19 unit test groups and 168 fixture/parallel
checks plus real-repository checks passed**, against ripgrep 15.2.0. Tests cover 225-rule indexed ignore precedence,
hidden-directory negation (`.idea`), globstar, fast-path globs, sorted directory order, symlink loops, binary detection,
CRLF, empty input, final newline absence, stdin, gzip, context, output modes,
2–4 way multi-literal SIMD and 5–64 way multi-set SIMD (exact and `-i`), regex prefix/alternation prefilters,
DFA cache flushing and thrash fallback, and reads spanning 256 KiB boundaries. Results and output SHA-256
hashes are written to `.artifacts/parity.json`.

Manual byte-identical comparison:

```sh
LC_ALL=C rg --no-config --color never --no-heading --sort path -n -H -F 'fn ' src > /tmp/rg.out
LC_ALL=C .artifacts/kgrep --no-config --color never --no-heading --sort path -n -H -F 'fn ' src > /tmp/kgrep.out
cmp /tmp/rg.out /tmp/kgrep.out
shasum -a 256 /tmp/rg.out /tmp/kgrep.out
```

### Footprint

Measured with the official v0.34.0 compiler and `--opt`, then stripped:

| Target | Bytes | Dynamic linkage |
| --- | ---: | --- |
| macOS arm64 | 405,816 | `/usr/lib/libSystem.B.dylib` only |
| Linux amd64 v3 | 412,736 | standard libc/libm/libpthread only |

```sh
wc -c .artifacts/kgrep
otool -L .artifacts/kgrep
# Linux:
ldd .artifacts/kgrep
```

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
