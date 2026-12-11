# linker Design

## Overview
This is a pure, deterministic L0 linker. It does no disk I/O, calls no LLM and uses only the stdlib (`pathlib.PurePosixPath`) plus `model.make_link`. Shared constants live in `import.txt`: `STOPWORDS`, `STRATEGY_ORDER`, `BAD_REF_PREFIXES`.

### Part shapes assumed (read-only)
- **Spec part:** `{"id": str, "logical": {"fqn": str}, "anchors": dict, "section_role": str, "hash": str}`.
  - Optional anchors keys: `"ignored"` (bool), `"explicit_links"`, `"qualified"`, `"symbols"`, `"paths"` (each `list[str]`).
- **Code part:** `{"id": str, "uri": str, "logical": {"fqn": str}, "anchors": {"defs": list[str]}, "hash": str}`.
  - A code part's definition names are always read as `code_part["anchors"].get("defs", [])`.
- **Internal index optimization (no public API change):** The public entry point `build_links(spec_parts, code_parts, all_files)` strictly validates that `code_parts` is a `list` (raising `ValueError` otherwise, per REQ-2). Inside `build_links`, it builds a pre-indexed `dict` (`{"parts": code_parts, "by_def": ..., "hash_by_id": ...}`) once and passes that `dict` to the internal helpers (`link_spec_part`, `collect_code_matches`, `match_*`) for O(1) lookup. Those internal helpers accept `list | dict` so callers/tests invoking them directly with a raw `list` still work identically.
- Every part is identified only by `part["id"]` (logical FQN based, never line numbers).

### Dry run (end-to-end)
Inputs:
- `all_files = ["src/cfg.py", "README.md"]`
- One code part: `{"id": "src/cfg.py::parse_config", "uri": "src/cfg.py", "logical": {"fqn": "parse_config"}, "anchors": {"defs": ["parse_config"]}, "hash": "c1c1c1c1c1c1"}`
- One active spec part: `id="docs/s.md::## Cfg"`, `fqn="## Cfg"`, `content_hash="a1a1a1a1a1a1"`.
  - Its anchors: `{"symbols": ["parse_config"], "paths": ["src/cfg.py", "docs/missing/x.md", "README.md"]}`.

Steps:
1. `colocated_stems` returns `{"cfg", "x", "README"}`.
2. `match_colocated` returns `["src/cfg.py::parse_config"]`, because the stem `cfg` is in the set and `parse_config` is in defs.
3. `match_unique` returns the same id: the symbol is distinctive and has 1 match.
4. `collect_code_matches` returns `(["src/cfg.py::parse_config"], "colocated")`.
5. `resolve_paths` returns `(["README.md", "src/cfg.py"], ["docs/missing/x.md"])`.
6. Status is `"linked"` and `match_by` is `"colocated"`.
7. `code_hashes` is `{"src/cfg.py::parse_config": "c1c1c1c1c1c1"}`.

No format conversion happens anywhere: paths, ids and fqns pass through unchanged.

### is_distinctive_symbol
- 拿到：sym: object (expected str; None / int / list must raise)
- 交出：bool
- 要做的事：if `not isinstance(sym, str)` raise `ValueError("sym must be str")` (this is the ONLY `if` in the function); compute `is_snake = "_" in sym`; compute `is_camel = sym != sym.lower() and sym != sym.upper()` (string comparison instead of `any(c.isupper() for c in sym)` loops: mixed upper and lower letters means CamelCase); compute `is_const = sym.isupper() and len(sym) >= 5` (UPPER_CONST); build the list `gates = [len(sym) >= 4, sym.lower() not in STOPWORDS, any([is_snake, is_camel, is_const])]`; return `all(gates)`; use no other `if`, no loops, no comprehensions and no nested branches, so the function stays at about 7 lines and CCN <= 4.
- 例子：`is_distinctive_symbol("parse_config")` → True; `is_distinctive_symbol("LinkMap")` → True; `is_distinctive_symbol("MAXLEN")` → True; `is_distinctive_symbol("ABCD")` → False (all-uppercase but length 4 < 5); `is_distinctive_symbol("Config")` → False (stopword `config`); `is_distinctive_symbol("run")` → False (length < 4); `is_distinctive_symbol("hello")` → False (no `_`, not mixed-case, not uppercase); `is_distinctive_symbol("a_b")` → False (length 3 < 4); `is_distinctive_symbol("")` → False; `is_distinctive_symbol(None)` → raises ValueError("sym must be str"); `is_distinctive_symbol(42)` → raises ValueError("sym must be str")

### file_stem
- 拿到：uri: str
- 交出：str
- 要做的事：return `PurePosixPath(uri).stem`; no validation.
- 例子：`file_stem("src/cfg.py")` → "cfg"; `file_stem("README.md")` → "README"; `file_stem("")` → ""

### match_explicit
- 拿到：anchors: dict, code_parts: list | dict
- 交出：list[str]
- 要做的事：`links = set(anchors.get("explicit_links", []))`; if `not links`, return `[]`; `parts = code_parts["parts"] if isinstance(code_parts, dict) else code_parts`; return `sorted({p["id"] for p in parts if p["logical"]["fqn"] in links})`.
- 例子：`match_explicit({"explicit_links": ["parse_config"]}, [cp])` where `cp["logical"]["fqn"] == "parse_config"` → `[cp["id"]]`; `match_explicit({}, [cp])` → `[]`; `match_explicit({"explicit_links": ["x"]}, [])` → `[]`

### match_qualified
- 拿到：anchors: dict, code_parts: list | dict
- 交出：list[str]
- 要做的事：
  1. `pairs = set(map(lambda q: tuple(q.rsplit(".", 1)), filter(lambda q: "." in q, anchors.get("qualified", []))))`.
  2. If `not pairs`, return `[]`.
  3. `parts = code_parts["parts"] if isinstance(code_parts, dict) else code_parts`.
  4. Return `sorted({p["id"] for p in parts for s in p["anchors"].get("defs", []) if (file_stem(p.get("physical", {}).get("uri", p.get("uri", ""))), s) in pairs})` (paths <= 6, skips scanning `parts` when `pairs` is empty).
- 例子：`match_qualified({"qualified": ["cfg.parse_config"]}, [cp])` with `cp["uri"]=="src/cfg.py"` and `"parse_config"` in defs → `[cp["id"]]`; `match_qualified({"qualified": ["other.parse_config"]}, [cp])` → `[]`; `match_qualified({"qualified": ["nodot"]}, [cp])` → `[]`; `match_qualified({}, [])` → `[]`

### colocated_stems
- 拿到：anchors: dict
- 交出：list[str]
- 要做的事：
  1. `stems = {file_stem(p) for p in anchors.get("paths", [])}`. Call the sibling `file_stem` and do not re-implement `PurePosixPath(...).stem`.
  2. Then `stems |= {q.rsplit(".", 1)[0] for q in anchors.get("qualified", []) if "." in q}`. Qualified entries without `"."` are skipped.
  3. Return `sorted(stems)` as a sorted `list[str]` of unique stems, not a set. Callers only use `in` membership, which works on a list. Sorting uses plain Python string order, so uppercase letters come before lowercase.
- 例子：`colocated_stems({"paths": ["src/cfg.py"], "qualified": ["util.helper"]})` → `["cfg", "util"]`; `colocated_stems({"paths": ["src/cfg.py", "docs/missing/x.md", "README.md"]})` → `["README", "cfg", "x"]`; `colocated_stems({"paths": ["a/cfg.py", "b/cfg.rs"], "qualified": ["cfg.parse"]})` → `["cfg"]`; `colocated_stems({"qualified": ["nodot"]})` → `[]`; `colocated_stems({})` → `[]`

### match_colocated
- 拿到：anchors: dict, code_parts: list | dict
- 交出：list[str]
- 要做的事：
  1. `stems = colocated_stems(anchors)`. If `not stems`, return `[]`.
  2. `parts = code_parts["parts"] if isinstance(code_parts, dict) else code_parts`.
  3. `syms = set(anchors.get("symbols", []))`.
  4. Return `sorted({p["id"] for p in parts if file_stem(p.get("physical", {}).get("uri", p.get("uri", ""))) in stems and syms & set(p["anchors"].get("defs", []))})`.
- 例子：`match_colocated({"symbols": ["parse_config"], "paths": ["src/cfg.py"]}, [cp])` with `cp["uri"]=="src/cfg.py"` and defs `["parse_config"]` → `[cp["id"]]`; `match_colocated({"symbols": ["parse_config"]}, [cp])` → `[]`; `match_colocated({}, [])` → `[]`

### match_unique
- 拿到：anchors: dict, code_parts: list | dict
- 交出：list[str]
- 要做的事：
  1. If `isinstance(code_parts, dict)`, set `by_def = code_parts["by_def"]`; else initialize `by_def = {}` and loop `for p in code_parts`: `list(map(lambda s: by_def.setdefault(s, []).append(p["id"]), p["anchors"].get("defs", [])))`.
  2. `syms = list(filter(is_distinctive_symbol, anchors.get("symbols", [])))`.
  3. `hits_list = list(filter(lambda h: 1 <= len(h) <= 3, map(lambda s: by_def.get(s, ()), syms)))`.
  4. Return `sorted({pid for h in hits_list for pid in h})` (uses `filter`/`map` to keep paths <= 5 and O(1) lookup per symbol).
- 例子：`match_unique({"symbols": ["parse_config"]}, [cp])` with `"parse_config"` in defs → `[cp["id"]]`; `match_unique({"symbols": ["run"]}, [cp_run])` → `[]` (stopword); `match_unique({"symbols": ["parse_config"]}, [a, b, c, d])` where all 4 define it → `[]` (more than 3 matches); `match_unique({}, [])` → `[]`

### collect_code_matches
- 拿到：anchors: dict, code_parts: list | dict
- 交出：tuple[list[str], str | None]
- 要做的事：
  1. Build the lookup dict `finders = {"@link": match_explicit, "qualified": match_qualified, "colocated": match_colocated, "unique": match_unique}`.
  2. `ids = set()` and `match_by = None`.
  3. Loop over `name` in `STRATEGY_ORDER`: `found = finders[name](anchors, code_parts)`; if `found` is non-empty and `match_by is None`, set `match_by = name`; then `ids.update(found)`.
  4. Return `(sorted(ids), match_by)`. `code_ids` is the union of all strategies and `match_by` is the highest-priority strategy that matched.
- 例子：`collect_code_matches({"symbols": ["parse_config"], "paths": ["src/cfg.py"]}, [cp])` → `([cp["id"]], "colocated")`; `collect_code_matches({"explicit_links": ["parse_config"], "symbols": ["parse_config"]}, [cp])` → `([cp["id"]], "@link")`; `collect_code_matches({}, [cp])` → `([], None)`

### is_repo_relative_ref
- 拿到：path: str
- 交出：bool
- 要做的事：return `"/" in path and not path.startswith(BAD_REF_PREFIXES)` (single boolean expression; `BAD_REF_PREFIXES` is the tuple `("/", "~", "path/to/")`).
- 例子：`is_repo_relative_ref("docs/missing/x.md")` → True; `is_repo_relative_ref("README.md")` → False; `is_repo_relative_ref("/etc/hosts")` → False; `is_repo_relative_ref("~/x/y")` → False; `is_repo_relative_ref("path/to/file.py")` → False

### resolve_paths
- 拿到：paths: list[str], all_files: list[str]
- 交出：tuple[list[str], list[str]]
- 要做的事：start with `refs = set()` and `missing = set()`; loop over each `path` in `paths` (one plain `for` loop that runs once per path); compute `hits = [f for f in all_files if path in (f, PurePosixPath(f).name)]`, so a hit is an exact repo-relative path match or a basename match, written as a tuple-membership test instead of an `or` chain; if `hits` is non-empty, call `refs.update(hits)`; elif `is_repo_relative_ref(path)` is True, call `missing.add(path)` (call the sibling helper `is_repo_relative_ref(path)` instead of re-implementing the `"/"` and `BAD_REF_PREFIXES` checks); otherwise do nothing, so bare filenames without `"/"` and paths starting with `"/"`, `"~"` or `"path/to/"` never go into missing and never trigger `missing_ref`; after the loop return `(sorted(refs), sorted(missing))` as two sorted lists of unique strings.
- 例子：`resolve_paths(["src/cfg.py", "docs/missing/x.md", "README.md"], ["src/cfg.py", "README.md"])` → `(["README.md", "src/cfg.py"], ["docs/missing/x.md"])`; `resolve_paths(["cfg.py"], ["src/cfg.py"])` → `(["src/cfg.py"], [])`; `resolve_paths(["nothere.md"], [])` → `([], [])`; `resolve_paths(["path/to/a.py", "/etc/x.py", "~/x/y.py"], [])` → `([], [])`; `resolve_paths([], ["a.py"])` → `([], [])`; `resolve_paths(["a.py", "a.py"], ["a.py"])` → `(["a.py"], [])`

### non_binding_link
- 拿到：spec_part: dict
- 交出：dict | None
- 要做的事：read `anchors = spec_part["anchors"]` and `role = spec_part["section_role"]`; if `anchors.get("ignored") is True`, set `status = "non_binding:ignored"` (the ignored check is first and wins over any role); elif `role != "active"`, set `status = f"non_binding:{role}"`; else return `None`, meaning the part is binding and the caller must link it; return `make_link(spec_part["id"], spec_part["logical"]["fqn"], status, None, [], [], [], spec_part["hash"], {})` (returned Link dict has keys `spec_id`, `spec_fqn`, `status`, `match_by`, `code_ids`, `file_refs`, `missing_files`, `spec_hash`, `code_hashes`), which has `match_by = None` and empty `code_ids`, `file_refs`, `missing_files` and `code_hashes`; identify the part only by `spec_part["id"]` and never use line numbers.
- 例子：spec part `{"id": "d.md::## A", "logical": {"fqn": "## A"}, "anchors": {"ignored": True}, "section_role": "active", "hash": "a1a1a1a1a1a1"}` → make_link result with `status=="non_binding:ignored"`, `match_by is None`, `code_ids==[]`, `file_refs==[]`, `missing_files==[]`, `code_hashes=={}`; the same part with `anchors={"ignored": True}` and `section_role="reference"` → `status=="non_binding:ignored"`; `anchors={}` and `section_role="reference"` → `status=="non_binding:reference"`; `anchors={}` and `section_role="snapshot"` → `status=="non_binding:snapshot"`; `anchors={"ignored": False}` and `section_role="active"` → `None`; `anchors={}` and `section_role="active"` → `None`

### link_spec_part
- 拿到：spec_part: dict, code_parts: list | dict, all_files: list
- 交出：dict (Link keys: `spec_id`, `spec_fqn`, `status`, `match_by`, `code_ids`, `file_refs`, `missing_files`, `spec_hash`, `code_hashes`)
- 要做的事：call `nb = non_binding_link(spec_part)` and if `nb is not None` return `nb` right away; set `anchors = spec_part["anchors"]`; call `code_ids, code_by = collect_code_matches(anchors, code_parts)`; call `file_refs, missing = resolve_paths(anchors.get("paths", []), all_files)`; decide status via `table = [(bool(code_ids), "linked", code_by), (bool(file_refs), "linked", "file_ref"), (bool(missing), "missing_ref", None)]`, `status, match_by = next(((s, m) for hit, s, m in table if hit), ("unlinked", None))`; set `by_id = code_parts["hash_by_id"] if isinstance(code_parts, dict) else dict(map(lambda p: (p["id"], p["hash"]), code_parts))`; set `code_hashes = dict(map(lambda i: (i, by_id[i]), code_ids))`; return `make_link(spec_part["id"], spec_part["logical"]["fqn"], status, match_by, code_ids, file_refs, missing, spec_part["hash"], code_hashes)`.
- 例子：the Dry run spec part (`{"id": "docs/s.md::## Cfg", "logical": {"fqn": "## Cfg"}, "anchors": {"symbols": ["parse_config"], "paths": ["src/cfg.py", "docs/missing/x.md", "README.md"]}, "section_role": "active", "hash": "a1a1a1a1a1a1"}`) with code part `cp` (`{"id": "src/cfg.py::parse_config", "uri": "src/cfg.py", "logical": {"fqn": "parse_config"}, "anchors": {"defs": ["parse_config"]}, "hash": "c1c1c1c1c1c1"}`) and `all_files=["src/cfg.py", "README.md"]` → make_link result with `status=="linked"`, `match_by=="colocated"`, `code_ids==["src/cfg.py::parse_config"]`, `file_refs==["README.md", "src/cfg.py"]`, `missing_files==["docs/missing/x.md"]`, `spec_hash=="a1a1a1a1a1a1"`, `code_hashes=={"src/cfg.py::parse_config": "c1c1c1c1c1c1"}`; an active part with `anchors={"paths": ["README.md"]}`, `code_parts=[]` and `all_files=["README.md"]` → `status=="linked"`, `match_by=="file_ref"`, `file_refs==["README.md"]`, `code_hashes=={}`; an active part with `anchors={"paths": ["docs/gone.md"]}` and `all_files=[]` → `status=="missing_ref"`, `match_by is None`, `missing_files==["docs/gone.md"]`; an active part with `anchors={"paths": ["gone.md"]}` and `all_files=[]` → `status=="unlinked"`, `match_by is None`, `missing_files==[]`; an active part with `anchors={}` → `status=="unlinked"`, `match_by is None`, `code_ids==[]`, `code_hashes=={}`; a part with `anchors={"ignored": True}` → `status=="non_binding:ignored"`, `match_by is None`; a part with `anchors={}` and `section_role="snapshot"` → `status=="non_binding:snapshot"`, `match_by is None`

### build_links
- 拿到：spec_parts: list | None, code_parts: list | None, all_files: list | None
- 交出：list[dict]
- 要做的事：validate with one check: if `not all(map(lambda x: isinstance(x, list), (spec_parts, code_parts, all_files)))`, raise `ValueError("spec_parts, code_parts and all_files must be lists")`; build the O(1) index once: `by_def, hash_by_id = {}, {}`; `for p in code_parts`: `hash_by_id[p["id"]] = p["hash"]` and `list(map(lambda s: by_def.setdefault(s, []).append(p["id"]), p["anchors"].get("defs", [])))`; set `idx = {"parts": code_parts, "by_def": by_def, "hash_by_id": hash_by_id}`; return `list(map(lambda sp: link_spec_part(sp, idx, all_files), spec_parts))` (preserving input order, zero I/O, paths <= 4).
- 例子：`build_links([], [], [])` → `[]`; `build_links(None, [], [])` → raises ValueError("spec_parts, code_parts and all_files must be lists"); `build_links([], None, [])` → raises ValueError("spec_parts, code_parts and all_files must be lists"); `build_links([], [], None)` → raises ValueError("spec_parts, code_parts and all_files must be lists"); `build_links([], {}, [])` → raises ValueError("spec_parts, code_parts and all_files must be lists"); `build_links((), [], [])` → raises ValueError("spec_parts, code_parts and all_files must be lists"); `build_links([dry_run_spec_part], [cp], ["src/cfg.py", "README.md"])` → a list with one make_link result where `status=="linked"`, `match_by=="colocated"`, `code_ids==["src/cfg.py::parse_config"]`, `file_refs==["README.md", "src/cfg.py"]`, `missing_files==["docs/missing/x.md"]`, `code_hashes=={"src/cfg.py::parse_config": "c1c1c1c1c1c1"}`; `build_links([ignored_part, dry_run_spec_part], [cp], ["src/cfg.py", "README.md"])` → two links in input order, where `[0]["status"]=="non_binding:ignored"` and `[0]["match_by"] is None`, and `[1]["status"]=="linked"`; `build_links([active_part_with_no_anchors], [], [])` → one link where `status=="unlinked"` and `match_by is None`

## Requirement Coverage
- 1: is_distinctive_symbol
- 2: build_links, link_spec_part, non_binding_link, collect_code_matches, match_explicit, match_qualified, colocated_stems, match_colocated, match_unique, file_stem, resolve_paths, is_repo_relative_ref
