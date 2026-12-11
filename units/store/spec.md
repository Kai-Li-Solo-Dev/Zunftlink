# Unit: store

## Goal
Implement the persistent `.zunftlink.json` link-map store, optional `zunftlink.toml` config loader with universal defaults, and on-demand Auto-Paste slice reader for `zunftlink`.

## Requirements
1. **Config Loader (`load_config(root_dir)`)**:
   - Validate `root_dir` is a non-empty `str`; otherwise raise `ValueError("root_dir must be a non-empty str")`.
   - Return a dict with universal defaults:
     - `"spec_globs"`: `["*.md", "docs/**/*.md", "*.toml.example", "docs/**/*.toml.example"]`
     - `"exclude_dirs"`: `[".git", "node_modules", "target", "dist", "build", "__pycache__", ".venv", "venv", "tests", "test", "archive", "research", "examples", "benches"]`
     - `"exclude_files"`: `["LICENSE", "LICENSE.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md"]`
     - `"max_depth"`: `6`
   - If `<root_dir>/zunftlink.toml` exists, parse it with stdlib `tomllib`. Read optional keys from top-level or `[zunftlink]` table (if `[zunftlink]` table is a dict, prefer it; otherwise read top-level):
     - `"spec_globs"` (list of non-empty str): replaces default if present.
     - `"exclude_dirs"` (list of non-empty str): unioned with default `exclude_dirs`, deduplicated and sorted (so project-specific exclusions extend universal defaults without dropping `.git` etc.).
     - `"exclude_files"` (list of non-empty str): unioned with default `exclude_files`, deduplicated and sorted.
     - `"max_depth"` (int, not bool, `>= 1`): replaces default if present.
   - If `zunftlink.toml` has invalid TOML or invalid field types, raise `ValueError`.
   - Never hardcode personal or project-specific folder names.

2. **Persistent Store (`save_store(root_dir, data)` and `load_store(root_dir)`)**:
   - Store file path is `<root_dir>/.zunftlink.json`.
   - `save_store(root_dir, data)`:
     - Validate `root_dir` is a non-empty `str` (else `ValueError`), and `data` is a `dict` containing `"version"` (int, not bool), `"links"` (list of dicts), and `"meta"` (dict) (else `ValueError`).
     - Write deterministic UTF-8 JSON (`indent=2, sort_keys=True, ensure_ascii=False`) ending with a trailing newline to `<root_dir>/.zunftlink.json`.
     - Return the written file path string (`str`).
   - `load_store(root_dir)`:
     - Validate `root_dir` is a non-empty `str` (else `ValueError`).
     - If `<root_dir>/.zunftlink.json` does not exist, return `None`.
     - Parse JSON; if invalid JSON or root is not a `dict` missing `"links"` (list), raise `ValueError`.
     - Return the parsed `dict`.

3. **On-Demand Auto-Paste Slice Reader (`read_enclosing_slice(root_dir, part)` and `build_suspect_packets(root_dir, suspects, spec_parts, code_parts)`)**:
   - `read_enclosing_slice(root_dir, part)`:
     - Validate `root_dir` is a non-empty `str` and `part` is a `dict` with `physical` dict containing `"uri"` (non-empty str) and `"enclosing_range"` (`{"startLine": int, "endLine": int}` with `1 <= startLine <= endLine`); else raise `ValueError`.
     - Reject path traversal: resolved path of `<root_dir>/<uri>` must stay within resolved `<root_dir>` (else raise `ValueError("path escapes root_dir")`).
     - If the file does not exist, return `""`.
     - Read UTF-8 text (`errors="replace"`), split lines with `splitlines()`, slice 1-based inclusive `[startLine - 1 : endLine]`, and join with `"\n"`.
   - `build_suspect_packets(root_dir, suspects, spec_parts, code_parts)`:
     - Validate `root_dir` is a non-empty `str` and `suspects`, `spec_parts`, `code_parts` are `list`s (else `ValueError`).
     - Index `spec_parts` and `code_parts` by `part["id"]`.
     - For each suspect item (dict from `core_diff.diff_link_maps`, with `"spec_id"`, `"reason"`, `"link"`):
       - Look up `spec_part = spec_by_id.get(suspect["spec_id"])`; if missing, skip.
       - Read `spec_snippet = read_enclosing_slice(root_dir, spec_part)`.
       - For each `cid` in `suspect["link"]["code_ids"]`: look up `cpart = code_by_id.get(cid)`; if found, read `csnip = read_enclosing_slice(root_dir, cpart)` and add `(cpart, csnip)` to `code_entries`.
       - Build packet via `model.make_packet(spec_part, spec_snippet, code_entries, suspect["link"]["match_by"], suspect["reason"])`.
     - Return list of packets sorted by `packet["id"]`.

## Scope
- Pure Python stdlib (`json`, `os`, `pathlib`, `tomllib`) + `model` (`make_packet`).
- No LLM calls, no network I/O, no subprocesses.
- Keep unit small and clean (<= 10 functions). All file I/O in test cases uses `tmp_path` or deterministic pure helpers where appropriate; for Zunft JSON test cases that cannot pass `tmp_path` fixtures, keep I/O functions cleanly separable from pure parsing/normalization/validation helpers so pure logic is thoroughly unit-tested and I/O functions are tested with `/tmp/zunftlink_store_test_*` or safe temp paths.
