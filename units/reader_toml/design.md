# reader_toml Design

A pure TOML config Format Reader. It does no disk I/O, makes no LLM calls, and uses only `re` and `model`.
All shared regexes and constants live in `import.txt`: `TOML_SECTION_RE`, `TOML_KEY_RE`, `TOML_COMMENT_RE`, `TOML_NUMBER_RE` and `TOML_DEFAULT_SECTION`.
No function returns a `set`. Every list is a `list`.

Data flow:
`parse_config_toml` → `toml_entries` (uses `toml_strip_comment`, `toml_section`) → `toml_assign_fqns` (uses `toml_base_fqn`, `disambiguate_fqns`) → `toml_entry_part` (uses `toml_defs`, `toml_literals`, `norm_hash`, `make_part`).

Dry run, end to end:
- Input: `uri="pyproject.toml"`, `text="[tool.x]\nmax-size = 10 # bytes\n"`.
- Line 1 is the section line and sets `section="tool.x"`.
- Line 2 becomes `code_line="max-size = 10"` after the comment is stripped, with `key="max-size"` and `value="10"`.
- `base_fqn="pyproject.toml::[tool.x].max-size"`
- `defs=["max-size","max_size"]`
- `literals=["10"]`
- `context_path=["pyproject.toml","[tool.x]"]`
- `content_hash=norm_hash("max-size = 10")`
- Line numbers are 1-based and taken from the original text. All four line fields are 2.

### toml_strip_comment
- 拿到：line: str
- 交出：str
- 要做的事：Use `TOML_COMMENT_RE.sub(repl, line)` instead of a hand-written character state machine. `repl(m)` returns `""` when `m.group(0)` starts with `"#"`. Otherwise it returns `m.group(0)` unchanged, which keeps strings in single or double quotes as they are, including any `#` and `\"` inside them. Call `.strip()` on the result to remove leading and trailing whitespace. A line that is blank or holds only a comment returns `""`. An unclosed quote does not match the string pattern, so a later `#` is still treated as a comment. Return the stripped string.
- 例子：`'a = 1 # c'` → `'a = 1'`; `'url = "x#y" # c'` → `'url = "x#y"'`; `'s = "a\\"#b" # c'` (the value is `"a\"#b"`) → `'s = "a\\"#b"'`; `"t = 'p#q'"` → `"t = 'p#q'"`; `'# only comment'` → `''`; `'   '` → `''`; `''` → `''`

### toml_section
- 拿到：line: str (already comment-stripped and trimmed)
- 交出：str | None
- 要做的事：Run `m = TOML_SECTION_RE.match(line)`. If `m` is None, return None. Otherwise return `m.group(1)`. The same rule covers both `[x]` and `[[x]]`. Quotes and dots in the name are kept as they appear.
- 例子：`'[tool.poetry]'` → `'tool.poetry'`; `'[[bin]]'` → `'bin'`; `'[ package ]'` → `'package'`; `'name = "x"'` → None; `''` → None

### toml_entries
- 拿到：text: str
- 交出：list[dict]. Each dict has exactly the keys `"line"` (int, 1-based), `"section"` (str), `"key"` (str), `"code_line"` (str) and `"value"` (str).
- 要做的事：Start with `section = TOML_DEFAULT_SECTION` (`"root"`) and `out = []`. Loop `for line_no, raw in enumerate(text.splitlines(), start=1)`. On each line, run `s = toml_strip_comment(raw)`. If `s == ""`, `continue`, which skips blank lines and comment lines. Run `sec = toml_section(s)`. If `sec is not None`, set `section = sec` and `continue`. Run `m = TOML_KEY_RE.match(s)`. If `m` matches, append `{"line": line_no, "section": section, "key": m.group(1), "code_line": s, "value": m.group(2)}`. Any other line is ignored. Return `out` in source order.
- 例子：`'a = 1\n[s]\n# c\n\nb-c = "x" # z\n'` → `[{"line":1,"section":"root","key":"a","code_line":"a = 1","value":"1"},{"line":5,"section":"s","key":"b-c","code_line":"b-c = \"x\"","value":"\"x\""}]`; `''` → `[]`; `'[[bin]]\nname = "z"'` → `[{"line":2,"section":"bin","key":"name","code_line":"name = \"z\"","value":"\"z\""}]`; `'"quoted" = 1'` → `[]`

### toml_base_fqn
- 拿到：uri: str, section: str, key: str
- 交出：str
- 要做的事：Build `f"{uri}::[{section}].{key}"`. Then call `.replace("#", "")` on the whole string so that no `#` remains. `#` is reserved for the ordinal suffix that disambiguation adds. Return the result.
- 例子：`("Cargo.toml","package","version")` → `"Cargo.toml::[package].version"`; `("p.toml","root","a")` → `"p.toml::[root].a"`; `("p.toml","a#b","k")` → `"p.toml::[ab].k"`

### toml_defs
- 拿到：key: str
- 交出：list[str]
- 要做的事：Return `sorted({key, key.replace("-", "_")})`. The set removes the duplicate when the key has no `-`. The result is a sorted list.
- 例子：`"max-size"` → `["max-size","max_size"]`; `"name"` → `["name"]`; `"a_b"` → `["a_b"]`

### toml_literals
- 拿到：value: str
- 交出：list[str]
- 要做的事：Run `nums = TOML_NUMBER_RE.findall(value)`. Return `sorted(set(nums))[:5]`. The sort is plain string sort, not numeric. Duplicates are removed and at most 5 items are kept.
- 例子：`"10"` → `["10"]`; `'"0.1.0"'` → `["0.1.0"]`; `"[3, 1, 3, 20]"` → `["1","20","3"]`; `'"abc"'` → `[]`; `"[1,2,3,4,5,6,7]"` → `["1","2","3","4","5"]`

### toml_assign_fqns
- 拿到：bases: list[str]
- 交出：dict with keys `"fqns"` (list[str], same length and order as `bases`) and `"duplicates"` (the value returned by `disambiguate_fqns`)
- 要做的事：Call `res = disambiguate_fqns([{"base_fqn": b} for b in bases])`. Get the final fqns as follows. If `"fqns"` is in `res`, use `list(res["fqns"])`. Otherwise, if `"items"` is in `res`, use `[it.get("fqn", it["base_fqn"]) for it in res["items"]]`. Otherwise use `list(bases)`. Get duplicates with `res.get("duplicates", {})`. Return `{"fqns": fqns, "duplicates": duplicates}`. Do not re-implement the `#2`/`#3` ordinal logic here; `disambiguate_fqns` owns it.
- 例子：`[]` → `{"fqns": [], "duplicates": {}}`; `["p::[root].a","p::[s].b"]` → `{"fqns": ["p::[root].a","p::[s].b"], "duplicates": {}}`; a list holding the same base twice → `"fqns"` has 2 entries, the second with model's ordinal suffix (for example `"p::[bin].name#2"`), and `"duplicates"` is non-empty

### toml_entry_part
- 拿到：uri: str, fqn: str, entry: dict (an item from `toml_entries`)
- 交出：dict (the Part from `make_part`)
- 要做的事：Set `n = entry["line"]`. Call `make_part(side="code", uri=uri, fqn=fqn, kind="config_key", start_line=n, end_line=n, enclosing_start=n, enclosing_end=n, context_path=[uri, f"[{entry['section']}]"], anchors={"defs": toml_defs(entry["key"]), "literals": toml_literals(entry["value"])}, content_hash=norm_hash(entry["code_line"]), section_role="active", file_role="active_code")`. Return its result as it is.
- 例子：`("pyproject.toml","pyproject.toml::[tool.x].max-size",{"line":2,"section":"tool.x","key":"max-size","code_line":"max-size = 10","value":"10"})` → the Part has `side="code"`, `kind="config_key"`, all 4 line fields `= 2`, `context_path=["pyproject.toml","[tool.x]"]`, `anchors={"defs":["max-size","max_size"],"literals":["10"]}` and `content_hash=norm_hash("max-size = 10")`

### parse_config_toml
- 拿到：uri: str | None, text: str | None
- 交出：dict with exactly the keys `"parts"` (list[dict]) and `"duplicates"`
- 要做的事：
  - Validate `uri` first. If `not isinstance(uri, str) or uri == ""`, raise `ValueError("uri must be a non-empty str")`.
  - Then validate `text`. If `not isinstance(text, str)`, raise `ValueError("text must be a str")`.
  - Call `entries = toml_entries(text)`.
  - Build `bases = [toml_base_fqn(uri, e["section"], e["key"]) for e in entries]`.
  - Call `res = toml_assign_fqns(bases)`.
  - Build `parts = [toml_entry_part(uri, f, e) for f, e in zip(res["fqns"], entries)]` with a comprehension, not a manual loop.
  - Return `{"parts": parts, "duplicates": res["duplicates"]}`.
- 例子：`(None,"a=1")` → raises `ValueError("uri must be a non-empty str")`; `("","a=1")` → raises `ValueError("uri must be a non-empty str")`; `("p.toml",None)` → raises `ValueError("text must be a str")`; `("p.toml","")` → `{"parts": [], "duplicates": {}}`; `("pyproject.toml","[tool.x]\nmax-size = 10 # bytes\n")` → 1 Part with fqn `"pyproject.toml::[tool.x].max-size"` and line 2, and `"duplicates": {}`

## Requirement Coverage
- 1: parse_config_toml, toml_entries, toml_strip_comment, toml_section, toml_base_fqn, toml_defs, toml_literals, toml_assign_fqns, toml_entry_part
  - Input validation and the `ValueError` cases: parse_config_toml
  - Section tracking (default `"root"`, `[x]`/`[[x]]`), skipping blank and comment lines, `key = value` matching: toml_entries, toml_section
  - Stripping inline `#` comments outside quotes, including escaped `\"`: toml_strip_comment
  - `base_fqn` with `#` removed: toml_base_fqn
  - `defs`: toml_defs
  - `literals = sorted(set(numbers))[:5]`: toml_literals
  - `content_hash = norm_hash(code_line)` and `context_path = [uri, "[section]"]`: toml_entry_part
  - `disambiguate_fqns` and `duplicates`: toml_assign_fqns
  - Calling `make_part` with the exact kwargs: toml_entry_part
  - Return shape `{"parts", "duplicates"}`: parse_config_toml
