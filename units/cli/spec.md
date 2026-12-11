# Unit: cli

## Goal
Implement the thin CLI shell for `zunftlink` supporting `scan`, `check`, `guide`, and `clear`, wiring Layer 1 readers, Layer 2 core engines, and Layer 3 store without duplicating any core linking, diffing, or ranking logic.

## Requirements
1. **Repository Walker & Scanner (`collect_repo_files(root_dir, config)` and `scan_repo(root_dir)`)**:
   - `collect_repo_files(root_dir, config)`:
     - Walk `root_dir` deterministically (sorted directory and file names) skipping directories in `config["exclude_dirs"]`, files in `config["exclude_files"]` (case-insensitive basename match for `LICENSE*` / `CHANGELOG*` / `CONTRIBUTING*` / `SECURITY*` or exact basename match in `config["exclude_files"]`), and paths deeper than `config["max_depth"]` (relative path parts count `<= max_depth`).
     - Return `{"spec_files": list[str], "code_files": list[str], "all_files": list[str]}` of POSIX repo-relative paths (`/`-separated, sorted):
       - `spec_files`: files matching any glob in `config["spec_globs"]` (support `*.ext` root match and `dir/**/*.ext` recursive match via `PurePosixPath.match` / `fnmatch`).
       - `code_files`: `.py` files (excluding `test_*.py` and `*_test.py`), `.rs` files, and `pyproject.toml` / `Cargo.toml`.
       - `all_files`: every non-excluded file path encountered (for `linker.build_links` file-ref resolution).
   - `scan_repo(root_dir)`:
     - Load config via `store.load_config(root_dir)`, collect files, read each file UTF-8 (`errors="replace"`), dispatch:
       - `.md` → `readers_spec.parse_markdown(uri, text)`
       - `.toml.example` → `readers_spec.parse_toml_example(uri, text)`
       - `.py` → `reader_python.parse_python(uri, text)`
       - `.rs` → `reader_rust.parse_rust(uri, text)`
       - `pyproject.toml` / `Cargo.toml` → `reader_toml.parse_config_toml(uri, text)`
     - Build links via `linker.build_links(spec_parts, code_parts, all_files)`.
     - Return `{"spec_parts": spec_parts, "code_parts": code_parts, "links": links, "duplicates": duplicates, "files": files}`.

2. **Commands (`cmd_scan`, `cmd_check`, `cmd_guide`, `cmd_clear`)**:
   - `cmd_scan(root_dir)`:
     - Run `scan_repo(root_dir)` and save `{"version": 1, "links": links, "meta": {"spec_files": len(files["spec_files"]), "code_files": len(files["code_files"]), "spec_parts": len(spec_parts), "code_parts": len(code_parts), "duplicates": duplicates}}` via `store.save_store(root_dir, data)`.
     - Return `{"exit_code": 0, "output": summary_text, "store_path": path}` where `summary_text` reports file counts, part counts, linked/unlinked/non_binding counts, and any duplicate FQN warnings.
   - `cmd_check(root_dir, as_json=False)`:
     - Load baseline via `store.load_store(root_dir)`. If `None`, return `{"exit_code": 2, "output": "No baseline found (.zunftlink.json). Run `zunftlink scan` first.\n"}`.
     - Run `scan_repo(root_dir)`, diff via `core_diff.diff_link_maps(baseline["links"], current["links"], [p["id"] for p in current["code_parts"]])`.
     - Build Auto-Paste Packets for `diff["suspects"]` via `store.build_suspect_packets(root_dir, diff["suspects"], current["spec_parts"], current["code_parts"])`.
     - If `as_json`: format `{"clean": len(diff["clean"]), "added": len(diff["added"]), "suspects": packets, "orphans": diff["orphans"]}` as indented JSON.
     - Otherwise format a concise human-readable report listing clean/added/suspect/orphan counts, each `suspect` Packet (id, reason, spec slice + code slices), and each `orphan` (`spec_id`, `reason`, `missing_codes`).
     - `exit_code`: `0` if `not diff["suspects"] and not diff["orphans"]`, else `1`.
   - `cmd_guide(root_dir, file_filter=None, include_all=False, max_items=10)`:
     - Run `scan_repo(root_dir)`.
     - Filter `unlinked` links (`status == "unlinked"`); if `file_filter` is given, keep only spec parts whose `physical["uri"] == file_filter`.
     - For each unlinked spec part, read its snippet via `store.read_enclosing_slice(root_dir, spec_part)`, call `core_guide.classify_rule(spec_part, text, include_all=include_all)`.
     - If classified as kept (`res["keep"]` is True), call `core_guide.rank_candidates(text, spec_part["logical"]["context_path"], spec_part["physical"]["uri"], spec_part["anchors"].get("literals", []), current["code_parts"])` and build item dict `{"uri": ..., "start_line": ..., "end_line": ..., "context": ..., "reasons": res["reasons"], "text": text, "candidates": candidates}`.
     - Render via `core_guide.render_fix_guide(repo_name, total_unlinked, items, max_items=max_items)` and return `{"exit_code": 0, "output": rendered}`.
   - `cmd_clear(root_dir, spec_id=None)`:
     - Run `scan_repo(root_dir)`.
     - If `spec_id is None`: overwrite baseline with the full current scan (same as `cmd_scan`).
     - If `spec_id` is provided: load baseline (if missing, return exit_code 2), replace only the link matching `spec_id` with its current scanned link (or remove it if no longer present in current scan), save via `store.save_store`, and return `{"exit_code": 0, "output": ...}`.

3. **Argument Parser & Entrypoint (`parse_args(argv)` and `main(argv=None)`)**:
   - `parse_args(argv)` parses:
     - `scan [dir]` (default `"."`)
     - `check [dir] [--json]` (default `"."`)
     - `guide [dir] [--file URI] [--all] [--max N]` (default `"."`, `max=10`)
     - `clear [dir] [--id SPEC_ID]` (default `"."`)
   - `main(argv=None)` parses args, dispatches to the command function, ensures `sys.stdout` is configured for UTF-8 output (`if hasattr(sys.stdout, "reconfigure"): sys.stdout.reconfigure(encoding="utf-8", errors="replace")`) so non-UTF-8 consoles (e.g. Windows `cp1252`) can print CJK/Unicode output safely while remaining compatible with `io.StringIO` in tests, prints `res["output"]` (without extra blank newline), and returns `res["exit_code"]` (int).

## Scope
- Thin orchestration shell only — all parsing, linking, diffing, guide ranking/rendering, and storage MUST delegate to the imported units (`model`, `linker`, `core_diff`, `core_guide`, `readers_spec`, `reader_python`, `reader_rust`, `reader_toml`, `store`).
- Pure Python stdlib (`argparse`, `fnmatch`, `json`, `os`, `pathlib`, `sys`).
- Keep unit compact (<= 12 functions).
