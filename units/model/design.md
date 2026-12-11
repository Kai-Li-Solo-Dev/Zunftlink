# model Design

Pure, zero-I/O shared contract for speclink. The only stdlib modules used are `hashlib` and `re`, both imported in `import.txt`. All allowed-value collections in `import.txt` are **tuples**, not sets, so a membership test like `x in SIDES` never raises `TypeError` when `x` is unhashable (for example a list). Every validation failure raises `ValueError` with the exact message given below.

Representation decisions:
- `physical.range` is `{"start": start_line, "end": end_line}`.
- `physical.enclosing_range` is `{"start": enclosing_start, "end": enclosing_end}`.
- Validators collect their conditions into one list of booleans and call `all(...)`. This keeps the branch count low and replaces long `if/elif` chains.
- Parameter type notes in the "拿到" lines use bare container names (`dict`, `list`, `tuple`) with no commas inside brackets or parentheses; the element types are described in "要做的事".

Dry-run: `make_part("code", "src/a.py", "src/a.py::foo", "function", 10, 12, 8, 20, ["src/a.py"], {}, "0123456789ab", "active", "active_spec")`
1. `check_part_lines(10, 12, 8, 20)` passes.
2. `check_part_fields(...)` passes.
3. Enclosing size is 20 - 8 + 1 = 13, which is <= 80, so `granularity` is `"fine"`.
4. `id` is `"code:src/a.py::foo"`.
5. The result is `{"id": "code:src/a.py::foo", "side": "code", "file_role": "active_spec", "section_role": "active", "granularity": "fine", "physical": {"uri": "src/a.py", "range": {"start": 10, "end": 12}, "enclosing_range": {"start": 8, "end": 20}}, "logical": {"fqn": "src/a.py::foo", "kind": "function", "context_path": ["src/a.py"]}, "anchors": {}, "hash": "0123456789ab"}`.

### is_valid_hash
- 拿到：value: object
- 交出：bool
- 要做的事：`value` may be any type including None; return `isinstance(value, str) and re.fullmatch(r"[0-9a-f]{12}", value) is not None`; use `re.fullmatch` (not `re.match` with `$`) so a trailing newline is rejected; never raise.
- 例子：is_valid_hash("0123456789ab") == True；is_valid_hash("0123456789AB") == False；is_valid_hash("0123456789a") == False；is_valid_hash("0123456789ab\n") == False；is_valid_hash(None) == False；is_valid_hash(123) == False

### norm_hash
- 拿到：text: str
- 交出：str
- 要做的事：returns 12 lowercase hex chars; if `not isinstance(text, str)` raise `ValueError("text must be str")`; compute `normalized = " ".join(text.split())`; return `hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12]`; whitespace, indentation and newline-only differences therefore produce identical hashes.
- 例子：norm_hash("") == "e3b0c44298fc"；norm_hash("  \n\t ") == "e3b0c44298fc"；norm_hash("a  b\n") == norm_hash("a b")；norm_hash("    def f():\n        x") == norm_hash("def f(): x")；norm_hash(None) raises ValueError("text must be str")；norm_hash(5) raises ValueError("text must be str")

### is_nonempty_str
- 拿到：value: object
- 交出：bool
- 要做的事：`value` may be any type including None; return `isinstance(value, str) and value != ""`; never raise.
- 例子：is_nonempty_str("a") == True；is_nonempty_str("") == False；is_nonempty_str(None) == False；is_nonempty_str(3) == False

### is_line_int
- 拿到：value: object
- 交出：bool
- 要做的事：`value` may be any type including None; return `isinstance(value, int) and not isinstance(value, bool)`; this function does no range check; never raise.
- 例子：is_line_int(1) == True；is_line_int(0) == True；is_line_int(True) == False；is_line_int(1.0) == False；is_line_int(None) == False

### is_str_list
- 拿到：value: object
- 交出：bool
- 要做的事：`value` may be any type including None; return `isinstance(value, list) and all(isinstance(v, str) for v in value)`; an empty list returns True; never raise.
- 例子：is_str_list([]) == True；is_str_list(["a", "b"]) == True；is_str_list(["a", 1]) == False；is_str_list(("a",)) == False；is_str_list(None) == False

### check_fqn_items
- 拿到：items: object
- 交出：None
- 要做的事：`items` is expected to be a list of dicts but may be None or any type; if `not isinstance(items, list)` raise `ValueError("items must be list")`; loop `for item in items`; inside the loop, if `not isinstance(item, dict)` or `not is_nonempty_str(item.get("base_fqn"))` raise `ValueError("invalid base_fqn")`; if `"#" in item["base_fqn"]` raise `ValueError("base_fqn must not contain #")`; return None; call sibling `is_nonempty_str` instead of re-implementing it.
- 例子：check_fqn_items([]) returns None；check_fqn_items([{"base_fqn": "a.py::f"}]) returns None；check_fqn_items(None) raises ValueError("items must be list")；check_fqn_items([1]) raises ValueError("invalid base_fqn")；check_fqn_items([{}]) raises ValueError("invalid base_fqn")；check_fqn_items([{"base_fqn": ""}]) raises ValueError("invalid base_fqn")；check_fqn_items([{"base_fqn": 3}]) raises ValueError("invalid base_fqn")；check_fqn_items([{"base_fqn": "a#2"}]) raises ValueError("base_fqn must not contain #")

### disambiguate_fqns
- 拿到：items: list
- 交出：dict
- 要做的事：`items` is expected to be a list of dicts each with str key "base_fqn" and may be None; the result has keys "fqns" (list of str) and "duplicates" (dict of str to int); call `check_fqn_items(items)` first, which raises on invalid input; set `seen = {}` and `fqns = []`; loop once over `items` in input order; for each item, `base = item["base_fqn"]`, then `seen[base] = seen.get(base, 0) + 1`; append `base` when `seen[base] == 1`, otherwise append `f"{base}#{seen[base]}"`; never use line numbers or any other key; build `duplicates` with the comprehension `{k: n for k, n in seen.items() if n > 1}`; return `{"fqns": fqns, "duplicates": duplicates}`.
- 例子：disambiguate_fqns([]) == {"fqns": [], "duplicates": {}}；disambiguate_fqns([{"base_fqn": "a"}, {"base_fqn": "b"}]) == {"fqns": ["a", "b"], "duplicates": {}}；disambiguate_fqns([{"base_fqn": "foo.rs::X<Display>::fmt"}, {"base_fqn": "foo.rs::X<Display>::fmt"}]) == {"fqns": ["foo.rs::X<Display>::fmt", "foo.rs::X<Display>::fmt#2"], "duplicates": {"foo.rs::X<Display>::fmt": 2}}；disambiguate_fqns([{"base_fqn": "a"}, {"base_fqn": "b"}, {"base_fqn": "a"}, {"base_fqn": "a"}]) == {"fqns": ["a", "b", "a#2", "a#3"], "duplicates": {"a": 3}}；disambiguate_fqns(None) raises ValueError("items must be list")；disambiguate_fqns([{"base_fqn": "x#1"}]) raises ValueError("base_fqn must not contain #")

### check_part_lines
- 拿到：start_line: int, end_line: int, enclosing_start: int, enclosing_end: int
- 交出：None
- 要做的事：any argument may be bool or None or float and must be rejected; first, if `not all(is_line_int(x) for x in (start_line, end_line, enclosing_start, enclosing_end))` raise `ValueError("invalid part lines")`; only after that type check passes, compute `ok = [start_line >= 1, end_line >= start_line, enclosing_start >= 1, enclosing_end >= enclosing_start]`; if `not all(ok)` raise `ValueError("invalid part lines")`; return None; call sibling `is_line_int`, which rejects bool.
- 例子：check_part_lines(1, 1, 1, 1) returns None；check_part_lines(10, 12, 8, 20) returns None；check_part_lines(0, 1, 1, 1) raises ValueError("invalid part lines")；check_part_lines(5, 4, 1, 9) raises ValueError("invalid part lines")；check_part_lines(1, 2, 0, 3) raises ValueError("invalid part lines")；check_part_lines(1, 2, 5, 4) raises ValueError("invalid part lines")；check_part_lines(True, 2, 1, 3) raises ValueError("invalid part lines")；check_part_lines(1, None, 1, 3) raises ValueError("invalid part lines")；check_part_lines(1.0, 2, 1, 3) raises ValueError("invalid part lines")

### check_part_fields
- 拿到：side: str, uri: str, fqn: str, kind: str, context_path: list, anchors: dict, content_hash: str, section_role: str, file_role: str
- 交出：None
- 要做的事：any argument may be None or a wrong type and must be rejected; `context_path` must be a list of str; build the list `ok = [side in SIDES, is_nonempty_str(uri), is_nonempty_str(fqn), is_nonempty_str(kind), section_role in SECTION_ROLES, file_role in FILE_ROLES, is_str_list(context_path), isinstance(anchors, dict), is_valid_hash(content_hash)]`; the tuples `SIDES`, `SECTION_ROLES` and `FILE_ROLES` come from `import.txt`; if `not all(ok)` raise `ValueError("invalid part fields")`; return None; use one `all()` over this list rather than nine separate `if` statements.
- 例子：check_part_fields("spec", "a.md", "a.md::## X", "heading", [], {}, "0123456789ab", "active", "active_spec") returns None；check_part_fields("doc", "a.md", "f", "k", [], {}, "0123456789ab", "active", "active_spec") raises ValueError("invalid part fields")；check_part_fields("code", "", "f", "k", [], {}, "0123456789ab", "active", "active_code") raises ValueError("invalid part fields")；check_part_fields("code", "a.py", "f", "k", [1], {}, "0123456789ab", "active", "active_code") raises ValueError("invalid part fields")；check_part_fields("code", "a.py", "f", "k", [], None, "0123456789ab", "active", "active_code") raises ValueError("invalid part fields")；check_part_fields("code", "a.py", "f", "k", [], {}, "XYZ", "active", "active_code") raises ValueError("invalid part fields")；check_part_fields("code", "a.py", "f", "k", [], {}, "0123456789ab", "draft", "active_code") raises ValueError("invalid part fields")；check_part_fields("code", "a.py", "f", "k", [], {}, "0123456789ab", "active", "other") raises ValueError("invalid part fields")

### make_part
- 拿到：side: str, uri: str, fqn: str, kind: str, start_line: int, end_line: int, enclosing_start: int, enclosing_end: int, context_path: list, anchors: dict, content_hash: str, section_role: str = "active", file_role: str = "active_spec"
- 交出：dict
- 要做的事：returns a normalized Part; the signature must keep the defaults `section_role="active"` and `file_role="active_spec"`; call `check_part_lines(start_line, end_line, enclosing_start, enclosing_end)` first; then call `check_part_fields(side, uri, fqn, kind, context_path, anchors, content_hash, section_role, file_role)`; set `size = enclosing_end - enclosing_start + 1`; set `granularity = "fine" if size <= FINE_MAX_LINES else "coarse"` using the constant from `import.txt`; set `id` to exactly `f"{side}:{fqn}"`, never including line numbers; return `{"id": id, "side": side, "file_role": file_role, "section_role": section_role, "granularity": granularity, "physical": {"uri": uri, "range": {"start": start_line, "end": end_line}, "enclosing_range": {"start": enclosing_start, "end": enclosing_end}}, "logical": {"fqn": fqn, "kind": kind, "context_path": list(context_path)}, "anchors": dict(anchors), "hash": content_hash}`.
- 例子：make_part("code", "src/a.py", "src/a.py::foo", "function", 10, 12, 8, 20, ["src/a.py"], {}, "0123456789ab", "active", "active_spec") == {"id": "code:src/a.py::foo", "side": "code", "file_role": "active_spec", "section_role": "active", "granularity": "fine", "physical": {"uri": "src/a.py", "range": {"start": 10, "end": 12}, "enclosing_range": {"start": 8, "end": 20}}, "logical": {"fqn": "src/a.py::foo", "kind": "function", "context_path": ["src/a.py"]}, "anchors": {}, "hash": "0123456789ab"}；make_part("spec", "s.md", "s.md::## A", "heading", 1, 1, 1, 80, [], {"backticks": ["x"]}, "aaaaaaaaaaaa", "reference", "config_example")["granularity"] == "fine"；make_part("spec", "s.md", "s.md::## A", "heading", 1, 1, 1, 81, [], {}, "aaaaaaaaaaaa", "active", "active_spec")["granularity"] == "coarse"；make_part("spec", "s.md", "s.md::## A", "heading", 1, 1, 1, 81, [], {}, "aaaaaaaaaaaa", "active", "active_spec")["id"] == "spec:s.md::## A"；make_part("code", "a.py", "f", "function", True, 2, 1, 2, [], {}, "aaaaaaaaaaaa", "active", "active_code") raises ValueError("invalid part lines")；make_part("code", "a.py", "f", "function", 1, 2, 1, 2, [], {}, "bad", "active", "active_code") raises ValueError("invalid part fields")；make_part("code", "a.py", "f", "function", 1, 2, 1, 2, [], {}, "aaaaaaaaaaaa", "draft", "active_code") raises ValueError("invalid part fields")

### check_link_fields
- 拿到：spec_id: str, spec_fqn: str, status: str, match_by: str | None, code_ids: list, file_refs: list, missing_files: list, spec_hash: str, code_hashes: dict
- 交出：None
- 要做的事：any argument may be None or a wrong type and must be rejected except `match_by` where None is valid; `code_ids` and `file_refs` and `missing_files` must be lists of str; `code_hashes` maps str to str; build `ok = [is_nonempty_str(spec_id), is_nonempty_str(spec_fqn), status in LINK_STATUSES, match_by in MATCH_BYS, is_str_list(code_ids), is_str_list(file_refs), is_str_list(missing_files), is_valid_hash(spec_hash), isinstance(code_hashes, dict)]`; if `not all(ok)` raise `ValueError("invalid link fields")`; then if `not all(is_valid_hash(v) for v in code_hashes.values())` raise `ValueError("invalid link fields")`; return None; use a single `all()` list rather than separate `if` statements.
- 例子：check_link_fields("spec:a", "a", "unlinked", None, [], [], [], "0123456789ab", {}) returns None；check_link_fields("", "a", "unlinked", None, [], [], [], "0123456789ab", {}) raises ValueError("invalid link fields")；check_link_fields("spec:a", "a", "broken", None, [], [], [], "0123456789ab", {}) raises ValueError("invalid link fields")；check_link_fields("spec:a", "a", "linked", "guess", ["code:f"], [], [], "0123456789ab", {"code:f": "0123456789ab"}) raises ValueError("invalid link fields")；check_link_fields("spec:a", "a", "linked", "qualified", ["code:f"], [], [], "0123456789ab", {"code:f": "BAD"}) raises ValueError("invalid link fields")；check_link_fields("spec:a", "a", "unlinked", None, None, [], [], "0123456789ab", {}) raises ValueError("invalid link fields")；check_link_fields("spec:a", "a", "unlinked", None, [], [], [], "0123456789ab", None) raises ValueError("invalid link fields")

### check_link_consistency
- 拿到：status: str, match_by: str | None, code_ids: list, file_refs: list, code_hashes: dict
- 交出：None
- 要做的事：`check_link_fields` has already type-checked the inputs, so `code_ids` and `file_refs` are lists of str and `code_hashes` maps str to str; express every rule positively as a `(is_valid, message)` pair, with no double negation; step 1: set `has_targets = len(code_ids) + len(file_refs) > 0`; step 2: set `linked_ok = any([status != "linked", all([has_targets, match_by is not None])])`, which means a non-linked status passes, and a linked status needs at least one target and a non-None match_by; step 3: set `unlinked_ok = any([status == "linked", len(code_ids) == 0])`, which means a linked status passes, and any other status needs empty code_ids; step 4: set `keys_ok = set(code_hashes.keys()) == set(code_ids)`; step 5: build the ordered list `rules = [(linked_ok, "linked requires targets and match_by"), (unlinked_ok, "non-linked must have no code_ids"), (keys_ok, "code_hashes keys must equal code_ids")]`; step 6: loop `for is_valid, message in rules:` and inside it `if not is_valid: raise ValueError(message)`; the first invalid rule in list order wins, so the order is (1) the linked rule, (2) the non-linked rule, (3) the key-equality rule; step 7: return None after the loop; use `any([...])` and `all([...])` lists instead of `and`/`or` so no extra branches are added, and use no `if/elif` chain; the whole function is four assignments, one list, one `for` and one `if`.
- 例子：check_link_consistency("linked", "qualified", ["code:f"], [], {"code:f": "0123456789ab"}) returns None；check_link_consistency("linked", "file_ref", [], ["src/a.py"], {}) returns None；check_link_consistency("unlinked", None, [], [], {}) returns None；check_link_consistency("linked", "qualified", [], [], {}) raises ValueError("linked requires targets and match_by")；check_link_consistency("linked", None, ["code:f"], [], {"code:f": "0123456789ab"}) raises ValueError("linked requires targets and match_by")；check_link_consistency("missing_ref", None, ["code:f"], [], {"code:f": "0123456789ab"}) raises ValueError("non-linked must have no code_ids")；check_link_consistency("linked", "unique", ["code:f"], [], {}) raises ValueError("code_hashes keys must equal code_ids")；check_link_consistency("unlinked", None, [], [], {"code:x": "0123456789ab"}) raises ValueError("code_hashes keys must equal code_ids")；check_link_consistency("linked", None, [], [], {"code:x": "0123456789ab"}) raises ValueError("linked requires targets and match_by")

### make_link
- 拿到：spec_id: str, spec_fqn: str, status: str, match_by: str | None, code_ids: list, file_refs: list, missing_files: list, spec_hash: str, code_hashes: dict
- 交出：dict
- 要做的事：returns a normalized Link; call `check_link_fields(spec_id, spec_fqn, status, match_by, code_ids, file_refs, missing_files, spec_hash, code_hashes)` first; then call `check_link_consistency(status, match_by, code_ids, file_refs, code_hashes)`; deduplicate and sort the three lists with `sorted(set(...))`; build the sorted hash dict with `sorted_hashes = {k: code_hashes[k] for k in sorted(code_hashes)}`; return `{"spec_id": spec_id, "spec_fqn": spec_fqn, "status": status, "match_by": match_by, "code_ids": sorted(set(code_ids)), "file_refs": sorted(set(file_refs)), "missing_files": sorted(set(missing_files)), "spec_hash": spec_hash, "code_hashes": sorted_hashes}`.
- 例子：make_link("spec:a", "a", "linked", "qualified", ["code:b", "code:a", "code:b"], [], [], "0123456789ab", {"code:b": "bbbbbbbbbbbb", "code:a": "aaaaaaaaaaaa"}) == {"spec_id": "spec:a", "spec_fqn": "a", "status": "linked", "match_by": "qualified", "code_ids": ["code:a", "code:b"], "file_refs": [], "missing_files": [], "spec_hash": "0123456789ab", "code_hashes": {"code:a": "aaaaaaaaaaaa", "code:b": "bbbbbbbbbbbb"}}；make_link("spec:a", "a", "missing_ref", None, [], [], ["z.py", "y.py", "z.py"], "0123456789ab", {}) == {"spec_id": "spec:a", "spec_fqn": "a", "status": "missing_ref", "match_by": None, "code_ids": [], "file_refs": [], "missing_files": ["y.py", "z.py"], "spec_hash": "0123456789ab", "code_hashes": {}}；make_link("spec:a", "a", "linked", None, ["code:f"], [], [], "0123456789ab", {"code:f": "0123456789ab"}) raises ValueError("linked requires targets and match_by")；make_link("spec:a", "a", "linked", "qualified", ["code:f"], [], [], "bad", {"code:f": "0123456789ab"}) raises ValueError("invalid link fields")

### is_packet_part
- 拿到：part: object
- 交出：bool
- 要做的事：`part` is expected to be a dict but may be None or any type; return `isinstance(part, dict) and is_nonempty_str(part.get("id")) and isinstance(part.get("physical"), dict) and isinstance(part.get("logical"), dict)`; Python's `and` short-circuits so `.get` is only called on a dict; never raise.
- 例子：is_packet_part({"id": "spec:a", "physical": {}, "logical": {}}) == True；is_packet_part({"id": "", "physical": {}, "logical": {}}) == False；is_packet_part({"id": "spec:a", "physical": None, "logical": {}}) == False；is_packet_part({"id": "spec:a", "physical": {}}) == False；is_packet_part(None) == False

### is_code_entry
- 拿到：entry: object
- 交出：bool
- 要做的事：`entry` is expected to be a 2-element tuple or a 2-element list (code_part dict and snippet str; lists are accepted for JSON compatibility) but may be None or any type; return `isinstance(entry, (tuple, list)) and len(entry) == 2 and is_packet_part(entry[0]) and isinstance(entry[1], str)`; call sibling `is_packet_part` instead of re-implementing the part check; `and` short-circuits so `len` and indexing only run on a tuple or list; a tuple or list of any other length returns False; never raise.
- 例子：is_code_entry(({"id": "code:f", "physical": {}, "logical": {}}, "def f(): pass")) == True；is_code_entry(({"id": "code:f", "physical": {}, "logical": {}}, "")) == True；is_code_entry([{"id": "code:f", "physical": {}, "logical": {}}, "x"]) == True；is_code_entry(({"id": "code:f", "physical": {}, "logical": {}},)) == False；is_code_entry([{"id": "code:f", "physical": {}, "logical": {}}, "x", "y"]) == False；is_code_entry(({"id": "code:f", "physical": {}, "logical": {}}, None)) == False；is_code_entry(({"id": "", "physical": {}, "logical": {}}, "x")) == False；is_code_entry("ab") == False；is_code_entry(None) == False

### make_packet
- 拿到：spec_part: dict, spec_snippet: str, code_entries: list, match_by: str | None, reason: str
- 交出：dict
- 要做的事：returns a SARIF-compatible Packet; `code_entries` is a list of 2-tuples (code_part dict and snippet str); build `ok = [reason in PACKET_REASONS, match_by in MATCH_BYS, is_packet_part(spec_part), isinstance(spec_snippet, str), isinstance(code_entries, list)]`; if `not all(ok)` raise `ValueError("invalid packet")`; if `not all(is_code_entry(e) for e in code_entries)` raise `ValueError("invalid packet")`; build `related` with the comprehension `[{"id": p["id"], "physical": p["physical"], "logical": p["logical"], "snippet": s} for p, s in code_entries]`, then `related_sorted = sorted(related, key=lambda r: r["id"])`, which is stable when ids are equal; return `{"spec_id": spec_part["id"], "match_by": match_by, "reason": reason, "location": {"physical": spec_part["physical"], "logical": spec_part["logical"], "snippet": spec_snippet}, "relatedLocations": related_sorted}`.
- 例子：make_packet({"id": "spec:a", "physical": {"uri": "a.md"}, "logical": {"fqn": "a"}}, "rule text", [({"id": "code:z", "physical": {"uri": "z.py"}, "logical": {"fqn": "z"}}, "zz"), ({"id": "code:b", "physical": {"uri": "b.py"}, "logical": {"fqn": "b"}}, "bb")], "qualified", "suspect_code") == {"spec_id": "spec:a", "match_by": "qualified", "reason": "suspect_code", "location": {"physical": {"uri": "a.md"}, "logical": {"fqn": "a"}, "snippet": "rule text"}, "relatedLocations": [{"id": "code:b", "physical": {"uri": "b.py"}, "logical": {"fqn": "b"}, "snippet": "bb"}, {"id": "code:z", "physical": {"uri": "z.py"}, "logical": {"fqn": "z"}, "snippet": "zz"}]}；make_packet({"id": "spec:a", "physical": {}, "logical": {}}, "", [], None, "initial") == {"spec_id": "spec:a", "match_by": None, "reason": "initial", "location": {"physical": {}, "logical": {}, "snippet": ""}, "relatedLocations": []}；make_packet({"id": "spec:a", "physical": {}, "logical": {}}, "", [], None, "clean") raises ValueError("invalid packet")；make_packet({"id": "spec:a", "physical": {}, "logical": {}}, "", [], "guess", "initial") raises ValueError("invalid packet")；make_packet(None, "", [], None, "initial") raises ValueError("invalid packet")；make_packet({"id": "spec:a", "physical": {}, "logical": {}}, None, [], None, "initial") raises ValueError("invalid packet")；make_packet({"id": "spec:a", "physical": {}, "logical": {}}, "", [({"id": "code:f", "physical": {}, "logical": {}}, 1)], None, "initial") raises ValueError("invalid packet")；make_packet({"id": "spec:a", "physical": {}, "logical": {}}, "", None, None, "initial") raises ValueError("invalid packet")

## Requirement Coverage
- 1: is_valid_hash, norm_hash (FINE_MAX_LINES constant in import.txt, consumed by make_part)
- 2: disambiguate_fqns, check_fqn_items, is_nonempty_str
- 3: make_part, check_part_lines, check_part_fields, is_line_int, is_nonempty_str, is_str_list, is_valid_hash
- 4: make_link, check_link_fields, check_link_consistency, is_nonempty_str, is_str_list, is_valid_hash
- 5: make_packet, is_packet_part, is_code_entry, is_nonempty_str
