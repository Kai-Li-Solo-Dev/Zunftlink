# Zunftlink

**Type-checker for Specs** — a fast, deterministic, zero-LLM Spec ↔ Code drift checker compiled into a single static Rust binary.

Specs and code inevitably drift apart: code changes while the spec stays stale, symbols get renamed, or defaults silently shift. `zunftlink` scans your existing Markdown / TOML specs and Python / Rust / TOML code in milliseconds, maintains a byte-deterministic logical-FQN Link Map (`.zunftlink.json`), and emits fail-closed verdicts (`Clean`, `Suspect`, `Orphan`, `Lost`, `Undecided`) — without forcing you to rewrite your specs or adopt an LLM in the check loop.

## Why Zunftlink?

- **Single static Rust binary, zero LLM in the core** — deterministic output, millisecond scans (`15 ms`–`285 ms` on real repositories).
- **Fail-closed `Clean` (proven, never defaulted)** — `core_verdict` emits `Clean` only when both ends exist, neither endpoint is unreadable, `missing_refs` and `unresolved_refs` are empty, target sets match, and every 12-hex fingerprint matches.
- **Closed file coverage** — every walked file lands in exactly one bucket (`scanned_files`, `ignored_other_files`, `excluded_files`, `unreadable_files`); broken symlinks, oversized files, and disguised binaries produce `Undecided`, never crashes or false `Orphan`s.
- **Immune to line shifts & editor noise** — identity is keyed strictly by logical FQN (never line numbers), and `norm_hash` performs line-normalized hashing (ignoring UTF-8 BOM, CRLF/LF differences, and trailing spaces/tabs per line, while preserving indentation and inline whitespace). *Boundary note*: built-in lightweight text readers do not parse full language ASTs, so trailing spaces inside multiline string literals are treated like ordinary trailing whitespace; plug in an external AST reader via `zunftlink.toml` if you need string-literal-level sensitivity.
- **Day-0 onboarding with Fix Guides** — `zunftlink guide` surfaces high-value unlinked rules (normative & numeric-limit, English + Chinese) with Top-K candidate symbols so you or your AI can progressively add `<!-- @link: file::symbol -->` or `<!-- @ignore -->`.

## Installation

### Prebuilt static binaries (recommended for AI sandboxes & CI — no Python or Rust required)

Download the archive for your platform from [GitHub Releases](https://github.com/Kai-Li-Solo-Dev/Zunftlink/releases) (`zunftlink-linux-x86_64-musl.tar.gz`, `zunftlink-macos-aarch64.tar.gz`, `zunftlink-windows-x86_64.zip`) and verify with `SHA256SUMS`:

```bash
curl -sLO https://github.com/Kai-Li-Solo-Dev/Zunftlink/releases/latest/download/zunftlink-linux-x86_64-musl.tar.gz
curl -sLO https://github.com/Kai-Li-Solo-Dev/Zunftlink/releases/latest/download/SHA256SUMS
sha256sum -c SHA256SUMS --ignore-missing
tar -xzf zunftlink-linux-x86_64-musl.tar.gz
./zunftlink --help
```

### PyPI (prebuilt binary wheels)

```bash
pip install zunftlink
```

### From source (Rust `cargo`)

```bash
cargo build --release
```

## Quick Start

```bash
# 1. Build the baseline Link Map (.zunftlink.json)
zunftlink scan .

# 2. After editing code or specs, check for drift or orphans
#    Exit code: 0 = all baseline linked specs proven clean (check counts.unlinked_specs / counts.added for uncovered items), 1 = non-clean verdict found, 2 = error / pre-gate block
zunftlink check .
zunftlink check . --json

# 3. Get a compact Fix Guide for high-value unlinked spec rules
zunftlink guide .
zunftlink guide . --max-items 15 --top-k 5
zunftlink guide . --all

# 4. Clear the baseline (.zunftlink.json)
zunftlink clear .
```

## Verdicts

Every linked spec receives exactly one fail-closed verdict from `core_verdict`:

| Verdict | Meaning | What to do |
|---|---|---|
| `Clean` | Both ends exist, zero missing/unresolved refs, and all 12-hex fingerprints match | Nothing — proven in sync |
| `Suspect` | Both ends still link, but code or spec content changed | Review and update the stale side, then re-`scan` |
| `Orphan` | A linked spec, target symbol/file, or referenced file disappeared | Fix the broken reference or remove the obsolete spec |
| `Lost` | Both ends still exist, but the link target set changed (e.g., symbol renamed) | Re-link or update the spec to match the new target |
| `Undecided` | Cannot prove `Clean` (unreadable/binary/oversized file, or ambiguous/case-mismatched ref) | Resolve ambiguity or mark non-binding prose with `<!-- @ignore -->` |

## First-Time Onboarding (Day-0 → `exit 0`)

On existing repositories, your first `zunftlink check .` may report `Undecided` on example paths or prose-only sections:

1. Run `zunftlink scan .` and inspect `zunftlink check . --json`.
2. Add repo-specific exclusions or placeholder prefixes under `[scope]` in `zunftlink.toml`, and add `<!-- @ignore -->` to purely descriptive sections.
3. Re-run `zunftlink scan .` to refresh the baseline — `zunftlink check .` now exits `0` until real drift occurs.

## Explicit Directives in Markdown Specs

- Link a prose rule explicitly to a code symbol or file:
  ```markdown
  <!-- @link: src/config.py::Limits -->
  Connection pool defaults to 100 max connections.
  ```
- Mark a policy / doc-only block as non-binding:
  ```markdown
  <!-- @ignore -->
  ```

## Optional Configuration (`zunftlink.toml`)

`zunftlink` works out of the box with universal build/VCS defaults (`.git`, `node_modules`, `target`, `dist`, `build`, `__pycache__`, `.venv`, `LICENSE*`, `CHANGELOG*`, and `.zunftlink.json` self-exclusion). Repo-specific exclusions live in `zunftlink.toml`:

```toml
[scope]
spec_globs = ["*.md", "docs/**/*.md", "*.toml.example"]
exclude_dirs = ["vendor", "generated"]
exclude_files = ["NOTES.md"]
placeholder_prefixes = ["example/"]
max_depth = 6
```

## Architecture (v0.2 Rust Core + Swappable Adapters)

Two-part architecture built from 7 cohesive Rust units (inspired by SCIP, Doorstop Suspect Links, and SARIF 2.1.0):

1. **Fixed Core (`rust_units/core_verdict/core_verdict.rs`)** — zero-I/O fail-closed verdict engine (`core_check`), 3 snapshot pre-gates (own-output leak, rule provenance, closed coverage accounting), and 5 per-link correctness gates.
2. **Scope Adapter (`rust_units/scope_rust/scope_rust.rs`)** — `.gitignore`-aware file ledger (`ignore` crate), `zunftlink.toml` loader, `rule_provenance` digest, and resilience guards.
3. **Readers Adapter (`rust_units/readers_rust/readers_rust.rs`)** — built-in pure-Rust readers (Markdown, TOML, Python, Rust) plus external stdin/stdout JSON reader socket.
4. **Path Resolver (`rust_units/path_resolver_rust/path_resolver_rust.rs`)** — O(1) pre-indexed `PathIndex` and closed 5-bucket `RefBuckets` classifier (`resolved`, `excluded`, `placeholder`, `unresolved`, `missing`).
5. **Deterministic Linker (`rust_units/linker_rust/linker_rust.rs`)** — 5-tier spec-to-code matching (`explicit`, `qualified`, `colocated`, `unique`, `file_ref`) and bidirectional `present_targets` / `uncovered_targets` accounting.
6. **Fix Guide (`rust_units/guide_rust/guide_rust.rs`)** — satellite bilingual rule detector, Top-K candidate ranker, and compact Markdown renderer (never affects `check` verdicts).
7. **Thin CLI & Store (`rust_units/cli_rust/cli_rust.rs`, `src/main.rs`)** — `scan`, `check`, `guide`, `clear`, byte-deterministic v2.0 `.zunftlink.json` Store, and `0`/`1`/`2` exit codes.

## Real-World Benchmarks (v0.2 Release Binary)

Measured across 10 real repositories (single static Rust binary, 0 LLM, 0 crashes, 0 pre-gate errors):

| Repository | Full Scan (v0.2 Rust) | Proven Clean | Undecided (Fail-Closed) | High-Value Guide Items |
|---|---:|---:|---:|---:|
| `zunftlink` | **15 ms** | 18 | 21 | 46 |
| `pallets/flask` | **15 ms** | 0 | 0 | 2 |
| `encode/httpx` | **26 ms** *(15.4x vs v0.1)* | 60 | 3 | 32 |
| `serde-rs/serde` | **32 ms** | 0 | 0 | 4 |
| `zunenv` | **32 ms** | 56 | 24 | 129 |
| `BurntSushi/ripgrep` | **57 ms** *(14.4x vs v0.1)* | 27 | 7 | 20 |
| `sharkdp/bat` | **66 ms** | 33 | 1 | 45 |
| `Zunft` | **285 ms** | 86 | 185 | 192 |
| `PyO3/pyo3` | **487 ms** *(13.8x vs v0.1)* | 215 | 12 | 57 |
| `fastapi/fastapi` *(15,168 multi-lang specs)* | **7,309 ms** | 3,489 | 625 | 1,097 |

## Built with Zunft

All 7 Rust units (105 functions total, every unit ≤ 20 functions, 0 simplicity exceptions) were engineered and verified through the [Zunft](https://github.com/Kai-Li-Solo-Dev/Zunft) fail-closed engineering harness (`KP1 → KP2 → KP2b local 12B cold audit → KP3 → KP4`).

## License

Apache-2.0
