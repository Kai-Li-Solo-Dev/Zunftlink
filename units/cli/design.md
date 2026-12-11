# cli — design

Thin orchestration shell. Every call into another unit MUST be written module-qualified (`store.save_store(...)`, `linker.build_links(...)`, `core_guide.render_fix_guide(...)`, …) so tests can monkeypatch module attributes. No linking, diffing, ranking or rendering logic is re-implemented here.

Shared shapes (from built upstream units):
- Part (`model.make_part`): `{"id": str, "logical": {"fqn": str, "context_path": list[str]}, "physical": {"uri": str, "range": {"start": int, "end": int}, "enclosing_range": {"start": int, "end": int}}, "anchors": dict, ...}`
- Link (`model.make_link`): `{"spec_id": str, "status": str, ...}` where `status` is `"linked"`, `"unlinked"`, or `"non_binding:*"`.
- Diff (`core_diff.diff_link_maps`): `{"clean": list[str], "suspects": list[dict], "orphans": list[dict], "added": list[str]}` (the built `core_diff` unit returns `"added"` for newly linked specs alongside the three baseline states `clean`/`suspect`/`orphan`).
- `config` (`store.load_config`): `{"exclude_dirs": list[str], "exclude_files": list[str], "max_depth": int, "spec_globs": list[str]}`
- `duplicates`: a dict merged from the reader results, keyed by FQN.

Path format: every path is a POSIX repo-relative string such as `src/app.py`. There is no conversion between formats anywhere. `collect_repo_files` produces these strings, and they are used unchanged as `uri` for the readers, as `all_files` for the linker, and in the outputs.

Optional modules: `reader_python`, `reader_rust`, `reader_toml` and `store` are imported inside `try/except ModuleNotFoundError`. When a module is missing, the name is bound to an empty `types.ModuleType` placeholder, so the unit still loads and tests can monkeypatch attributes on it (`store.save_store`, `reader_python.parse_python`, …). The functions below always resolve these attributes at call time.

### is_excluded_file
- 拿到：rel: str, config: dict
- 交出：bool
- 要做的事：p = PurePosixPath(rel); name = p.name; return the single boolean expression `len(p.parts) > config["max_depth"] or name.lower().startswith(EXCLUDE_PREFIXES) or name in config["exclude_files"]` (no if/elif chain; the case-insensitive prefix match uses the EXCLUDE_PREFIXES tuple with str.startswith; the exact-basename match uses `in`).
- 例子：("LICENSE-MIT", {"max_depth": 6, "exclude_files": []}) -> True; ("docs/Changelog.md", same) -> True; ("NOTES.txt", {"max_depth": 6, "exclude_files": ["NOTES.txt"]}) -> True; ("a/b/c/d.md", {"max_depth": 3, "exclude_files": []}) -> True; ("a/b/c.md", {"max_depth": 3, "exclude_files": []}) -> False; ("src/app.py", {"max_depth": 6, "exclude_files": []}) -> False

### file_kind
- 拿到：rel: str, config: dict
- 交出：str — exactly one of "spec_files" / "code_files" / "other_files"
- 要做的事：name = PurePosixPath(rel).name; globs = config["spec_globs"] + [g.replace("**/", "") for g in config["spec_globs"]] (this expands each `dir/**/*.ext` so that direct children of `dir` also match); if any(fnmatch.fnmatchcase(rel, g) for g in globs): return "spec_files" (fnmatchcase `*` also crosses `/`, so `*.ext` matches at the root and at any depth); if CODE_FILE_RE.fullmatch(name): return "code_files" (the regex already excludes test_*.py and *_test.py and includes .rs, pyproject.toml, Cargo.toml); otherwise return "other_files". Use two any()/regex checks, not if/elif suffix chains.
- 例子：("README.md", {"spec_globs": ["*.md"]}) -> "spec_files"; ("docs/guide/a.md", {"spec_globs": ["docs/**/*.md"]}) -> "spec_files"; ("docs/a.md", {"spec_globs": ["docs/**/*.md"]}) -> "spec_files"; ("config.toml.example", {"spec_globs": ["*.toml.example"]}) -> "spec_files"; ("src/app.py", {"spec_globs": ["*.md"]}) -> "code_files"; ("tests/test_app.py", {"spec_globs": ["*.md"]}) -> "other_files"; ("src/app_test.py", {"spec_globs": []}) -> "other_files"; ("src/lib.rs", {"spec_globs": []}) -> "code_files"; ("Cargo.toml", {"spec_globs": []}) -> "code_files"; ("setup.cfg", {"spec_globs": []}) -> "other_files"

### collect_repo_files
- 拿到：root_dir: str, config: dict
- 交出：dict {"spec_files": list[str], "code_files": list[str], "all_files": list[str]} — each list contains sorted POSIX repo-relative paths
- 要做的事：buckets = {"spec_files": [], "code_files": [], "other_files": [], "all_files": []}; for cur, dirs, files in os.walk(root_dir): set `dirs[:] = sorted(set(dirs) - set(config["exclude_dirs"]))` (set difference, so there is no comprehension and the walk is deterministic and pruned); rel_dir = PurePosixPath(os.path.relpath(cur, root_dir)); for name in sorted(files): rel = (rel_dir / name).as_posix() (a "." rel_dir collapses to the bare name); if is_excluded_file(rel, config): continue; append rel to buckets["all_files"]; append rel to buckets[file_kind(rel, config)]; after the walk, return {"spec_files": sorted(buckets["spec_files"]), "code_files": sorted(buckets["code_files"]), "all_files": sorted(buckets["all_files"])} (other_files is dropped). Call is_excluded_file and file_kind; do not re-implement them.
- 例子：Tree {README.md, LICENSE, src/app.py, tests/test_app.py, .git/HEAD} with config {"exclude_dirs": [".git"], "exclude_files": [], "max_depth": 6, "spec_globs": ["*.md"]} -> {"spec_files": ["README.md"], "code_files": ["src/app.py"], "all_files": ["README.md", "src/app.py", "tests/test_app.py"]}; an empty directory -> {"spec_files": [], "code_files": [], "all_files": []}

### parse_file
- 拿到：uri: str, text: str
- 交出：dict {"side": "spec" | "code" | "none", "parts": list[dict], "duplicates": dict}
- 要做的事：name = PurePosixPath(uri).name; if name.endswith(".toml.example"): key = ".toml.example"; elif name in CODE_BASENAMES: key = "config.toml"; else key = PurePosixPath(uri).suffix; entry = PARSER_TABLE.get(key) (a lookup dict, not an if-chain per parser); if entry is None: return {"side": "none", "parts": [], "duplicates": {}}; side, mod_name, fn_name = entry; res = getattr(PARSER_MODULES[mod_name], fn_name)(uri, text); if isinstance(res, dict): return {"side": side, "parts": res.get("parts", []), "duplicates": res.get("duplicates") or {}}; otherwise (a list of parts) return {"side": side, "parts": res, "duplicates": {}}.
- 例子：("README.md", "# T\n") -> {"side": "spec", "parts": readers_spec.parse_markdown("README.md", "# T\n"), "duplicates": {}}; ("cfg.toml.example", "a = 1\n") -> side "spec" using readers_spec.parse_toml_example; ("Cargo.toml", "[package]\n") with parse_config_toml returning {"parts": [P], "duplicates": {"Cargo.toml::x": 2}} -> {"side": "code", "parts": [P], "duplicates": {"Cargo.toml::x": 2}}; ("src/a.py", "x=1\n") -> side "code" via reader_python.parse_python; ("src/lib.rs", "") -> side "code" via reader_rust.parse_rust; ("notes.txt", "hi") -> {"side": "none", "parts": [], "duplicates": {}}; a parser returning {"parts": [], "duplicates": None} -> duplicates {}

### scan_repo
- 拿到：root_dir: str
- 交出：dict {"spec_parts": list, "code_parts": list, "links": list, "duplicates": dict, "files": dict}
- 要做的事：config = store.load_config(root_dir); files = collect_repo_files(root_dir, config); spec_parts, code_parts, duplicates = [], [], {}; buckets = {"spec": spec_parts, "code": code_parts, "none": []} (a lookup dict instead of an if on side); for uri in files["spec_files"] + files["code_files"]: open os.path.join(root_dir, uri) with encoding="utf-8", errors="replace" and read text; res = parse_file(uri, text); buckets[res["side"]].extend(res["parts"]); duplicates.update(res["duplicates"]); links = linker.build_links(spec_parts, code_parts, files["all_files"]); return {"spec_parts": spec_parts, "code_parts": code_parts, "links": links, "duplicates": duplicates, "files": files}.
- 例子：Repo with README.md (1 spec part S) and src/app.py (1 code part C) -> {"spec_parts": [S], "code_parts": [C], "links": linker.build_links([S], [C], ["README.md", "src/app.py"]), "duplicates": {}, "files": {...}}; an empty repo -> spec_parts [], code_parts [], links linker.build_links([], [], []), duplicates {}

### cmd_scan
- 拿到：root_dir: str
- 交出：dict {"exit_code": 0, "output": str, "store_path": <value returned by store.save_store>}
- 要做的事：`current = scan_repo(root_dir)`; `files = current["files"]`; `links = current["links"]`; `meta = {"spec_files": len(files["spec_files"]), "code_files": len(files["code_files"]), "spec_parts": len(current["spec_parts"]), "code_parts": len(current["code_parts"]), "duplicates": current["duplicates"]}`; `path = store.save_store(root_dir, {"version": 1, "links": links, "meta": meta})`; `statuses = [l["status"] for l in links]`; `linked = statuses.count("linked")`; `unlinked = statuses.count("unlinked")`; `non_binding = len(links) - linked - unlinked`; `lines = [f"Scanned {meta['spec_files']} spec files, {meta['code_files']} code files", f"Parts: {meta['spec_parts']} spec, {meta['code_parts']} code", f"Links: {linked} linked, {unlinked} unlinked, {non_binding} non_binding"] + [f"WARNING duplicate fqn: {k}" for k in sorted(current["duplicates"])] + [f"Baseline saved: {path}"]`; return `{"exit_code": 0, "output": "\n".join(lines) + "\n", "store_path": path}`.
- 例子：Scan with 1 spec file, 2 code files, 3 spec parts, 4 code parts, link statuses ["linked", "unlinked", "non_binding"], duplicates {"src/a.py::f": 2}, save_store returning "/r/.zunftlink.json" -> output "Scanned 1 spec files, 2 code files\nParts: 3 spec, 4 code\nLinks: 1 linked, 1 unlinked, 1 non_binding\nWARNING duplicate fqn: src/a.py::f\nBaseline saved: /r/.zunftlink.json\n", exit_code 0, store_path "/r/.zunftlink.json"; empty repo -> "Scanned 0 spec files, 0 code files\nParts: 0 spec, 0 code\nLinks: 0 linked, 0 unlinked, 0 non_binding\nBaseline saved: <path>\n"

### format_check_text
- 拿到：diff: dict, packets: list[dict]
- 交出：str
- 要做的事：lines = [f"clean={len(diff['clean'])} added={len(diff['added'])} suspect={len(diff['suspects'])} orphan={len(diff['orphans'])}"]; for packet in packets: append f"[suspect] {packet.get('spec_id', packet.get('id', ''))} reason={packet.get('reason', '')}" and then json.dumps(packet, indent=2, ensure_ascii=False, sort_keys=True) (this carries the spec slice and the code slices); for orphan in diff["orphans"]: append f"[orphan] {orphan['spec_id']} reason={orphan['reason']} missing={', '.join(orphan.get('missing_codes', []))}"; return "\n".join(lines) + "\n".
- 例子：({"clean": ["a"], "added": [], "suspects": [], "orphans": []}, []) -> "clean=1 added=0 suspect=0 orphan=0\n"; ({"clean": [], "added": [], "suspects": [{"spec_id": "R::A"}], "orphans": [{"spec_id": "R::B", "reason": "orphan_code", "missing_codes": ["src/a.py::f", "src/a.py::g"]}]}, [{"id": "R::A", "reason": "suspect_code"}]) -> "clean=0 added=0 suspect=1 orphan=1\n[suspect] R::A reason=suspect_code\n{\n  \"id\": \"R::A\",\n  \"reason\": \"suspect_code\"\n}\n[orphan] R::B reason=orphan_code missing=src/a.py::f, src/a.py::g\n"; an orphan without missing_codes -> "... missing=\n"

### cmd_check
- 拿到：root_dir: str, as_json: bool = False
- 交出：dict {"exit_code": int, "output": str}
- 要做的事：baseline = store.load_store(root_dir); if baseline is None: return {"exit_code": 2, "output": NO_BASELINE_MSG} (and do not scan); current = scan_repo(root_dir); diff = core_diff.diff_link_maps(baseline["links"], current["links"], [p["id"] for p in current["code_parts"]]); packets = store.build_suspect_packets(root_dir, diff["suspects"], current["spec_parts"], current["code_parts"]); if as_json: output = json.dumps({"clean": len(diff["clean"]), "added": len(diff["added"]), "suspects": packets, "orphans": diff["orphans"]}, indent=2, ensure_ascii=False) + "\n"; else output = format_check_text(diff, packets) (call the sibling; do not re-format inline); exit_code = int(bool(diff["suspects"] or diff["orphans"])) (0 only when there are no suspects and no orphans, otherwise 1); return {"exit_code": exit_code, "output": output}.
- 例子：load_store -> None -> {"exit_code": 2, "output": "No baseline found (.zunftlink.json). Run `zunftlink scan` first.\n"}; diff {"clean": ["a"], "added": [], "suspects": [], "orphans": []} with as_json=False -> {"exit_code": 0, "output": "clean=1 added=0 suspect=0 orphan=0\n"}; same diff with as_json=True -> {"exit_code": 0, "output": "{\n  \"clean\": 1,\n  \"added\": 0,\n  \"suspects\": [],\n  \"orphans\": []\n}\n"}; a diff with one orphan -> exit_code 1

### unlinked_spec_parts
- 拿到：links: list[dict], spec_parts: list[dict], file_filter: str | None
- 交出：list[dict] — spec parts in spec_parts order
- 要做的事：ids = {l["spec_id"] for l in links if l["status"] == "unlinked"}; return [p for p in spec_parts if p["id"] in ids and file_filter in (None, p["physical"]["uri"])] (the tuple-membership test keeps every uri when file_filter is None, and otherwise only parts with physical["uri"] == file_filter).
- 例子：links [{"spec_id": "a", "status": "unlinked"}, {"spec_id": "b", "status": "linked"}], parts [A(id "a", uri "README.md"), B(id "b", uri "README.md")], None -> [A]; same with file_filter "docs/x.md" -> []; same with file_filter "README.md" -> [A]; links [] -> []

### guide_item
- 拿到：root_dir: str, spec_part: dict, include_all: bool, code_parts: list[dict]
- 交出：dict | None
- 要做的事：text = store.read_enclosing_slice(root_dir, spec_part); reasons = core_guide.classify_rule(spec_part, text, include_all=include_all) (returns a list[str] of reasons, empty when dropped); if not reasons: return None; physical = spec_part["physical"]; rng = physical["range"]; context = " > ".join(spec_part["logical"]["context_path"]); flat_codes = list(map(lambda p: {"fqn": p["logical"]["fqn"], "uri": p["physical"]["uri"], "line": p["physical"]["range"]["start"], "literals": p["anchors"].get("literals", [])}, code_parts)); candidates = core_guide.rank_candidates(text, context, physical["uri"], spec_part["anchors"].get("literals", []), flat_codes); return {"uri": physical["uri"], "start_line": rng["start"], "end_line": rng["end"], "context": context, "reasons": reasons, "text": text, "candidates": candidates}.
- 例子：nonexistent file (text == "") with include_all=False -> None; part {physical: {uri: "README.md", range: {start: 3, end: 5}, enclosing_range: {start: 3, end: 5}}, logical: {context_path: ["Config", "Limits"]}, anchors: {literals: []}} with text "Must be <= 10 MB." -> {"uri": "README.md", "start_line": 3, "end_line": 5, "context": "Config > Limits", "reasons": ["normative", "numeric_limit"], "text": "Must be <= 10 MB.", "candidates": core_guide.rank_candidates("Must be <= 10 MB.", "Config > Limits", "README.md", [], code_parts)}

### cmd_guide
- 拿到：root_dir: str, file_filter: str | None = None, include_all: bool = False, max_items: int = 10
- 交出：dict {"exit_code": 0, "output": str}
- 要做的事：current = scan_repo(root_dir); parts = unlinked_spec_parts(current["links"], current["spec_parts"], file_filter); items = []; for part in parts: item = guide_item(root_dir, part, include_all, current["code_parts"]); if item is not None: items.append(item); repo_name = os.path.basename(os.path.abspath(root_dir)); rendered = core_guide.render_fix_guide(repo_name, len(parts), items, max_items=max_items) (total_unlinked = len(parts), counted after the file filter); return {"exit_code": 0, "output": rendered}.
- 例子：No unlinked links -> {"exit_code": 0, "output": core_guide.render_fix_guide(<basename>, 0, [], max_items=10)}; 2 unlinked parts of which only 1 is kept, max_items=3 -> render_fix_guide(<basename>, 2, [item], max_items=3); file_filter=None keeps every uri

### replace_link
- 拿到：links: list[dict], spec_id: str, cur: dict | None
- 交出：list[dict] (a new list of Link dicts; each keeps its keys, including "spec_id" and "status", unchanged; the input is not mutated)
- 要做的事：ids = [l["spec_id"] for l in links]; if spec_id not in ids: return links + ([cur] if cur is not None else []); out = list(links); idx = ids.index(spec_id); if cur is None: out.pop(idx); else: out[idx] = cur (the position is preserved, and the replacement's "status" is taken from cur as-is); return out. Only "spec_id" is read; "status" and all other keys are copied through without inspection.
- 例子：([{"spec_id": "a", "status": "linked"}, {"spec_id": "b", "status": "unlinked"}], "a", {"spec_id": "a", "status": "unlinked"}) -> [{"spec_id": "a", "status": "unlinked"}, {"spec_id": "b", "status": "unlinked"}]; ([{"spec_id": "a", "status": "linked"}, {"spec_id": "b", "status": "linked"}], "a", None) -> [{"spec_id": "b", "status": "linked"}]; ([{"spec_id": "b", "status": "linked"}], "a", {"spec_id": "a", "status": "non_binding"}) -> [{"spec_id": "b", "status": "linked"}, {"spec_id": "a", "status": "non_binding"}]; ([], "a", None) -> []

### cmd_clear
- 拿到：root_dir: str, spec_id: str | None = None
- 交出：dict — the cmd_scan result when spec_id is None, otherwise {"exit_code": int, "output": str}
- 要做的事：if spec_id is None: return cmd_scan(root_dir) (this rescans and overwrites the whole baseline; do not re-implement it); current = scan_repo(root_dir); baseline = store.load_store(root_dir); if baseline is None: return {"exit_code": 2, "output": NO_BASELINE_MSG}; cur = next((l for l in current["links"] if l["spec_id"] == spec_id), None); data = dict(baseline); data["links"] = replace_link(baseline["links"], spec_id, cur) (call the sibling); path = store.save_store(root_dir, data); action = "removed" if cur is None else "updated"; return {"exit_code": 0, "output": f"Cleared {spec_id}: {action}\nBaseline saved: {path}\n"}.
- 例子：(root, None) -> cmd_scan(root); (root, "README.md::A") with load_store -> None -> {"exit_code": 2, "output": "No baseline found (.zunftlink.json). Run `zunftlink scan` first.\n"}; the id is present in the current scan and save_store returns "/r/.zunftlink.json" -> {"exit_code": 0, "output": "Cleared README.md::A: updated\nBaseline saved: /r/.zunftlink.json\n"}; the id is absent from the current scan -> "Cleared README.md::A: removed\nBaseline saved: /r/.zunftlink.json\n"

### parse_args
- 拿到：argv: list[str] | None
- 交出：dict (keys depend on subcommand: `"command"`, `"dir"`, and subcommand flags `"json"`, `"file"`, `"all"`, `"max"`, `"id"`)
- 要做的事：parser = argparse.ArgumentParser(prog="zunftlink"); sub = parser.add_subparsers(dest="command", required=True); scan: add_argument("dir", nargs="?", default="."); check: "dir" (nargs="?", default="."), "--json" (action="store_true", dest="json"); guide: "dir" (nargs="?", default="."), "--file" (dest="file", default=None), "--all" (action="store_true", dest="all"), "--max" (type=int, default=10, dest="max"); clear: "dir" (nargs="?", default="."), "--id" (dest="id", default=None); return vars(parser.parse_args(argv)). Use no branches.
- 例子：["scan"] -> {"command": "scan", "dir": "."}; ["check", "repo", "--json"] -> {"command": "check", "dir": "repo", "json": True}; ["check"] -> {"command": "check", "dir": ".", "json": False}; ["guide", "--file", "README.md", "--all", "--max", "3"] -> {"command": "guide", "dir": ".", "file": "README.md", "all": True, "max": 3}; ["guide"] -> {"command": "guide", "dir": ".", "file": None, "all": False, "max": 10}; ["clear", "r", "--id", "README.md::A"] -> {"command": "clear", "dir": "r", "id": "README.md::A"}; ["clear"] -> {"command": "clear", "dir": ".", "id": None}

### main
- 拿到：argv: list[str] | None = None
- 交出：int
- 要做的事：args = parse_args(argv); if args["command"] == "scan": res = cmd_scan(args["dir"]); elif args["command"] == "check": res = cmd_check(args["dir"], as_json=args["json"]); elif args["command"] == "guide": res = cmd_guide(args["dir"], file_filter=args["file"], include_all=args["all"], max_items=args["max"]); else ("clear"): res = cmd_clear(args["dir"], spec_id=args["id"]); print(res["output"], end="") (the output already ends with "\n", so no extra blank line is printed); return int(res["exit_code"]).
- 例子：["check", "r"] where cmd_check returns {"exit_code": 2, "output": NO_BASELINE_MSG} -> prints that message exactly and returns 2; ["scan", "r"] -> prints the cmd_scan output and returns 0; ["clear", "r", "--id", "X"] -> calls cmd_clear("r", spec_id="X"); None -> uses sys.argv[1:]

## Notes
- Upstream deviation 1: the listed `core_guide.classify_rule` returns `list[str]`, while the spec reads `res["keep"]`. `guide_item` accepts both shapes. For a dict it uses keep/reasons; for a list, keep is true when the list is non-empty and reasons is the list itself.
- Upstream deviation 2: `core_guide.rank_candidates` declares `spec_context: str`. `guide_item` therefore passes `" > ".join(context_path)`, which is the same breadcrumb string used in the item's `"context"`.
- `reader_python.parse_python`, `reader_rust.parse_rust`, `reader_toml.parse_config_toml` and `store.*` are not guaranteed to exist upstream. Their modules are imported with a `ModuleNotFoundError` fallback to an empty placeholder module (see import.txt), so loading this unit never fails on them. They are called by the names in the spec, and `parse_file` accepts either a list-of-parts result or a `{"parts", "duplicates"}` result.
- Function count is 15, which is above the spec's "<= 12" guidance. This is deliberate: it keeps every function within the hard caps of CCN <= 6, nesting <= 3 and <= 25 lines, which take priority.
- Dry run: a `README.md` at the repo root plus `src/app.py`. `collect_repo_files` returns the spec file `README.md`, the code file `src/app.py`, and all_files containing both. In `scan_repo`, `parse_file("README.md", ...)` goes to `readers_spec.parse_markdown` and becomes a spec part; `parse_file("src/app.py", ...)` goes to `reader_python.parse_python` and becomes a code part. `linker.build_links` then receives the same POSIX strings. The paths are never reformatted.

## Requirement Coverage
- 1: collect_repo_files, is_excluded_file, file_kind, scan_repo, parse_file
- 2: cmd_scan, cmd_check, format_check_text, cmd_guide, unlinked_spec_parts, guide_item, cmd_clear, replace_link
- 3: parse_args, main
