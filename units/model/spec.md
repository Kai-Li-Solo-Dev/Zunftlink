# model Specification

## Goal
Shared pure data contract unit for `speclink` (zero I/O, zero LLM, Python stdlib only). Defines normalized content fingerprinting, deterministic line-number-free `logical.fqn` disambiguation, and strictly validated constructors for `Part`, `Link`, and `Packet` dicts.

## Requirements
1. **Constants & hash validation (`FINE_MAX_LINES`, `norm_hash`, `is_valid_hash`)**:
   - Export module constant `FINE_MAX_LINES = 80`.
   - `is_valid_hash(value: str) -> bool`: return `True` iff `value` is a `str` matching `^[0-9a-f]{12}$`.
   - `norm_hash(text: str) -> str`: raise `ValueError` if `text` is not `str`. Collapse all whitespace runs (`" ".join(text.split())`), encode as UTF-8, and return the first 12 lowercase hex characters of SHA-256. Pure whitespace/indentation/newline changes must produce the identical hash.
2. **Deterministic FQN disambiguation (`disambiguate_fqns`)**:
   - Input: `items: list[dict]` where each dict has a non-empty `str` key `"base_fqn"`.
   - Raise `ValueError` if `items` is not a `list`, any element is not a `dict`, `"base_fqn"` is missing/empty/non-`str`, or `"base_fqn"` contains `"#"` (disallowed to prevent collision with ordinal suffixes).
   - Never use line numbers.
   - If a `"base_fqn"` occurs once, keep it as-is. If it occurs multiple times in order, keep the first as `"base_fqn"` and suffix subsequent occurrences with `"#2"`, `"#3"`, etc. (e.g. `foo.rs::X<Display>::fmt`, `foo.rs::X<Display>::fmt#2`).
   - Return `{"fqns": list[str], "duplicates": dict[str, int]}` where `duplicates` maps only colliding `base_fqn` values to their total count (`> 1`) so CLI can emit warnings.
3. **Validated `Part` constructor (`make_part`)**:
   - Inputs: `side: str` (`"spec"` or `"code"`), `uri: str` (non-empty), `fqn: str` (non-empty), `kind: str` (non-empty), `start_line: int` (>= 1), `end_line: int` (>= `start_line`), `enclosing_start: int` (>= 1), `enclosing_end: int` (>= `enclosing_start`), `context_path: list[str]`, `anchors: dict`, `content_hash: str`, `section_role: str = "active"`, `file_role: str = "active_spec"`.
   - Strict type and value checks (raise `ValueError` on any violation):
     - All line-number parameters must be `int` and **not `bool`** (`isinstance(x, int) and not isinstance(x, bool)`), with `start_line >= 1`, `end_line >= start_line`, `enclosing_start >= 1`, `enclosing_end >= enclosing_start`.
     - `side` in `{"spec", "code"}`; `uri`, `fqn`, `kind` are non-empty `str`.
     - `section_role` in `{"active", "reference", "snapshot"}`.
     - `file_role` in `{"active_spec", "config_example", "active_code", "excluded"}`.
     - `context_path` is a `list` of `str`; `anchors` is a `dict`.
     - `content_hash` must pass `is_valid_hash` (`^[0-9a-f]{12}$`).
   - Compute `granularity`: `"fine"` if `(enclosing_end - enclosing_start + 1) <= FINE_MAX_LINES` else `"coarse"`.
   - Set `"id"` strictly to `f"{side}:{fqn}"` (never include line numbers).
   - Return normalized `Part` dict with keys: `id`, `side`, `file_role`, `section_role`, `granularity`, `physical` (`uri`, `range`, `enclosing_range`), `logical` (`fqn`, `kind`, `context_path`), `anchors`, `hash`.
4. **Validated `Link` constructor (`make_link`)**:
   - Inputs: `spec_id: str`, `spec_fqn: str`, `status: str`, `match_by: str | None`, `code_ids: list[str]`, `file_refs: list[str]`, `missing_files: list[str]`, `spec_hash: str`, `code_hashes: dict[str, str]`.
   - Strict checks (raise `ValueError` on any violation):
     - `spec_id` and `spec_fqn` are non-empty `str`.
     - `status` in `{"linked", "unlinked", "missing_ref", "non_binding:reference", "non_binding:snapshot", "non_binding:ignored"}`.
     - `match_by` in `{"@link", "qualified", "colocated", "unique", "file_ref", None}`.
     - `spec_hash` and every value in `code_hashes` must pass `is_valid_hash` (`^[0-9a-f]{12}$`).
     - Cross-field consistency:
       - If `status == "linked"`: must have at least one item in `code_ids` or `file_refs`, and `match_by` must not be `None`.
       - If `status != "linked"`: `code_ids` must be empty.
       - `set(code_hashes.keys()) == set(code_ids)` (exact key match).
   - Deduplicate and sort `code_ids`, `file_refs`, and `missing_files`; sort `code_hashes` by key.
   - Return normalized `Link` dict.
5. **Validated `Packet` constructor (`make_packet`)**:
   - Inputs: `spec_part: dict`, `spec_snippet: str`, `code_entries: list[tuple[dict, str]]`, `match_by: str | None`, `reason: str`.
   - Strict checks (raise `ValueError` on any violation):
     - `reason` in `{"suspect_spec", "suspect_code", "suspect_both", "orphan_code", "orphan_spec", "initial"}`.
     - `match_by` in `{"@link", "qualified", "colocated", "unique", "file_ref", None}`.
     - `spec_part` is a `dict` with non-empty `str` `"id"`, `dict` `"physical"`, `dict` `"logical"`; `spec_snippet` is `str`.
     - `code_entries` is a `list` where every element is a 2-element `tuple` or `list` `(code_part, snippet)` with `code_part` a `dict` having non-empty `str` `"id"`, `dict` `"physical"`, `dict` `"logical"`, and `snippet` a `str`.
   - Build `relatedLocations` as list of `{"id": ..., "physical": ..., "logical": ..., "snippet": ...}`, sorted deterministically by `"id"`.
   - Return SARIF-compatible `Packet` dict with keys: `spec_id`, `match_by`, `reason`, `location` (`physical`, `logical`, `snippet`), `relatedLocations`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Only Python standard library (`hashlib`, `re`).
- Accepted trade-off for `disambiguate_fqns`: ordinal suffixes (`#2`, `#3`) are a last resort only when parent trait or heading breadcrumb cannot separate two same-file items. Inserting a new same-name item above an existing one can shift ordinals and trigger a `suspect` warning; `duplicates` is returned so the CLI can warn users about ambiguous names.
