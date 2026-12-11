# zunftlink

**Type-checker for Specs** — a fast, deterministic, zero-LLM Spec ↔ Code drift checker for existing repositories.

Specs and code inevitably drift apart: code changes while the spec stays stale, symbols get renamed, or defaults silently shift. `zunftlink` scans your existing Markdown / config specs and Python / Rust / TOML code in milliseconds, maintains a persistent logical-FQN Link Map (`.zunftlink.json`), and flags exact `suspect` and `orphan` drifts — without forcing you to rewrite your specs or adopt a heavy agent framework.

## Why `zunftlink`?

- **Zero LLM in the core, zero runtime dependencies** — pure Python stdlib (Python ≥ 3.11), deterministic output, millisecond scans.
- **Immune to formatting & line shifts** — identity is keyed strictly by logical FQN (never line numbers), and hashes collapse whitespace (`norm_hash`).
- **No silent orphans** — renamed or deleted symbols/sections are explicitly flagged as `orphan_code` / `orphan_spec` / `orphan_both`.
- **Auto-Paste Packets** — `zunftlink check --json` emits paired spec + code slices only for `suspect` links, ready for humans or any AI assistant.
- **Day-0 onboarding with Fix Guides** — `zunftlink guide` surfaces only high-value unlinked rules with Top-5 candidate symbols so you (or your AI) can progressively add `<!-- @link: file::symbol -->` or `<!-- @ignore -->`.

## Installation

```bash
pip install zunftlink
```

Or install from source:

```bash
pip install -e .
```

## Quick Start

```bash
# 1. Build the baseline Link Map (.zunftlink.json)
zunftlink scan .

# 2. After editing code or specs, check for drift or orphans
#    Exit code: 0 = clean, 1 = suspect or orphan found, 2 = no baseline
zunftlink check .
zunftlink check . --json

# 3. Get a compact Fix Guide for high-value unlinked spec rules
zunftlink guide .
zunftlink guide . --file docs/limits.md --max 15
zunftlink guide . --all

# 4. Acknowledge a resolved drift (single spec or full baseline)
zunftlink clear . --id "spec:docs/limits.md::Limits"
zunftlink clear .
```

## Explicit Directives in Markdown Specs

- Link a prose rule explicitly to a code symbol:
  ```markdown
  <!-- @link: src/config.py::Limits -->
  Connection pool defaults to 100 max connections.
  ```
- Mark a policy / doc-only block as non-binding:
  ```markdown
  <!-- @ignore -->
  ```

## Optional Configuration (`zunftlink.toml`)

`zunftlink` works out of the box with universal defaults. To customize spec globs or extend exclusions, add a `zunftlink.toml` at your repo root:

```toml
[zunftlink]
spec_globs = ["*.md", "docs/**/*.md", "*.toml.example"]
exclude_dirs = ["vendor", "generated"]
exclude_files = ["NOTES.md"]
max_depth = 6
```

`exclude_dirs` and `exclude_files` extend the built-in universal exclusions (`.git`, `node_modules`, `target`, `dist`, `build`, `__pycache__`, `.venv`, `tests`, `LICENSE*`, `CHANGELOG*`, etc.).

## Architecture

3-layer architecture built around a shared `model` contract (inspired by SCIP, Doorstop Suspect Links, and SARIF 2.1.0):

1. **Shared Contract (`model.py`)** — `Part`, `Link`, `Packet` constructors/validators, `norm_hash`, deterministic ordinal `#2` FQN disambiguation.
2. **Layer 1 — Moveable Format Readers** (`readers_spec.py`, `reader_python.py`, `reader_rust.py`, `reader_toml.py`) — pure, zero-I/O adapters depending only on `model`.
3. **Layer 2 — Core Engines** (`linker.py`, `core_diff.py`, `core_guide.py`) — pure, zero-I/O, zero-LLM linking, diffing (`clean` / `suspect` / `orphan`), and Fix Guide ranking/rendering.
4. **Layer 3 — Thin I/O Shell** (`store.py`, `cli.py`) — `.zunftlink.json` persistence, `zunftlink.toml` loader, path-traversal-safe Auto-Paste slice reader, and CLI commands.

## Real-World Benchmarks

Measured on unmodified open-source repositories (Python 3.14, pure stdlib, 0 LLM):

| Repository | Files (Spec / Code) | Full Scan | Linked | High-Value Guide Items |
|---|---|---|---|---|
| `encode/httpx` | 25 / 24 | **400 ms** | 118 | 14 |
| `BurntSushi/ripgrep` | 20 / 94 | **820 ms** | 70 | 18 |
| `PyO3/pyo3` | 90 / 348 | **6.7 s** | 516 | 30 |

## Built with Zunft

All 10 product modules (129 functions, 1,737 unit tests) were engineered and verified through the [Zunft](https://github.com/Kai-Li-Solo-Dev/Zunft) fail-closed engineering harness (`KP1 → KP2 → KP2b → KP3 → KP4`).

## License

Apache-2.0
