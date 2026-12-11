# zunftlink Structure Map

> **One-line positioning**: Type-checker for Specs — deterministic, zero-LLM Spec ↔ Code drift checker.
> Full Format Scan (milliseconds, deterministic) builds a persistent Link Map (`clean` / `suspect` / `orphan`); Info Auto-Paste runs lazily only on `suspect` links; compact Fix Guides let humans or their own AI progressively bring prose specs into format.

## 1. Reference Structure

| Our need | Reference | What we adopt | What we omit |
|---|---|---|---|
| Language-agnostic skeleton & locations | **SCIP** (`scip.proto`) | Separate `range` (anchor) vs `enclosing_range` (paste slice); anchor `role` (`def`/`ref`); omit raw `text` from index | Full cross-package type inference |
| Bidirectional drift & incremental recheck | **Doorstop** (Traceability) | **Suspect Link**: normalized dual-end fingerprint `sha256(" ".join(text.split()))[:12]` (`spec_hash`, `code_hashes`) | Forcing specs to be rewritten as YAML files |
| Stable identity & paired diagnostics | **SARIF 2.1.0** | Strict separation of `logicalLocation` (identity key, immune to line shifts) vs `physicalLocation` (coordinates); `relatedLocations` for 1-to-N code slices | Full SARIF v2.1 envelope in v1 (add as exporter later) |
| Language-free core | **pre-commit / zunft-precheck** | Shared thin `model` contract; readers and core depend only on `model`, so each language reader is independently replaceable | — |
| Zero-friction onboarding | **TypeScript / Ruff** | Day-0 run with zero edits; high-value unlinked rules emit short Top-5 Fix Guides for human or user's AI | Built-in LLM guessing |

## 2. Current Structure
- Fresh project initialized; validated via throwaway prototype on 6 real repos (`tw-overtime`, `cpt/historian`, `harness`, `encode/httpx`, `BurntSushi/ripgrep`, `PyO3/pyo3`) and an end-to-end `httpx` Suspect Link closed-loop test.
- Prototype measurements:
  - **Speed**: 2–682 ms full Format Scan across 7–529 files (pure Python stdlib, 0 LLM).
  - **Fix Guide volume**: 0–16 high-value items even on 500-file stranger repos.
  - **Filter accuracy (20-sample audit of dropped `unlinked` blocks — 10 from `httpx`, 10 from `ripgrep`)**: 16/20 (80%) true non-rules (TOC links, tutorial intros, tips, troubleshooting prose); 4/20 (20%) qualitative `"by default"` / priority statements without numeric limits (e.g. `streaming by default`, `will not require valid UTF-8`). Known v1 precision-first trade-off; users can inspect all unlinked via `zunftlink guide --all`.
  - **Closed-loop finding**: `Part.id` MUST use `logical.fqn` only — never line numbers (`@L175`) — or inserting a blank line above shifts downstream symbols into false `suspect_code`.

## 3. Target Structure

Three-layer architecture built around a shared `model` contract:

1. **Shared Contract (`model`)**:
   - `Part`, `Link`, `Packet` normalized dict constructors/validators, `norm_hash` (whitespace-collapsed SHA-256[:12]), and deterministic `logical.fqn` disambiguation.
   - **Duplicate-name disambiguation (no line numbers)**:
     1. Disambiguate by structural parent first: Rust `impl Trait for Type` → `Type<Trait>::fn`; Markdown heading breadcrumb (stripped of `#` markers) → `Config > Options`.
     2. If still colliding in the same file (e.g. Python `@overload`, duplicate constants, identical sibling headings), append occurrence ordinal `#2`, `#3` (never line numbers).
2. **Layer 1 — Readers (Moveable Adapters, depend ONLY on `model`)**:
   - `readers_spec` (`md`, `toml.example`): extract `Part` with `logical.fqn`, `physical.{range, enclosing_range}`, `section_role` (`active`/`reference`/`snapshot` — evaluated on all non-H1 sub-headings `##`/`###`/`####`, never `# H1`), `anchors` (backticks, CLI `--flag` normalized to `snake_case`/`CamelCase`, repo-relative paths, `<!-- @link: ... -->`, `<!-- @ignore -->`), skipping fenced code blocks.
   - `reader_python` (`py`), `reader_rust` (`rs`), `reader_toml` (`pyproject.toml`/`Cargo.toml`): independent per-language Format Readers emitting uniform `code` Parts (OOP `Class.method`/attributes, Rust `impl`/trait disambiguation, inline test skip, same-file `duplicate_defs`).
3. **Layer 2 — Core Engines (Zero I/O, Zero LLM, depend ONLY on `model`)**:
   - `linker`: L0 linker (`@link` → `qualified` → `colocated` → `unique distinctive` → `file_ref`) and `is_distinctive_symbol`.
   - `core_diff`: `diff_link_maps` emitting three explicit states:
     - `clean`: both ends still exist and normalized hashes match.
     - `suspect` (`suspect_spec` / `suspect_code` / `suspect_both`): both ends exist, at least one hash changed.
     - `orphan` (`orphan_spec` / `orphan_code` / `orphan_both`): one or both linked ends disappeared (renamed or deleted) — **must never be silently dropped**.
   - `core_guide`: high-value unlinked rule detector (strip URLs before numeric-unit checks; strict normative patterns; `--all` mode) + context-weighted Top-K candidate ranker + compact Fix Guide renderer.
4. **Layer 3 — Store & CLI (Thin I/O Shell)**:
   - `store`: `.zunftlink.json` persistence, optional `zunftlink.toml` config (`spec_globs`, `exclude_dirs`), and on-demand Auto-Paste slice reader.
   - `cli`: `zunftlink scan` / `zunftlink check` (reports `suspect` Packets + `orphan` list) / `zunftlink guide [file] [--all]` / `zunftlink clear [spec_id]`.

### Non-negotiable Invariants
- **No line numbers in identity**: `Part.id` is strictly `logical.fqn` (with parent/ordinal disambiguation on collisions).
- **No silent orphans**: any previously linked `spec_id` or `code_id` missing from the current scan MUST be reported as `orphan` by `check`.
- **Whitespace immunity (within a block)**: pure formatting/indentation changes inside a block never trigger `suspect` (`norm_hash` collapses whitespace). Inserting blank lines or changing top-level list-item boundaries (`- `, `* `, `1. `) can split or merge Markdown blocks and shift `#N` ordinals under the same heading (accepted v1 boundary).
- **Generic short-word gate**: symbols with len < 4 or in the generic stopword set never bare-link without module qualification or file co-location.
- **Universal defaults + configurable exclusions**: default Spec Scope covers root specs + `docs/**` and excludes universal non-spec dirs/files (`.git`, `node_modules`, `target`, `dist`, `build`, `__pycache__`, `.venv`, `tests`, `test`, `archive`, `research`, `examples`, `benches`, `LICENSE*`, `CHANGELOG*`, `CONTRIBUTING*`, `SECURITY*`). Project-specific folders are configured via `zunftlink.toml`, never hardcoded.

## 4. Units
1. model (lang: python | deps: none): Pure Part/Link/Packet data contracts, whitespace-normalized fingerprint, and deterministic logical-FQN disambiguation without line numbers (zero I/O)
2. linker (lang: python | deps: model): Pure deterministic L0 spec-to-code linking and distinctive symbol gate (zero I/O)
3. core_diff (lang: python | deps: model): Pure deterministic logical-FQN-keyed Suspect and Orphan Link diffing (zero I/O)
4. core_guide (lang: python | deps: model): Pure deterministic high-value unlinked rule detection, context-weighted Top-K candidate ranking, and compact Fix Guide rendering (zero I/O)
5. readers_spec (lang: python | deps: model): Markdown and config-example Format Readers emitting uniform spec Parts (fenced code skip, H2/H3 non-binding, CLI flags, @link/@ignore)
6. reader_python (lang: python | deps: model): Python AST Format Reader emitting uniform code Parts (OOP methods/attributes, constants, duplicate defs)
7. reader_rust (lang: python | deps: model): Rust Format Reader emitting uniform code Parts (impl/trait disambiguation, inline test skip, duplicate defs)
8. reader_toml (lang: python | deps: model): Cargo/pyproject TOML Format Reader emitting uniform code Parts (quote-aware comment strip, duplicate defs)
9. store (lang: python | deps: model): Persistent .zunftlink.json store, optional zunftlink.toml config loader, and on-demand Auto-Paste slice reader
10. cli (lang: python | deps: model, linker, core_diff, core_guide, readers_spec, reader_python, reader_rust, reader_toml, store): Thin CLI shell implementing zunftlink scan, check (suspect Packets + orphans), guide, and clear
