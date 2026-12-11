# core_rust Specification

## Goal
Fail-closed, deterministic Rust Core verdict engine for `zunftlink` (zero disk I/O, zero network, Rust `std` only).
Every baseline `"linked"` entry receives exactly one verdict from a closed 5-state enum (`Clean`, `Suspect`, `Orphan`, `Lost`, `Undecided`). `Clean` is emitted ONLY after passing all 5 internal correctness gates inside Core.

## Data Types (`型別.rs`, Rust `std` only, `#[derive(Debug, Clone, PartialEq, Eq)]`)
- `VerdictKind`: `Clean`, `Suspect`, `Orphan`, `Lost`, `Undecided`
- `Verdict`: `{ spec_id: String, kind: VerdictKind, reason: String, rule_id: String, detail_targets: Vec<String> }`
- `CoreError`: `OwnOutputLeaked(Vec<String>)`, `RuleProvenanceMismatch`
- `TargetRecord`: `{ target_id: String, uri: String, kind: String, fingerprint: Option<String> }` (`kind` is `"symbol"` or `"file"`; `uri` is structured repo-relative path, no string splitting in Core)
- `LinkRecord`: `{ spec_id: String, spec_uri: String, status: String, rule_id: Option<String>, spec_hash: Option<String>, targets: Vec<TargetRecord>, missing_refs: Vec<String> }`
- `Coverage`: `{ scanned_files: Vec<String>, unlinked_specs: usize }`
- `Snapshot`: `{ rule_provenance: String, links: Vec<LinkRecord>, present_targets: Vec<String>, unreadable_targets: Vec<String>, coverage: Coverage }`
- `Summary`: `{ clean: usize, suspect: usize, orphan: usize, lost: usize, undecided: usize, added: usize }`
- `CheckOutput`: `{ exit_code: i32, summary: Summary, added: Vec<String>, findings: Vec<Verdict> }`

## Requirements (EVERY function MUST stay <= 35 lines and <= 8 branches; wrap Rust params/return types in backticks in 設計.md)
1. **Primitives (`is_valid_fingerprint`, `is_own_output_path`)**:
   - `is_valid_fingerprint(fp: Option<&str>) -> bool`: `true` iff `fp` is `Some(s)` with `s.len() == 12` and every byte `b.is_ascii_hexdigit()`.
   - `is_own_output_path(path: &str) -> bool`: `path == ".zunftlink.json" || path.ends_with("/.zunftlink.json")`.
2. **Internal Core correctness gates (5 small pure functions + `decide_link`)**:
   - `check_baseline_proof(old: &LinkRecord) -> Option<Verdict>`:
     - If `old.status != "linked"` or `!is_valid_fingerprint(old.spec_hash.as_deref())` or `old.targets.is_empty()` or `!old.missing_refs.is_empty()` → `Some(Undecided, "invalid_baseline_proof", "core.v1.proof_check", vec![])`.
     - If any target in `old.targets` fails `is_valid_fingerprint(t.fingerprint.as_deref())` → `Some(Undecided, "missing_baseline_target_fingerprint", "core.v1.proof_check", vec![])`.
     - Else `None`.
   - `check_unreadable(old: &LinkRecord, unreadable_targets: &[String]) -> Option<Verdict>`:
     - `hits`: sorted unique `t.target_id` in `old.targets` where `t.target_id` or `t.uri` is in `unreadable_targets`.
     - If `old.spec_id` or `old.spec_uri` is in `unreadable_targets`, or `!hits.is_empty()` → `Some(Undecided, "unreadable_endpoint", "core.v1.readability", hits)`.
     - Else `None`.
   - `check_orphan(old: &LinkRecord, cur: Option<&LinkRecord>, present_targets: &[String]) -> Option<Verdict>`:
     - Compute `missing`: sorted unique `t.target_id` in `old.targets` not in `present_targets`.
     - Use a single `match` to select `Option<(&str, Vec<String>)>` (picking `("orphan_both", missing)`, `("orphan_spec", vec![])`, `("orphan_target", missing)`, or `("orphan_missing_ref", sorted_unique(&c.missing_refs))` when `cur` is `Some(c)` and `!c.missing_refs.is_empty()`), then map to `Verdict` ONCE (`Orphan`, `rule_id = "core.v1.existence"`) so the function stays <= 30 lines.
   - `check_continuity(old: &LinkRecord, cur: &LinkRecord) -> Option<Verdict>`:
     - If `cur.status != "linked"` → `Some(Lost, format!("status_changed:{}->{}", old.status, cur.status), "core.v1.link_continuity", vec![])`.
     - Compare sorted unique `target_id` sets of `old.targets` and `cur.targets`; if different → `Some(Lost, "target_set_changed", "core.v1.link_continuity", sorted_symmetric_diff)`.
     - Else `None`.
   - `check_fingerprints(old: &LinkRecord, cur: &LinkRecord) -> Verdict`:
     - Build one verdict cleanly (use a single `match` to select `(kind, reason, rule_id, detail_targets)` and construct `Verdict` ONCE so function stays <= 30 lines!).
     - If `!is_valid_fingerprint(cur.spec_hash.as_deref())` or any `cur.targets` fails `is_valid_fingerprint` → `(Undecided, "missing_current_fingerprint", "core.v1.proof_check", vec![])`.
     - `spec_changed = cur.spec_hash != old.spec_hash`; `changed` = sorted unique `target_id`s where `old` fingerprint != `cur` fingerprint.
     - `(spec_changed, !changed.is_empty())`: `(true, true)` → `(Suspect, "suspect_both", "core.v1.fingerprint", changed)`; `(true, false)` → `(Suspect, "suspect_spec", "core.v1.fingerprint", vec![])`; `(false, true)` → `(Suspect, "suspect_target", "core.v1.fingerprint", changed)`; `(false, false)` → `(Clean, "proven_clean", "core.v1.proven_clean", vec![])`.
   - `decide_link(old: &LinkRecord, cur: Option<&LinkRecord>, present_targets: &[String], unreadable_targets: &[String]) -> Verdict`:
     - Run `check_baseline_proof`, then `check_unreadable`, then `check_orphan`, then unwrap `cur` (`let Some(c) = cur else { ... }`), then `check_continuity`, then return `check_fingerprints(old, c)`.
3. **Full snapshot check (`compute_added`, `core_check`)**:
   - `compute_added(baseline_links: &[LinkRecord], current_links: &[LinkRecord]) -> Vec<String>`: sorted unique `spec_id`s in `current_links` with `status == "linked"` that were NOT `"linked"` in `baseline_links`.
   - `core_check(baseline: &Snapshot, current: &Snapshot) -> Result<CheckOutput, CoreError>`:
     - Pre-gate 1: sorted unique paths in `current.coverage.scanned_files` matching `is_own_output_path`; if non-empty → `Err(CoreError::OwnOutputLeaked(leaked))`.
     - Pre-gate 2: if `baseline.rule_provenance != current.rule_provenance` → `Err(CoreError::RuleProvenanceMismatch)`.
     - Evaluate `decide_link(old, cur_opt, &current.present_targets, &current.unreadable_targets)` for every `old` in `baseline.links` with `old.status == "linked"`.
     - Count each `VerdictKind` into `Summary`, collect non-`Clean` verdicts into `findings` sorted by `spec_id`, `added = compute_added(&baseline.links, &current.links)`, `summary.added = added.len()`, `exit_code = if findings.is_empty() { 0 } else { 1 }`.

## Scope & Boundaries
- Pure logic only: zero disk I/O, zero subprocess, zero network, zero external crates (`std` only).
- Must satisfy 100% of `core_conformance.json`.
