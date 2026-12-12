# Zunftlink

English | [繁體中文](README.zh-TW.md)

**Type-checker for Specs** — a fast, deterministic, zero-LLM Spec ↔ Code drift checker in a single static Rust binary.

Scans Markdown / TOML specs and Python / Rust / TOML code in milliseconds, builds a logical-FQN Link Map (`.zunftlink.json`), and emits fail-closed verdicts — without rewriting your specs or putting an LLM in the check loop.

## Install

**Prebuilt static binary** (no Python or Rust required — ideal for CI & AI sandboxes; see [Releases](https://github.com/Kai-Li-Solo-Dev/Zunftlink/releases)):

```bash
curl -sLO https://github.com/Kai-Li-Solo-Dev/Zunftlink/releases/latest/download/zunftlink-linux-x86_64-musl.tar.gz
tar -xzf zunftlink-linux-x86_64-musl.tar.gz && ./zunftlink --help
```

**PyPI** (Linux / macOS / Windows wheels) or **Cargo**:

```bash
pip install zunftlink
# or: cargo build --release
```

## Quick Start

```bash
zunftlink scan .              # 1. Build baseline (.zunftlink.json)
zunftlink check . --json      # 2. Check drift (exit: 0 clean, 1 non-clean, 2 error)
zunftlink guide .             # 3. Surface high-value unlinked rules
zunftlink clear .             # 4. Remove baseline
```

> Exit `0` means all baseline linked specs are proven clean; inspect `counts.unlinked_specs` / `counts.added` for uncovered items.

## Verdicts

| Verdict | Meaning |
|---|---|
| `Clean` | Proven unchanged: both ends exist, zero missing/unresolved refs, all 12-hex `norm_hash` match |
| `Suspect` | Both ends still link, but code or spec content changed |
| `Orphan` | Linked spec, target, or referenced file disappeared |
| `Lost` | Both ends exist, but the link target set changed (e.g., symbol renamed) |
| `Undecided` | Cannot prove `Clean` (unreadable/binary/oversized file, or ambiguous/case-mismatched ref) |

## Config & Directives

Optional `zunftlink.toml` (defaults already exclude `.git`, `node_modules`, `target`, `dist`, `build`, `__pycache__`, `.venv`, `LICENSE*`, `CHANGELOG*`, `.zunftlink.json`):

```toml
[scope]
spec_globs = ["*.md", "docs/**/*.md", "*.toml.example"]
exclude_dirs = ["vendor", "generated"]
exclude_files = ["NOTES.md"]
placeholder_prefixes = ["example/"]
max_depth = 6
```

Markdown directives:
- `<!-- @link: src/config.py::Limits -->` — explicitly link a prose rule to a symbol or file
- `<!-- @ignore -->` — mark a doc-only section as non-binding

*Hash boundary*: `norm_hash` ignores UTF-8 BOM, CRLF/LF, and trailing spaces per line while preserving indentation and inline whitespace (built-in lightweight readers do not parse full language ASTs; plug in an external stdin/stdout JSON reader if AST-level string-literal sensitivity is needed).

## Benchmarks (v0.2 Release Binary)

Single static Rust binary, 0 LLM, 0 crashes across 10 tested repositories:

| Repository | Full Scan | Proven Clean | Undecided | Guide Items |
|---|---:|---:|---:|---:|
| `zunftlink` | **15 ms** | 18 | 21 | 46 |
| `pallets/flask` | **15 ms** | 0 | 0 | 2 |
| `encode/httpx` | **26 ms** *(15.4x vs v0.1)* | 60 | 3 | 32 |
| `BurntSushi/ripgrep` | **57 ms** *(14.4x vs v0.1)* | 27 | 7 | 20 |
| `sharkdp/bat` | **66 ms** | 33 | 1 | 45 |
| `PyO3/pyo3` | **487 ms** *(13.8x vs v0.1)* | 215 | 12 | 57 |
| `fastapi/fastapi` *(15,168 specs)* | **7,309 ms** | 3,489 | 625 | 1,097 |

## Architecture & License

7 pure-Rust units (≤ 20 functions each, 0 simplicity exceptions) built with [Zunft](https://github.com/Kai-Li-Solo-Dev/Zunft) — see [structure_map.md](structure_map.md).

Licensed under **Apache-2.0**.
