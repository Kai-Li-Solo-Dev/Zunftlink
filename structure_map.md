# zunftlink Structure Map

> **One-line positioning**: Type-checker for Specs — deterministic, zero-LLM Spec ↔ Code drift checker.
> A fixed, fail-closed **Core** (proven-clean verdicts + coverage + evidence) surrounded by swappable **Adapters** (Scope, Readers, Linking, Identity, Guide) communicating through a language-neutral JSON contract.

## 0. Usage

- **Who:** developers (solo or teams) maintaining existing repositories whose specs are prose Markdown or config examples, plus their AI assistants. Downstream scripts and CI tools consume `zunftlink`'s JSON output; `zunftlink` is designed as a standalone tool serving developers and AI directly.
- **When / why:** after editing code or specs (locally, in pre-commit/CI, or before handing a change to an AI or human reviewer), to learn which spec↔code pairs may no longer agree — without reading the entire repository.
- **With what:** `zunftlink scan|check|guide|clear <repo>` on a checkout. Input is in-scope repo files (plus optional external JSON Adapters). Output is text for humans, JSON for tools/AI, and deterministic exit codes (`0` = all proven clean, `1` = any non-clean verdict, `2` = cannot run diff: no baseline, rule provenance mismatch, or leaked tool output).
- **Scale / bounds:** repos of 10–1,000+ spec and code files across any layout, writing style, or industry. Built-in readers cover Markdown, `.toml.example`, Python, Rust, and TOML; additional languages/formats plug in via built-in readers or the JSON Adapter contract.
- **What users & AI value (ranked):**
  1. Never told `clean` when it is not.
  2. Every finding is checkable: file, logical id, old/new hashes, old/new status, and the rule that decided it.
  3. Says plainly what it did not check or could not decide (coverage + `undecided`).
  4. Same input gives the same output (deterministic; own outputs excluded).
  5. Fast, zero-setup single binary.
- **Out of scope (owned by other tools or by people):**
  - environment-variable / deployment-config drift (a separate problem/tool)
  - deciding which side is right, or why it drifted (the human or their AI assistant)
  - general cross-tool review-report formatting or checking (`zunftlink` only emits its own clean, verifiable facts)
  - any LLM call inside `zunftlink`
  - guessing unknown doc styles or indirect/transitive semantic drift (unknown shapes are reported as `undecided` or `unlinked`, never guessed into `clean`)

## 1. Reference Structure

| Our need | Reference | What we adopt | What we omit |
|---|---|---|---|
| Language-agnostic skeleton & locations | **SCIP** (`scip.proto`) | Separate `range` (anchor) vs `enclosing_range` (paste slice); anchor `role` (`def`/`ref`); omit raw `text` from index | Full cross-package type inference |
| Bidirectional drift & incremental recheck | **Doorstop** (Traceability) | **Suspect Link**: normalized dual-end fingerprint `sha256(" ".join(text.split()))[:12]` (`spec_hash`, `target` fingerprints) | Forcing specs to be rewritten as YAML files |
| Stable identity & paired diagnostics | **SARIF 2.1.0** | Strict separation of `logicalLocation` (identity key, immune to line shifts) vs `physicalLocation` (coordinates); `relatedLocations` for 1-to-N code slices | Full SARIF v2.1 envelope in v1 (add as exporter later) |
| Fail-closed single-binary CLI + adapters | **ripgrep / ruff / pre-commit** | Fixed Rust Core + single static binary (also distributable via PyPI/`maturin`) + language-neutral JSON Adapter contract | C-binding build complexity where pure-Rust parsers exist |
| Zero-friction onboarding | **TypeScript / Ruff** | Day-0 run with zero edits; high-value unlinked rules emit short Top-5 Fix Guides for human or user's AI | Built-in LLM guessing |

## 2. Current Structure
- **v0.1.0 (Python prototype, 10 units, 129 functions, 1,737 unit tests)**: validated speed and Fix Guide filtering on `encode/httpx`, `BurntSushi/ripgrep`, and `PyO3/pyo3`.
- **v0.1.0 false-clean audit (Issue #8)** exposed three structural gaps where `core_diff` defaulted unmatched states to `clean`:
  - **Case B**: losing a `unique` symbol link (`linked` → `unlinked`, or partial target-set shrink) reported `clean`.
  - **Case C & D**: `file_ref` targets had no fingerprints, so deleting or modifying a referenced file reported `clean`.
  - **#7**: `.zunftlink.json` leaked into `all_files` on subsequent scans, causing non-deterministic `added` links.
- **Core prototype validation (v0.2 design)**: verified across 17/17 state-transition cases, 15/15 real filesystem mutations (including `chmod 000` unreadable files → `undecided`, mixed symbol + `file_ref` specs), 10,000-iteration property-based fuzzing (0 false cleans), 3 multi-language local repos (`zunft-precheck`, `tw-overtime`, `line-orders`) with 100% closed coverage accounting, and a 15-commit real Git history replay (0 false cleans; caught 14 real `lost` target-set changes).

## 3. Target Structure

Two-part architecture: a **Fixed Core** (Rust `zunftlink-core`, zero I/O, compiled into a single static binary) surrounded by **Swappable Adapters** (built-in pure-Rust adapters + open JSON Adapter socket for any language).

### A. Fixed Core Layer (immutable; adapters cannot weaken it)

The Core answers one question and nothing else:

> **Since the baseline, is each spec↔code link still provably the same, and if not, what exactly is known about it?**

1. **Total verdicts.** Every baseline `linked` entry gets exactly one `Verdict { spec_id, kind, reason, rule_id, detail_targets }` where `spec_id` is the spec `Part.id` (`logical.fqn`), `kind` is a closed 5-state enum (`Clean`, `Suspect`, `Orphan`, `Lost`, `Undecided`), and `reason` is a fixed machine-readable string:
   - `Clean` (`"proven_clean"`) — provably unchanged
   - `Suspect` (`"suspect_spec"` / `"suspect_target"` / `"suspect_both"`) — both ends exist and still link, at least one fingerprint changed
   - `Orphan` (`"orphan_spec"` / `"orphan_target"` / `"orphan_both"` / `"orphan_missing_ref"`) — one or both linked ends disappeared, or the spec carries unresolved `missing_refs`
   - `Lost` (`"status_changed:<old>-><new>"` / `"target_set_changed"`) — both ends still exist, but they no longer link to the exact same target set
   - `Undecided` (`"invalid_baseline_proof"` / `"missing_baseline_target_fingerprint"` / `"missing_current_fingerprint"` / `"unreadable_endpoint"`) — Core cannot prove `Clean` (e.g. unreadable file, missing fingerprint, unknown state)
2. **Clean is proven, never defaulted.** `clean` is emitted ONLY when: (a) neither endpoint is unreadable, (b) both ends exist, (c) status is still `linked`, (d) the target set is identical, (e) every target (symbol *and* referenced file via unified `TargetRecord`) has a valid 12-hex fingerprint, and (f) every fingerprint matches.
3. **Evidence on every non-clean verdict:** logical ids, old/new hashes, old/new status, missing/changed/unreadable targets, and the `rule_id` that decided it.
4. **Closed coverage accounting:** CLI output always reports `scanned_files`, `ignored_other_files`, `excluded_files` (with rule reason), `unreadable_files` (with error), `unlinked_specs`, and `undecided_links` (`scanned + ignored_other + excluded_non_dir + unreadable == total_walked`). Inside `core_rust`, `Coverage` only needs `{ scanned_files, unlinked_specs }` (sufficient for the own-output pre-gate); the CLI shell attaches the remaining accounting fields to the emitted report.
5. **Determinism & self-exclusion:** output depends only on in-scope repo files and config. `zunftlink`'s own outputs (`.zunftlink.json`) are never inputs; if leaked into `scanned_files`, Core refuses to diff (`exit 2`).
6. **Rule provenance:** baseline records `rule_provenance` (active modules/rule sets with versions). If it differs at `check`, Core refuses to diff (`exit 2`, `baseline_rule_provenance_mismatch`) instead of emitting bogus verdicts.
7. **Logical identity, never line numbers:** `Part.id` is strictly `logical.fqn` (structural parent first, then `#2`/`#3` ordinal on same-file collisions).

### B. Swappable Adapters & JSON Contract (around the Core)

All adapters communicate with the Core through a language-neutral JSON `Snapshot` contract (verified by `core_conformance.json`), allowing both built-in pure-Rust adapters and external adapters written in any language:

| Module | Decides | Built-in / External Rule Sets | May NOT |
|---|---|---|---|
| **Scope** | which files are inputs | default excludes, `.gitignore`, user `zunftlink.toml` | drop files silently (all exclusions appear in `coverage`) |
| **Readers** | how a file becomes `Part`s | Markdown (`pulldown-cmark`), `.toml.example`, Python (`ruff_python_parser`), Rust (`syn`), TOML (`toml`), plus external JSON readers | decide verdicts |
| **Linking** | which targets a spec part points to | `@link`, `qualified`, `colocated`, `unique`, `file_ref` (all targets emit unified `TargetRecord` with fingerprint) | read `.zunftlink.json` or omit target fingerprints silently |
| **Identity** | cross-scan part hints (follow-up) | by-path (default), by-content-hash → `moved?` candidate, explicit `@id` | turn an `orphan` into `clean` (`moved?` is only a labelled candidate) |
| **Guide** (satellite) | which unlinked rules to show first | normative, numeric-limit, Top-K candidate ranker | affect `check` verdicts |

### Non-negotiable Invariants
- **Single gate for `clean`**: only the Core's proven-clean gate can emit `clean`.
- **No fingerprint, no clean**: every target (symbol or file) uses unified `TargetRecord` (`target_id, uri, kind, fingerprint`); missing/invalid fingerprint always produces `undecided`. Every `LinkRecord` carries structured `spec_uri` and `missing_refs` (never string-split in Core; non-empty `missing_refs` can never be `clean`).
- **Unreadable ≠ Orphan**: I/O or permission errors on a linked endpoint produce `undecided (unreadable_endpoint)`, never `orphan`.
- **No line numbers in identity**: `Part.id` is strictly `logical.fqn`.
- **Whitespace immunity (within a block)**: `norm_hash` collapses whitespace inside a block.
- **Conformance-locked**: any Core implementation (Python, Rust, or Go) must pass 100% of `core_conformance.json` plus the 10,000-iteration proven-clean property fuzzer.

## 4. Implementation Roadmap & Units

### Target Rust + JSON Adapter Layout (v0.2+)
1. **`core_conformance.json`** (language-neutral golden test suite): 17 state-transition cases + Case B/C/D + unreadable endpoint + rule provenance mismatch + own-output leak.
2. **`zunftlink-core`** (Rust crate, zero I/O, zero deps beyond `serde`): `TargetRecord`, `LinkRecord`, `Coverage`, `Snapshot`, `Verdict`, `decide_link`, `core_check` — verified against `core_conformance.json` + property fuzzing.
3. **Built-in Adapters + CLI Shell** (Rust binary + optional external JSON adapter hook): Scope (`.gitignore` + `zunftlink.toml`), pure-Rust Readers (`md`, `py`, `rs`, `toml`), Linker (unified `TargetRecord` fingerprinting), Store (`.zunftlink.json` with `rule_provenance`), Guide satellite, and CLI (`scan`, `check`, `guide`, `clear`).

### Current v0.1.0 Python Units & v0.2 Rust Core Unit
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
11. core_rust (lang: rust | deps: none): Fail-closed Rust Core verdict engine and Snapshot contract in `rust_units/core_rust/` (closed 5-verdict set, 5 internal correctness gates, proven-clean gate, structured `spec_uri`/`TargetRecord.uri`, `missing_refs` partial-break guard, unreadable-endpoint undecided check, rule provenance & own-output gates; zero I/O, std only)
