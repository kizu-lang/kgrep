# kgrep

A searcher written in safe Kizu, with ripgrep-compatible command-line options.
Built with the **official Kizu v0.35.0** release. No application `unsafe`, no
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

Release `v0.1.1` builds cleanly with official Kizu `v0.35.0`. The compatibility
limits below are part of its contract; this is not a claim of complete ripgrep
feature or Unicode compatibility.

## Install

```sh
brew install kizu-lang/tap/kgrep
curl -fsSL https://raw.githubusercontent.com/kizu-lang/kgrep/main/install.sh | sh
```

The shell installer verifies the release archive against `SHA256SUMS.txt`
and installs to `~/.local/bin`. Set `KGREP_VERSION=v0.1.1` to pin a version or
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

Measured on **AMD Ryzen 7 9700X (8 cores / 16 threads), Linux 6.6.87 (NixOS WSL2), warm page cache, `hyperfine -N` medians (25–60 runs)**.

Binaries compared:
- `kgrep 0.1.1` (`linux-amd64-v3`, built with official Kizu `v0.35.0`, dynamically linked glibc, stripped): **`527 KiB`** (`539,728 B`, `0 unsafe`, `0 C`, `0 PCRE2`, `0 LLVM`)
- `bgrep 0.1.7` (`linux-x86_64`, official non-baseline release, dynamically linked glibc, stripped): **`2.97 MiB`** (`3,116,040 B`, `5.8×`)
- `ripgrep 16.0.0` (official upstream releases, stripped): **`4.43 MiB`** `linux-gnu` dynamic (`4,646,440 B`, `8.6×`) / **`4.98 MiB`** `linux-musl` static-pie (`5,220,648 B`, `9.7×`, used for `hyperfine -N` timings; runtime AVX2 dispatch)

**12/12 byte-exact SHA-256 output parity** verified (`kgrep 0.1.1 == bgrep 0.1.7 == ripgrep 16.0.0`) across `python/cpython` (5,740 files, 140 MB), `kizu-lang/kizu` (3,773 files), and a 54.0 MiB (56.7 MB) single file (`-j 1` and `-j 8`).

### 1. Search Speed & Peak RSS (`hyperfine -N` median ± stddev ms)

| Workload | `kgrep 0.1.1` | `bgrep 0.1.7` | `ripgrep 16.0.0` | vs `rg` | vs `bgrep` | Peak RSS (`k / b / r`) |
|---|---:|---:|---:|---:|---:|---|
| `startup --version` | `0.45 ± 0.06` | `0.59 ± 0.07` | `0.50 ± 0.06` | `1.10×` | `1.32×` | — |
| `cpython [-j8] --files` (5,740 files) | `3.53 ± 0.36` | `2.47 ± 0.61` | `8.06 ± 0.75` | `2.28×` | `0.70×` | `3.5 / 5.6 / 8.5 MiB` |
| `cpython [-j8] -n 'PyObject'` | `8.17 ± 0.44` | `7.85 ± 0.48` | `12.63 ± 0.60` | `1.55×` | `0.96×` | `5.5 / 9.1 / 12.2 MiB` |
| `cpython [-j8] -l 'PyObject'` | `6.81 ± 0.38` | `5.92 ± 0.57` | `12.45 ± 0.83` | `1.83×` | `0.87×` | `5.0 / 7.4 / 10.9 MiB` |
| `cpython [-j8] -c 'PyObject'` | `7.26 ± 0.41` | `7.38 ± 0.63` | `12.80 ± 0.73` | `1.76×` | `1.02×` | `5.0 / 8.5 / 10.9 MiB` |
| `cpython [-j8] -n 3-way` | `8.65 ± 0.52` | `8.61 ± 0.82` | `13.88 ± 0.68` | `1.60×` | `0.99×` | `5.5 / 9.5 / 12.4 MiB` |
| `cpython [-j8] -n 5-way` | `9.43 ± 0.58` | `8.55 ± 0.56` | `14.11 ± 0.60` | `1.50×` | `0.91×` | `5.4 / 9.5 / 12.6 MiB` |
| `cpython [-j8] -n regex 'Py[A-Z][a-z]+_New\('` | `9.82 ± 0.38` | `9.65 ± 0.66` | `12.16 ± 0.62` | `1.24×` | `0.98×` | `5.8 / 8.9 / 11.1 MiB` |
| `cpython [default] -n 'PyObject'` | `8.22 ± 0.49` | `9.29 ± 0.70` | `12.25 ± 0.59` | `1.49×` | `1.13×` | `5.5 / 10.6 / 14.2 MiB` |
| `cpython [-j8] -n 'PyObject' > /tmp/out` (mean, 15 runs) | `13.0 ± 1.7` | `10.9 ± 1.3` | `20.4 ± 0.9` | `1.57×` | `0.84×` | `5.2 / 9.1 / 11.9 MiB` |
| `kizu [-j8] --files` (3,773 files) | `2.42 ± 0.23` | `3.01 ± 0.81` | `6.37 ± 0.67` | `2.64×` | `1.24×` | `3.8 / 5.6 / 7.1 MiB` |
| `kizu [-j8] -n 'fn '` | `4.77 ± 0.34` | `5.32 ± 0.80` | `8.36 ± 0.65` | `1.75×` | `1.12×` | `4.5 / 7.6 / 8.0 MiB` |
| `54.0 MiB [-j1] rare 'X25519MLKEM'` | `3.34 ± 0.16` | `3.38 ± 0.16` | `3.90 ± 0.17` | `1.17×` | `1.01×` | `3.4 / 5.0 / 58.0 MiB†` |
| `54.0 MiB [-j1] -n 'fn '` | `8.22 ± 0.39` | `7.69 ± 0.30` | `14.39 ± 0.47` | `1.75×` | `0.94×` | `3.2 / 5.1 / 58.0 MiB†` |
| `54.0 MiB [-j1] 5-way` | `20.92 ± 0.39` | `20.67 ± 0.42` | `32.79 ± 0.54` | `1.57×` | `0.99×` | `3.2 / 5.5 / 58.2 MiB†` |
| `54.0 MiB [-j8] rare 'X25519MLKEM'`* | `2.12 ± 0.16` | `3.89 ± 0.21` | `3.89 ± 0.19`* | `1.84×`* | `1.84×` | `4.3 / 6.6 / 58.0 MiB†` |
| `54.0 MiB [-j8] -n 'fn '`* | `4.63 ± 0.30` | `18.09 ± 0.99` | `14.47 ± 0.35`* | `3.12×`* | `3.90×` | `10.4 / 7.8 / 58.0 MiB†` |
| `54.0 MiB [default] rare 'X25519MLKEM'`* | `2.13 ± 0.15` | `3.90 ± 0.21` | `3.90 ± 0.18`* | `1.83×`* | `1.84×` | `4.2 / 6.8 / 58.0 MiB†` |

### 2. Footprint, Syscalls & Whole-Tool Build Time (same Ryzen 7 9700X)

| Metric | `kgrep 0.1.1` | `bgrep 0.1.7` | `ripgrep 16.0.0` |
|---|---:|---:|---:|
| Stripped binary size (`linux-x86_64` dynamic glibc) | **`527 KiB`** (`539,728 B`) | `2.97 MiB` (`3,116,040 B`, `5.8×`) | `4.43 MiB` (`4,646,440 B`, `8.6×`) / `4.98 MiB` static-pie musl (`9.7×`) |
| `cpython` `-j 1 --files` total syscalls (`strace -fc`) | **`2,704`** | `3,059` | `6,181` |
| `kizu` `-j 1 --files` total syscalls (`strace -fc`) | **`1,977`** | `2,318` | `4,466` |
| Whole-tool cold release build (`hyperfine`) | **`0.54 s`** (`kizu v0.35.0`, `--opt --cpu x86-64-v3`, no LLVM) | *compiler not yet publicly released* | `11.64 s` (`rustc 1.99.1`, `--release`, default features) |
| Whole-tool 1-file edit release rebuild | **`0.31 s`** (`0.16 s` debug) | *compiler not yet publicly released* | `3.65 s` |
| Whole-tool typecheck (`kizu check` / `cargo check`) | **`88 ms`** (`1.7 ms` no-op rebuild, `0.36 s` cold debug) | *compiler not yet publicly released* | `158 ms` |

**Honest Notes:**
- `*` **Single-file multi-thread (`-j 8` / default) vs single-thread design**: For regular files `>= 2 MiB` when `jobs > 1`, `kgrep` splits the file into line-aligned chunks across worker threads using safe concurrent `std::fs::File.read_at` (`pread`) with deterministic chunk-ordered output, whereas `ripgrep` intentionally searches a single file on 1 thread. The `54.0 MiB [-j1]` rows show the single-core apples-to-apples comparison.
- `†` **Single-file Peak RSS (`mmap` vs streaming)**: On large single files, `ripgrep` uses `mmap`, so Linux accounts mapped page-cache residency toward Peak RSS (`~58 MiB`), whereas `kgrep` streams through fixed `260 KiB` read buffers (`read()` / `pread()`).
- `‡` **Scope & feature differences**: `kgrep` implements an ASCII/byte-oriented regex engine (no Unicode property tables, PCRE2, multiline `-U`, or UTF-16/legacy encoding conversion) and uses a Git-style 8 KiB header NUL heuristic for binary detection rather than `ripgrep`'s full-stream NUL scan.
- **Whole-tool build times**: Build timings measure compiling each complete tool on the same machine—`kgrep` (`6,619` LOC, 0 external dependencies, `kizu v0.35.0` without LLVM) versus `ripgrep 16.0.0` (`~50`-crate Rust workspace with default features on `rustc 1.99.1`)—and reflect whole-tool build latency across very different codebase and dependency-graph sizes rather than per-LOC compiler throughput.
- Measured under Linux 6.6.87 on **WSL2**; absolute numbers vary on bare-metal Linux.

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

Built with official **Kizu `v0.35.0`** (`0 unsafe`, `0 C`, `0 PCRE2`, `0 LLVM`):

- **256-bit `std::simd::u8x32` SIMD & Hardware 256-bit Teddy**: Hot search
  loops run 128-byte-unrolled (4×32B) register-resident `u8x32` scans with zero
  inner-loop bounds checks and zero stack spills on `linux-amd64-v3`:
  one/two/three/four-byte search, backward newline scan, NUL detection, newline
  popcount, and rare-byte packed-pair literal filters (exact and case-folded).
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
  256 KiB buffers, jumping straight into the DFA on prefix hits.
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
  path buffers, lazy 8 KiB binary NUL probing, and dynamic directory +
  file-batch work stealing.
- **Contiguous Output & Sorted Mode**: A 64 KiB per-worker output batch buffer
  and per-file ownership prevent output from different files interleaving while
  minimizing `write()` syscalls. Quiet search publishes an atomic stop flag.
  `--files` never opens file contents or allocates read buffers. Sorted mode
  uses single-threaded, per-directory heapsort traversal, matching ripgrep's
  directory ordering.

## Verification

```sh
scripts/check.sh
KGREP_REAL_CORPUS=/path/to/a/repository scripts/check.sh --real
# With llvm-mingw on PATH:
scripts/check.sh --cross-windows
```

The script verifies a pinned official Kizu `v0.35.0` compiler archive, runs lint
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

Current local verification: **21 unit test groups and 219 fixture, parallel,
`File.read_at` large-file, and real-repository checks passed**, verified
against ripgrep. Tests cover `u8x32` 128B/32B boundary edges, 2/3/5/8/16-way
hardware 256-bit Teddy (overlapping matches and `-i`), multi-threaded
`File.read_at` single-file parity across normal/`-n`/`-b`/`--column`/`--column -N`/`-c`/`--count-matches`/`-l`/`--files-without-match`/`-q`/`-o`/regex/`-v -c`,
225-rule indexed ignore precedence, hidden-directory negation (`.idea`),
globstar, fast-path globs, sorted directory order, symlink loops, binary
detection, CRLF, empty input, final newline absence, stdin, gzip, context,
output modes, DFA cache flushing and thrash fallback, and reads spanning
256 KiB boundaries. Results and output SHA-256 hashes are written to
`.artifacts/parity.json`.

Manual byte-identical comparison:

```sh
LC_ALL=C rg --no-config --color never --no-heading --sort path -n -H -F 'fn ' src > /tmp/rg.out
LC_ALL=C .artifacts/kgrep --no-config --color never --no-heading --sort path -n -H -F 'fn ' src > /tmp/kgrep.out
cmp /tmp/rg.out /tmp/kgrep.out
shasum -a 256 /tmp/rg.out /tmp/kgrep.out
```

### Footprint

Measured with the official Kizu `v0.35.0` compiler and `--opt`, then stripped:

| Target | Bytes | Dynamic linkage |
| --- | ---: | --- |
| macOS arm64 | 538,088 (`525 KiB`) | `/usr/lib/libSystem.B.dylib` only |
| Linux amd64 v3 | 539,728 (`527 KiB`) | standard libc/libm/libpthread only |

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
- `-P`/`--pcre2` uses a pure-Kizu backtracking engine (lookaround, captures,
  backreferences, lazy/possessive quantifiers, atomic groups, inline
  `i m s x u` flags) with a fixed step limit; it is not linked against the
  PCRE2 library, so PCRE2-only syntax beyond that set is rejected.
- `-U`, `-r`, `-E`, and `-z` (gzip, bzip2, xz, zstd, lz4) follow ripgrep's
  output semantics; compressed input is decoded in memory up to 256 MiB.
- Binary detection follows ripgrep's buffer-level NUL scan: walked files
  stop at the buffer holding the first NUL, explicit files and `--binary`
  print the "binary file matches" notice, and `-a` searches as text.
- Windows requires an explicit `-` path for piped stdin. The official Kizu
  API does not expose standard-handle kind or terminal detection. POSIX
  detection uses metadata on an opened `/dev/stdin`; explicit `-` is portable.
  Automatic terminal color/heading selection is not implemented.
- Ignore files support inherited directory rules, VCS boundaries, global
  excludes, and the documented wildcard forms. Git configuration includes,
  conditional includes, and arbitrary gitconfig syntax are not implemented.
- The legacy byte regex engine is capped at 4,096 AST nodes, 8,192
  instructions, 64 nested groups, and repeat bounds of 1,000; patterns beyond
  it use the PCRE-style engine, which caps group depth at 128, AST nodes at
  65,536, and emitted instructions at 200,000. Lazy DFA storage has explicit
  state/member caps below 2 MiB; saturation selects the VM.
- Individual lines, compressed input, and decompressed output are capped at
  256 MiB. gzip, bzip2, xz, zstd, and lz4 use pure-Kizu whole-buffer decoders
  that enforce the output cap before appending. Under `-z`, a compressed file
  suffix whose contents are not in one of those formats is reported as an
  error, as is corrupt or truncated data (after searching any decoded prefix);
  no external programs are invoked.
- Filesystem races and output failures are reported. Stderr ordering in
  parallel traversal is nondeterministic. Blocking OS reads are checked for
  cancellation between operations, not interrupted in progress.

[MIT license](LICENSE).
