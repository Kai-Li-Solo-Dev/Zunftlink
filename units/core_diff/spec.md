# core_diff Specification

## Goal
Pure deterministic logical-FQN-keyed Suspect and Orphan Link diff engine for `speclink` (zero disk I/O, zero LLM, Python stdlib only). Guarantees that renamed or deleted links are never silently dropped.

## Requirements
1. **Orphan classification (`classify_orphan`)**:
   - Inputs: `old: dict`, `cur: dict | None`, `current_code_ids: list[str]`.
   - Compute `missing_codes = [cid for cid in old["code_ids"] if cid not in set(current_code_ids)]`, preserving order from `old["code_ids"]`.
   - If `cur is None` and `missing_codes` is non-empty → return `{"spec_id": old["spec_id"], "reason": "orphan_both", "missing_codes": missing_codes, "old_link": old}`.
   - Else if `cur is None` → return `{"spec_id": old["spec_id"], "reason": "orphan_spec", "missing_codes": [], "old_link": old}`.
   - Else if `missing_codes` is non-empty → return `{"spec_id": old["spec_id"], "reason": "orphan_code", "missing_codes": missing_codes, "old_link": old}`.
   - Else return `None`.
2. **Suspect classification (`classify_suspect`)**:
   - Inputs: `old: dict`, `cur: dict` (both ends exist).
   - Compute `spec_changed = cur["spec_hash"] != old["spec_hash"]` and `changed_codes = sorted([cid for cid, h in cur["code_hashes"].items() if old["code_hashes"].get(cid) != h])`.
   - If neither changed → return `None`.
   - Else pick `reason`: `"suspect_both"` if both changed, `"suspect_spec"` if only spec changed, `"suspect_code"` if only code changed.
   - Return `{"spec_id": old["spec_id"], "reason": reason, "changed_codes": changed_codes, "link": cur}`.
3. **Full link-map diff (`diff_link_maps`)**:
   - Inputs: `baseline_links: list[dict]`, `current_links: list[dict]`, `current_code_ids: list[str]`. Raise `ValueError` if any input is not a `list`.
   - Consider all baseline links with `status == "linked"`, keyed by `spec_id` (logical FQN, never line numbers).
   - For each baseline linked entry `old`, look up `cur` in `current_links` by `spec_id` (any status).
   - Check `classify_orphan` first (no silent orphans); if `None`, check `classify_suspect`; if `None`, add `old["spec_id"]` to `clean`.
   - Compute `added`: sorted `spec_id` list of current `"linked"` entries that were not `"linked"` in `baseline_links`.
   - Return `{"clean": sorted(clean), "suspects": sorted(suspects, key=lambda d: d["spec_id"]), "orphans": sorted(orphans, key=lambda d: d["spec_id"]), "added": added}`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Only Python standard library.
