# Unit: store — Design

Pure Python stdlib (`json`, `os`, `pathlib`, `tomllib`) plus `model.is_nonempty_str` / `model.make_packet`. All constants (`CONFIG_FILENAME`, `STORE_FILENAME`, `DEFAULT_SPEC_GLOBS`, `DEFAULT_EXCLUDE_DIRS`, `DEFAULT_EXCLUDE_FILES`, `DEFAULT_MAX_DEPTH`) come from `import.txt`. Never mutate the tuples. Always build fresh lists from them.

Exact error texts (all are `ValueError`):
- `"root_dir must be a non-empty str"`
- `"invalid zunftlink.toml"`
- `"<key> must be a list of non-empty str"` (for example `"exclude_dirs must be a list of non-empty str"`)
- `"max_depth must be an int >= 1"`
- `"data must be a dict"`, `"data.version must be an int"`, `"data.links must be a list of dicts"`, `"data.meta must be a dict"`
- `"invalid store JSON"`, `"store must be a dict with a links list"`
- `"part.physical must be a dict"`, `"physical.uri must be a non-empty str"`, `"invalid enclosing_range"`
- `"path escapes root_dir"`
- `"suspects, spec_parts, code_parts must be lists"`

Dry-run (end to end):
1. Start with `/tmp/zunftlink_store_test_a/README.md` = `"a\nb\nc\n"` and `src/x.py` = `"def f():\n    return 1\n"`.
2. `spec_parts=[{"id":"s1","physical":{"uri":"README.md","enclosing_range":{"startLine":2,"endLine":3}}}]` and `code_parts=[{"id":"c1","physical":{"uri":"src/x.py","enclosing_range":{"startLine":1,"endLine":2}}}]`.
3. `suspects=[{"spec_id":"s1","reason":"suspect_code","link":{"code_ids":["c1","gone"],"match_by":"qualified"}}]`.
4. `build_suspect_packets` calls `read_enclosing_slice` on the spec part and gets `"b\nc"`.
5. For the code ids, `"c1"` gives `"def f():\n    return 1"` and `"gone"` is skipped.
6. It then calls `make_packet(spec_part, "b\nc", [(cpart, "def f():\n    return 1")], "qualified", "suspect_code")` and returns `[packet]`.
7. Line numbers are 1-based throughout. There is no format conversion between functions.

### config_str_list
- 拿到：table: dict, key: str
- 交出：list[str] | None
- 要做的事：if `key not in table` return `None`; set `value = table[key]`; if `not isinstance(value, list)` or any item fails `is_nonempty_str(item)` (use `all(is_nonempty_str(v) for v in value)`, no manual loop) raise `ValueError(f"{key} must be a list of non-empty str")`; return a fresh `list(value)` (an empty list is valid and returns `[]`).
- 例子：`config_str_list({}, "spec_globs")` → `None`; `config_str_list({"exclude_dirs": ["vendor"]}, "exclude_dirs")` → `["vendor"]`; `config_str_list({"spec_globs": []}, "spec_globs")` → `[]`; `config_str_list({"exclude_dirs": "vendor"}, "exclude_dirs")` → raise `ValueError("exclude_dirs must be a list of non-empty str")`; `config_str_list({"exclude_files": ["", "x"]}, "exclude_files")` → raise `ValueError("exclude_files must be a list of non-empty str")`; `config_str_list({"spec_globs": None}, "spec_globs")` → raise `ValueError("spec_globs must be a list of non-empty str")`

### merge_config
- 拿到：table: dict
- 交出：dict
- 要做的事：pure function with no I/O; never hardcode personal or project-specific folder names, so the only defaults are the import.txt constants; build `cfg = {"spec_globs": list(DEFAULT_SPEC_GLOBS), "exclude_dirs": list(DEFAULT_EXCLUDE_DIRS), "exclude_files": list(DEFAULT_EXCLUDE_FILES), "max_depth": DEFAULT_MAX_DEPTH}` with defaults kept in their listed order; call `globs = config_str_list(table, "spec_globs")` and if `globs is not None` set `cfg["spec_globs"] = globs` (replace, not union); loop `for key in ("exclude_dirs", "exclude_files")`, where `extra = config_str_list(table, key)` and if `extra is not None` set `cfg[key] = sorted(set(cfg[key]) | set(extra))` (union with defaults, dedupe, sort; when the key is absent the default order is unchanged); then `md = table.get("max_depth", cfg["max_depth"])`; if `type(md) is not int or md < 1` (bool rejected because `type(True) is bool`) raise `ValueError("max_depth must be an int >= 1")`; set `cfg["max_depth"] = md`; return `cfg` with exactly the 4 keys.
- 例子：`merge_config({})` → `{"spec_globs": ["*.md", "docs/**/*.md", "*.toml.example", "docs/**/*.toml.example"], "exclude_dirs": [".git", "node_modules", "target", "dist", "build", "__pycache__", ".venv", "venv", "tests", "test", "archive", "research", "examples", "benches"], "exclude_files": ["LICENSE", "LICENSE.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md"], "max_depth": 6}`; `merge_config({"spec_globs": ["spec/*.md"], "max_depth": 3})["spec_globs"]` → `["spec/*.md"]` and `["max_depth"]` → `3`; `merge_config({"exclude_files": ["NOTES.md", "LICENSE"]})["exclude_files"]` → `["CHANGELOG.md", "CODE_OF_CONDUCT.md", "CONTRIBUTING.md", "LICENSE", "LICENSE.md", "NOTES.md", "SECURITY.md"]`; `merge_config({"exclude_dirs": ["vendor", ".git"]})["exclude_dirs"]` → `[".git", ".venv", "__pycache__", "archive", "benches", "build", "dist", "examples", "node_modules", "research", "target", "test", "tests", "vendor", "venv"]`; `merge_config({"max_depth": True})` → raise `ValueError("max_depth must be an int >= 1")`; `merge_config({"max_depth": 0})` → raise `ValueError("max_depth must be an int >= 1")`; `merge_config({"max_depth": "3"})` → raise `ValueError("max_depth must be an int >= 1")`

### load_config
- 拿到：root_dir: str | None
- 交出：dict with exactly the 4 keys `"spec_globs"` (list[str]), `"exclude_dirs"` (list[str]), `"exclude_files"` (list[str]), `"max_depth"` (int)
- 要做的事：if `not is_nonempty_str(root_dir)` raise `ValueError("root_dir must be a non-empty str")`; set `path = Path(root_dir) / CONFIG_FILENAME`; if `not path.is_file()` return `merge_config({})` (universal defaults: `"spec_globs"` = `list(DEFAULT_SPEC_GLOBS)`, `"exclude_dirs"` = `list(DEFAULT_EXCLUDE_DIRS)`, `"exclude_files"` = `list(DEFAULT_EXCLUDE_FILES)`, `"max_depth"` = `DEFAULT_MAX_DEPTH`, all in import.txt order); otherwise `try: raw = tomllib.loads(path.read_text(encoding="utf-8"))` and `except (tomllib.TOMLDecodeError, UnicodeDecodeError)` raise `ValueError("invalid zunftlink.toml")`; choose the table with one conditional expression: `table = raw["zunftlink"] if isinstance(raw.get("zunftlink"), dict) else raw` (a dict `[zunftlink]` table is preferred, otherwise top-level keys are read); return `merge_config(table)`. Through `merge_config`: `"spec_globs"` from the table replaces the default; `"exclude_dirs"` and `"exclude_files"` from the table are each unioned with their defaults, deduplicated and sorted (when absent, the default list in import.txt order is returned unchanged); `"max_depth"` replaces the default; field type errors raise `ValueError` from there (e.g. `"exclude_dirs must be a list of non-empty str"`, `"exclude_files must be a list of non-empty str"`).
- 例子：`load_config(None)` → raise `ValueError("root_dir must be a non-empty str")`; `load_config("")` → raise `ValueError("root_dir must be a non-empty str")`; `load_config("/tmp/zunftlink_store_test_noconf")` (no toml file) → `{"spec_globs": ["*.md", "docs/**/*.md", "*.toml.example", "docs/**/*.toml.example"], "exclude_dirs": [".git", "node_modules", "target", "dist", "build", "__pycache__", ".venv", "venv", "tests", "test", "archive", "research", "examples", "benches"], "exclude_files": ["LICENSE", "LICENSE.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md"], "max_depth": 6}`; with `/tmp/zunftlink_store_test_c/zunftlink.toml` = `"[zunftlink]\nmax_depth = 2\n"` → result `["max_depth"]` is `2` and `["exclude_dirs"]` / `["exclude_files"]` equal the defaults in import.txt order; with toml `"max_depth = 4\n"` (top-level) → `["max_depth"]` is `4`; with toml `"[zunftlink]\nexclude_dirs = [\"vendor\"]\nexclude_files = [\"NOTES.md\"]\n"` → `["exclude_dirs"]` is `[".git", ".venv", "__pycache__", "archive", "benches", "build", "dist", "examples", "node_modules", "research", "target", "test", "tests", "vendor", "venv"]` and `["exclude_files"]` is `["CHANGELOG.md", "CODE_OF_CONDUCT.md", "CONTRIBUTING.md", "LICENSE", "LICENSE.md", "NOTES.md", "SECURITY.md"]`; with toml `"exclude_dirs = \"vendor\"\n"` → raise `ValueError("exclude_dirs must be a list of non-empty str")`; with toml `"exclude_files = [\"\"]\n"` → raise `ValueError("exclude_files must be a list of non-empty str")`; with toml `"max_depth = [\n"` → raise `ValueError("invalid zunftlink.toml")`; with toml `"spec_globs = \"x\"\n"` → raise `ValueError("spec_globs must be a list of non-empty str")`

### check_store_data
- 拿到：data: dict | None
- 交出：None
- 要做的事：pure validator; if `not isinstance(data, dict)` raise `ValueError("data must be a dict")`; if `type(data.get("version")) is not int` (bool and missing are rejected) raise `ValueError("data.version must be an int")`; `links = data.get("links")`; if `not isinstance(links, list) or not all(map(lambda x: isinstance(x, dict), links))` (use `map`, not a generator comprehension, to keep paths <= 6) raise `ValueError("data.links must be a list of dicts")`; if `not isinstance(data.get("meta"), dict)` raise `ValueError("data.meta must be a dict")`; return `None`.
- 例子：`check_store_data({"version": 1, "links": [], "meta": {}})` → `None`; `check_store_data(None)` → raise `ValueError("data must be a dict")`; `check_store_data({"version": True, "links": [], "meta": {}})` → raise `ValueError("data.version must be an int")`; `check_store_data({"version": 1, "links": [1], "meta": {}})` → raise `ValueError("data.links must be a list of dicts")`; `check_store_data({"version": 1, "links": [{}]})` → raise `ValueError("data.meta must be a dict")`

### save_store
- 拿到：root_dir: str | None, data: dict | None
- 交出：str
- 要做的事：if `not is_nonempty_str(root_dir)` raise `ValueError("root_dir must be a non-empty str")`; call `check_store_data(data)` instead of re-validating; `path = os.path.join(root_dir, STORE_FILENAME)`; `text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"`; write it with `open(path, "w", encoding="utf-8", newline="\n")` (do not create directories); return `path` (a `str`).
- 例子：`save_store("/tmp/zunftlink_store_test_s", {"version": 1, "links": [], "meta": {"b": 1, "a": "é"}})` → `"/tmp/zunftlink_store_test_s/.zunftlink.json"` and the file content is exactly `"{\n  \"links\": [],\n  \"meta\": {\n    \"a\": \"é\",\n    \"b\": 1\n  },\n  \"version\": 1\n}\n"`; `save_store("", {...})` → raise `ValueError("root_dir must be a non-empty str")`; `save_store("/tmp/zunftlink_store_test_s", {"links": [], "meta": {}})` → raise `ValueError("data.version must be an int")`

### load_store
- 拿到：root_dir: str | None
- 交出：dict | None
- 要做的事：if `not is_nonempty_str(root_dir)` raise `ValueError("root_dir must be a non-empty str")`; `path = os.path.join(root_dir, STORE_FILENAME)`; if `not os.path.isfile(path)` return `None`; `try: obj = json.loads(Path(path).read_text(encoding="utf-8"))` and `except (json.JSONDecodeError, UnicodeDecodeError)` raise `ValueError("invalid store JSON")`; if `not isinstance(obj, dict) or not isinstance(obj.get("links"), list)` raise `ValueError("store must be a dict with a links list")`; return `obj`.
- 例子：`load_store(None)` → raise `ValueError("root_dir must be a non-empty str")`; `load_store("/tmp/zunftlink_store_test_none")` (no file) → `None`; after `save_store("/tmp/zunftlink_store_test_s", {"version": 1, "links": [], "meta": {}})`, `load_store("/tmp/zunftlink_store_test_s")` → `{"version": 1, "links": [], "meta": {}}`; file content `"{bad"` → raise `ValueError("invalid store JSON")`; file content `"[]"` → raise `ValueError("store must be a dict with a links list")`; file content `"{\"links\": {}}"` → raise `ValueError("store must be a dict with a links list")`

### slice_range
- 拿到：rng: dict | None
- 交出：tuple[int, int]
- 要做的事：pure validator; if `not isinstance(rng, dict)` raise `ValueError("invalid enclosing_range")`; `start = rng.get("start", rng.get("startLine"))`; `end = rng.get("end", rng.get("endLine"))` (accepts both `model.make_part`'s `"start"`/`"end"` keys and `"startLine"`/`"endLine"`); if `type(start) is not int or type(end) is not int or start < 1 or start > end` (bool rejected) raise `ValueError("invalid enclosing_range")`; return `(start, end)`.
- 例子：`slice_range({"startLine": 2, "endLine": 3})` → `(2, 3)`; `slice_range({"startLine": 4, "endLine": 4})` → `(4, 4)`; `slice_range(None)` → raise `ValueError("invalid enclosing_range")`; `slice_range({"startLine": 0, "endLine": 3})` → raise `ValueError("invalid enclosing_range")`; `slice_range({"startLine": 5, "endLine": 3})` → raise `ValueError("invalid enclosing_range")`; `slice_range({"startLine": True, "endLine": 3})` → raise `ValueError("invalid enclosing_range")`

### check_slice_part
- 拿到：part: dict | None
- 交出：tuple[str, int, int]
- 要做的事：pure validator; `phys = part.get("physical") if isinstance(part, dict) else None`; if `not isinstance(phys, dict)` raise `ValueError("part.physical must be a dict")`; `uri = phys.get("uri")`; if `not is_nonempty_str(uri)` raise `ValueError("physical.uri must be a non-empty str")`; call `start, end = slice_range(phys.get("enclosing_range"))` instead of re-validating; return `(uri, start, end)`.
- 例子：`check_slice_part({"physical": {"uri": "a.md", "enclosing_range": {"startLine": 1, "endLine": 2}}})` → `("a.md", 1, 2)`; `check_slice_part(None)` → raise `ValueError("part.physical must be a dict")`; `check_slice_part({"physical": {"uri": "", "enclosing_range": {"startLine": 1, "endLine": 1}}})` → raise `ValueError("physical.uri must be a non-empty str")`; `check_slice_part({"physical": {"uri": "a.md"}})` → raise `ValueError("invalid enclosing_range")`

### read_enclosing_slice
- 拿到：root_dir: str | None, part: dict | None
- 交出：str
- 要做的事：if `not is_nonempty_str(root_dir)` raise `ValueError("root_dir must be a non-empty str")`; `uri, start, end = check_slice_part(part)`; `root = Path(root_dir).resolve()`; `target = (root / uri).resolve()`; if `not target.is_relative_to(root)` raise `ValueError("path escapes root_dir")` (this rejects `../x` and absolute uris outside root); if `not target.is_file()` return `""`; `lines = target.read_text(encoding="utf-8", errors="replace").splitlines()`; return `"\n".join(lines[start - 1:end])` (1-based inclusive; a range past EOF just yields fewer lines).
- 例子：with `/tmp/zunftlink_store_test_r/README.md` = `"a\nb\nc\n"`, `read_enclosing_slice("/tmp/zunftlink_store_test_r", {"physical": {"uri": "README.md", "enclosing_range": {"startLine": 2, "endLine": 3}}})` → `"b\nc"`; same file with range `{"startLine": 3, "endLine": 9}` → `"c"`; uri `"missing.md"` → `""`; uri `"../etc/passwd"` → raise `ValueError("path escapes root_dir")`; uri `"/etc/passwd"` → raise `ValueError("path escapes root_dir")`; `read_enclosing_slice("", {...})` → raise `ValueError("root_dir must be a non-empty str")`

### build_suspect_packets
- 拿到：root_dir: str | None, suspects: list | None, spec_parts: list | None, code_parts: list | None
- 交出：list[dict]
- 要做的事：if `not is_nonempty_str(root_dir)` raise `ValueError("root_dir must be a non-empty str")`; if `not all(map(lambda x: isinstance(x, list), (suspects, spec_parts, code_parts)))` raise `ValueError("suspects, spec_parts, code_parts must be lists")`; index with `spec_by_id = dict(map(lambda p: (p["id"], p), spec_parts))` and `code_by_id = dict(map(lambda p: (p["id"], p), code_parts))`; `packets = []`; for each `suspect` in `suspects`: `spec_part = spec_by_id.get(suspect["spec_id"])`, and if `spec_part is None` `continue`; `spec_snippet = read_enclosing_slice(root_dir, spec_part)`; `cparts = list(filter(None, map(code_by_id.get, suspect["link"]["code_ids"])))`; `code_entries = list(map(lambda cp: (cp, read_enclosing_slice(root_dir, cp)), cparts))`; append `make_packet(spec_part, spec_snippet, code_entries, suspect["link"]["match_by"], suspect["reason"])` (use `map`/`filter` instead of comprehensions or nested loops so control-flow paths stay <= 6); return `sorted(packets, key=lambda p: p["id"])`.
- 例子：`build_suspect_packets("/tmp/zunftlink_store_test_b", [], [], [])` → `[]`; `build_suspect_packets("/tmp/zunftlink_store_test_b", None, [], [])` → raise `ValueError("suspects, spec_parts, code_parts must be lists")`; `build_suspect_packets("", [], [], [])` → raise `ValueError("root_dir must be a non-empty str")`; a suspect whose `spec_id` is not in `spec_parts` → `[]`; with the dry-run fixture above → a 1-element list equal to `[make_packet(spec_part, "b\nc", [(cpart, "def f():\n    return 1")], "qualified", "suspect_code")]`

## Requirement Coverage
- 1: load_config, merge_config, config_str_list
- 2: save_store, check_store_data, load_store
- 3: read_enclosing_slice, check_slice_part, slice_range, build_suspect_packets
