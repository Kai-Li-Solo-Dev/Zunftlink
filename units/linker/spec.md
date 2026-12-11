# linker Specification

## Goal
Pure deterministic L0 spec-to-code linker and distinctive symbol gate for `speclink` (zero disk I/O, zero LLM, Python stdlib only). Depends on `model` for `make_link`.

## Requirements
1. **Distinctive symbol gate (`is_distinctive_symbol`)**:
   - Input: `sym: str`. Raise `ValueError` if not `str`.
   - Reject symbols with `len(sym) < 4` or `sym.lower()` in the generic stopword set (`build`, `check`, `run`, `main`, `init`, `review`, `test`, `load`, `save`, `read`, `write`, `get`, `set`, `add`, `del`, `list`, `show`, `say`, `over`, `git`, `details`, `workspace`, `metadata`, `structure`, `guard`, `status`, `config`, `mode`, `lang`, `url`, `model`, `port`, `path`, `name`, `type`, `value`, `data`, `text`, `line`, `file`, `dir`, `root`, `out`, `err`, `log`, `ruff`, `python`, `rust`).
   - Accept only if `sym` is `snake_case` (contains `_`), `CamelCase` (mixed uppercase and lowercase), or `UPPER_CONST` (all uppercase and `len(sym) >= 5`).
2. **L0 spec-to-code linking (`build_links`)**:
   - Inputs: `spec_parts: list[dict]`, `code_parts: list[dict]`, `all_files: list[str]`. Raise `ValueError` if any input is not a `list`.
   - Every `Part` is identified strictly by `part["id"]` (logical FQN, never line numbers).
   - Non-binding parts:
     - If `spec_part["anchors"].get("ignored")` is True → return Link via `make_link` with `status = "non_binding:ignored"`, `match_by = None`, empty `code_ids`/`file_refs`/`missing_files`/`code_hashes`.
     - Else if `spec_part["section_role"] != "active"` → return Link via `make_link` with `status = f"non_binding:{spec_part['section_role']}"`, `match_by = None`, empty targets.
   - Active link resolution priority (supports 1-to-N `code_ids`; records highest-priority matching strategy in `match_by` from `{"@link", "qualified", "colocated", "unique", "file_ref", None}`):
     - (a) `@link`: `anchors.get("explicit_links", [])` exact match against `code_part["logical"]["fqn"]`.
     - (b) `qualified`: `anchors.get("qualified", [])` (`"mod.sym"`) matching a code part whose `PurePosixPath(uri).stem == mod` and `sym in anchors["defs"]`.
     - (c) `colocated`: `anchors.get("symbols", [])` matching a code part whose `PurePosixPath(uri).stem` is mentioned in the same spec part's `paths` or `qualified` prefixes.
     - (d) `unique`: bare `sym` in `anchors.get("symbols", [])` where `is_distinctive_symbol(sym)` is True and total matching code parts in the repo `<= 3`.
     - (e) `file_ref`: `anchors.get("paths", [])` found in `all_files` (exact relative path or basename match).
   - Missing repo-relative file reference: for any path in `anchors.get("paths", [])` not found in `all_files` (neither exact nor basename), add to `missing_files` ONLY if it contains `"/"` and does NOT start with `"/"`, `"~"`, or `"path/to/"`. Bare filenames never trigger `missing_ref`.
   - Status decision:
     - If `code_ids` non-empty → `status = "linked"` (`match_by` = highest-priority code strategy that matched).
     - Else if `file_refs` non-empty → `status = "linked"`, `match_by = "file_ref"`.
     - Else if `missing_files` non-empty → `status = "missing_ref"`, `match_by = None`.
     - Else → `status = "unlinked"`, `match_by = None`.
   - Each output Link must be normalized via `make_link` (sorted `code_ids`, `file_refs`, `missing_files`, `code_hashes` keyed by `code_part["id"]`).

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Only Python standard library (`pathlib.PurePosixPath`) plus `model` (`make_link`).
