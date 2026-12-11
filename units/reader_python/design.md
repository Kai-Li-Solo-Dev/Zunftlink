# reader_python Design

Pure, deterministic Python AST Format Reader. Zero disk I/O, zero LLM, stdlib only (`ast`, `re`) plus `model` (`norm_hash`, `disambiguate_fqns`, `make_part`). All shared constants (`PY_NUM_PATTERN`, `PY_CONST_PREFIXES`, `PY_MAX_LITERALS`) live in `import.txt`. No function ever returns a Python `set`; every list output is a `list`.

## Data flow (dry run)

Input: `uri="a.py"`, `text="X = 10\n\ndef f():\n    return 2\n"`.

1. `parse_python` validates the inputs, calls `ast.parse(text)` and then `py_collect_items(uri, tree)`.
2. `py_collect_items` walks `tree.body`:
   - `X = 10`: `py_top_item` gives `{"kind": "constant", "base_fqn": "a.py::X", "defs": ["X"], "context_path": ["a.py", "X"], "start": 1, "end": 1}`.
   - `def f()`: `py_top_item` gives `{"kind": "function", "base_fqn": "a.py::f", "defs": ["f"], "context_path": ["a.py", "f"], "start": 3, "end": 4}`.
3. `lines = text.splitlines()` gives `["X = 10", "", "def f():", "    return 2"]`.
4. `disambiguate_fqns([{"base_fqn": "a.py::X"}, {"base_fqn": "a.py::f"}])` returns fqns `["a.py::X", "a.py::f"]`.
5. `py_build_part` for X:
   - snippet `"X = 10"`, literals `["10"]`, hash `norm_hash("X = 10")`.
   - It calls `make_part(side="code", uri="a.py", fqn="a.py::X", kind="constant", start_line=1, end_line=1, enclosing_start=1, enclosing_end=1, context_path=["a.py","X"], anchors={"defs":["X"],"literals":["10"]}, content_hash=..., section_role="active", file_role="active_code")`.
6. `py_build_part` for f:
   - snippet `"def f():\n    return 2"`, literals `["2"]`.
   - `start_line=3, end_line=3, enclosing_start=3, enclosing_end=4`.
7. The result is `{"parts": [part_X, part_f], "duplicates": res["duplicates"]}`.

Line numbers stay 1-based everywhere. Snippet extraction is the only place that converts to 0-based slicing (`lines[start-1:end]`).

## Functions

### py_is_dunder
- 拿到：name: str
- 交出：bool
- 要做的事：return the single boolean expression `name.startswith("__") and name.endswith("__")`; no other logic.
- 例子：`py_is_dunder("__init__")` → `True`; `py_is_dunder("run")` → `False`; `py_is_dunder("__private")` → `False`; `py_is_dunder("")` → `False`

### py_is_const_name
- 拿到：name: str
- 交出：bool
- 要做的事：
  - return `name.isupper() or name.startswith(PY_CONST_PREFIXES)`;
  - `PY_CONST_PREFIXES` is the tuple from `import.txt`, so `str.startswith(tuple)` replaces any loop or if/elif chain;
  - no other logic.
- 例子：`py_is_const_name("MAX_SIZE")` → `True`; `py_is_const_name("DEFAULT_map")` → `True`; `py_is_const_name("VALID_kinds")` → `True`; `py_is_const_name("FACTORY_x")` → `True`; `py_is_const_name("helper")` → `False`; `py_is_const_name("_")` → `False`

### py_assign_name
- 拿到：node: ast.AST | str | None
- 交出：str | None
- 要做的事：
  - **str input.** If `isinstance(node, str)`:
    - `try: node = next(iter(ast.parse(node).body), None)`;
    - `except SyntaxError: return None`;
    - `next(iter(...), None)` turns an empty body into `None` without an extra branch.
  - **AnnAssign.** If `isinstance(node, ast.AnnAssign)`, set `targets = [node.target]`.
  - **Assign.** `elif isinstance(node, ast.Assign)`, set `targets = node.targets`.
  - **Anything else.** `else: return None`. This covers `None`, `del x`, `pass` and expressions. `ast.Delete` also has `.targets`, so it must not reach the next step.
  - **Name check.** If `list(map(type, targets)) == [ast.Name]`, return `targets[0].id`. That one list comparison checks "exactly one target, and it is an `ast.Name`" with no `and` chain.
  - Otherwise return `None`.
  - Total decision points: 4 (CCN 5).
- 例子：
  - node of `x: int = 1` → `"x"`
  - `"x: int = 1"` → `"x"`
  - node of `y = 2` → `"y"`
  - `"y = 2"` → `"y"`
  - `"a = b = 3"` → `None`
  - `"a, b = 1, 2"` → `None`
  - `"self.z = 1"` → `None`
  - `"self.z: int = 1"` → `None`
  - `"del x"` → `None`
  - `"pass"` → `None`
  - `""` → `None`
  - `"x = ("` → `None`
  - `None` → `None`

### py_dict_keys
- 拿到：value: ast.AST | str | None
- 交出：list[str]
- 要做的事：
  - **str input.** If `isinstance(value, str)`:
    - `try: value = ast.parse(value, mode="eval").body`;
    - `except SyntaxError: return []`. An empty string or a statement such as `"X = {}"` raises SyntaxError in eval mode.
  - If `not isinstance(value, ast.Dict)`, return `[]`. This includes `None`, lists and other expressions.
  - **Collect key strings.** `strs = [k.value for k in value.keys if type(getattr(k, "value", None)) is str]`.
    - `k` is `None` for `**spread` entries, and `getattr(None, "value", None)` is `None`, so spreads are rejected.
    - Non-str constants such as `4` are rejected.
    - Non-Constant keys such as `ast.Name` have no `.value`, or a non-str one, so they are rejected too.
  - **Return.** `sorted(set(filter(str.isidentifier, strs)))`. This is a list, never a set.
  - Total decision points: 5 (CCN 6).
- 例子：
  - `'{"beta": 1, "alpha": 2, "b-c": 3, 4: 5, **other}'` → `["alpha", "beta"]`
  - the same as an `ast.Dict` node → `["alpha", "beta"]`
  - `'{"a": 1, "a": 2}'` → `["a"]`
  - `'{k: 1}'` → `[]`
  - `"[1, 2]"` → `[]`
  - `"{}"` → `[]`
  - `""` → `[]`
  - `"{"` → `[]`
  - `"X = {}"` → `[]`
  - `None` → `[]`

### py_snippet
- 拿到：lines: list[str], start: int, end: int
- 交出：str
- 要做的事：return `"\n".join(lines[start - 1:end])`. `start` and `end` are 1-based inclusive line numbers, and this is the only 1-based to 0-based conversion. No validation.
- 例子：
  - `py_snippet(["a", "b", "c"], 2, 3)` → `"b\nc"`
  - `py_snippet(["a"], 1, 1)` → `"a"`
  - `py_snippet([], 1, 1)` → `""`

### py_literals
- 拿到：snippet: str
- 交出：list[str]
- 要做的事：
  - `nums = re.findall(PY_NUM_PATTERN, snippet)`;
  - return `sorted(set(nums))[:PY_MAX_LITERALS]`;
  - sorting is plain string (lexicographic) order, not numeric.
- 例子：
  - `py_literals("x = 10\ny = 2\nz = 10")` → `["10", "2"]`
  - `py_literals("rate = 2.5")` → `["2.5"]`
  - `py_literals("v1 = abc")` → `[]` (the `1` in `v1` is not word-bounded)
  - `py_literals("")` → `[]`
  - a snippet containing `0 1 2 3 4 5 6 7 8 9 10 11 12 13` → `["0", "1", "10", "11", "12", "13", "2", "3", "4", "5", "6", "7"]`

### py_make_item
- 拿到：kind: str, base_fqn: str, defs: list[str], context_path: list[str], node: ast.AST | str
- 交出：dict
- 要做的事：
  - **str input.** If `isinstance(node, str)`, set `node = ast.parse(node).body[0]`.
    - JSON test cases pass Python source strings for `node`.
    - A parsed string always starts at `lineno=1`.
    - Callers in this unit (`py_member_item`, `py_class_items`, `py_top_item`) always pass real AST nodes, so this branch only runs for direct string input.
  - **Return.** Return the dict literal `{"kind": kind, "base_fqn": base_fqn, "defs": defs, "context_path": context_path, "start": node.lineno, "end": node.end_lineno}`.
    - `kind`, `base_fqn`, `defs` and `context_path` pass through unchanged. `defs` is not re-sorted.
  - No other validation and no other keys.
  - Total decision points: 1 (CCN 2).
- 例子：
  - AST node with `lineno=3, end_lineno=4`: `py_make_item("function", "a.py::f", ["f"], ["a.py", "f"], node)` → `{"kind": "function", "base_fqn": "a.py::f", "defs": ["f"], "context_path": ["a.py", "f"], "start": 3, "end": 4}`
  - `py_make_item("function", "a.py::f", ["f"], ["a.py", "f"], "def f():\n    return 2")` → `{"kind": "function", "base_fqn": "a.py::f", "defs": ["f"], "context_path": ["a.py", "f"], "start": 1, "end": 2}`
  - `py_make_item("constant", "a.py::X", ["X"], ["a.py", "X"], "X = 10")` → `{"kind": "constant", "base_fqn": "a.py::X", "defs": ["X"], "context_path": ["a.py", "X"], "start": 1, "end": 1}`
  - `py_make_item("class", "a.py::E", ["E"], ["a.py", "E"], "class E:\n    pass\n")` → `{"kind": "class", "base_fqn": "a.py::E", "defs": ["E"], "context_path": ["a.py", "E"], "start": 1, "end": 2}`
  - `py_make_item("method", "a.py::A.run", ["A.run", "run"], ["a.py", "A", "run"], "def run(self): return 1")` → `{"kind": "method", "base_fqn": "a.py::A.run", "defs": ["A.run", "run"], "context_path": ["a.py", "A", "run"], "start": 1, "end": 1}`

### py_member_item
- 拿到：uri: str, cls: str, child: ast.AST | str | None
- 交出：dict | None
- 要做的事：
  - **str input.** If `isinstance(child, str)`:
    - `try: child = next(iter(ast.parse(child).body), None)`;
    - `except SyntaxError: return None`;
    - a parsed string starts at `lineno=1`.
  - **Method case.** If `isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))`:
    - if `py_is_dunder(child.name)`, return `None`;
    - otherwise `m = child.name` and return `py_make_item("method", f"{uri}::{cls}.{m}", sorted({f"{cls}.{m}", m}), [uri, cls, m], child)`.
  - **Attribute case.** Otherwise `a = py_assign_name(child)`:
    - if `a is None`, return `None`. This also covers `child is None`, docstrings and `pass`;
    - otherwise return `py_make_item("attribute", f"{uri}::{cls}.{a}", sorted({f"{cls}.{a}", a}), [uri, cls, a], child)`.
  - Dunder skipping applies to methods only, not attributes.
  - Total decision points: 5 (CCN 6).
- 例子：with `uri="a.py"`, `cls="A"`:
  - `"def run(self):\n    return 1"` → `{"kind": "method", "base_fqn": "a.py::A.run", "defs": ["A.run", "run"], "context_path": ["a.py", "A", "run"], "start": 1, "end": 2}`
  - `"async def go(self): pass"` → `{"kind": "method", "base_fqn": "a.py::A.go", "defs": ["A.go", "go"], "context_path": ["a.py", "A", "go"], "start": 1, "end": 1}`
  - `"def __init__(self): pass"` → `None`
  - `"n: int = 5"` → `{"kind": "attribute", "base_fqn": "a.py::A.n", "defs": ["A.n", "n"], "context_path": ["a.py", "A", "n"], "start": 1, "end": 1}`
  - `"__slots__ = ()"` → `{"kind": "attribute", "base_fqn": "a.py::A.__slots__", "defs": ["A.__slots__", "__slots__"], "context_path": ["a.py", "A", "__slots__"], "start": 1, "end": 1}`
  - `'"""docstring"""'` → `None`
  - `"pass"` → `None`
  - `""` → `None`
  - `"def (:"` → `None`
  - `None` → `None`

### py_class_items
- 拿到：uri: str, node: ast.ClassDef | str | None
- 交出：list[dict]
- 要做的事：
  - **str input.** If `isinstance(node, str)`:
    - `try: node = next(iter(ast.parse(node).body), None)`;
    - `except SyntaxError: return []`.
  - If `not isinstance(node, ast.ClassDef)`, return `[]`. This covers `None`, an empty body and non-class statements.
  - `cls = node.name`.
  - `items = [py_make_item("class", f"{uri}::{cls}", [cls], [uri, cls], node)]`.
  - **Members.** Loop `for child in node.body` in source order:
    - `it = py_member_item(uri, cls, child)`;
    - if `it is not None`, append it;
    - always pass the AST child node, never a string.
  - **Return.** Return `items`. The class item comes first, then members in source order. Nested classes are not recursed into.
  - Total decision points: 5 (CCN 6).
- 例子：with `uri="a.py"`:
  - `"class A:\n    n: int = 5\n    def __init__(self): pass\n    def run(self): return 1\n"` →
    `[{"kind": "class", "base_fqn": "a.py::A", "defs": ["A"], "context_path": ["a.py", "A"], "start": 1, "end": 4}, {"kind": "attribute", "base_fqn": "a.py::A.n", "defs": ["A.n", "n"], "context_path": ["a.py", "A", "n"], "start": 2, "end": 2}, {"kind": "method", "base_fqn": "a.py::A.run", "defs": ["A.run", "run"], "context_path": ["a.py", "A", "run"], "start": 4, "end": 4}]`
  - `"class E:\n    pass\n"` → `[{"kind": "class", "base_fqn": "a.py::E", "defs": ["E"], "context_path": ["a.py", "E"], "start": 1, "end": 2}]`
  - `"x = 1"` → `[]`
  - `""` → `[]`
  - `"class (:"` → `[]`
  - `None` → `[]`

### py_top_item
- 拿到：uri: str, node: ast.AST | str | None
- 交出：dict | None
- 要做的事：
  - **str input.** If `isinstance(node, str)`:
    - `try: node = next(iter(ast.parse(node).body), None)`;
    - `except SyntaxError: return None`.
  - **Function case.** If `isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))`, return `py_make_item("function", f"{uri}::{node.name}", [node.name], [uri, node.name], node)`. Top-level functions are NOT dunder-filtered.
  - **Non-Assign nodes.** If `not isinstance(node, ast.Assign)`, return `None`. This covers `None`, top-level `AnnAssign`, imports, expressions and `ClassDef`.
  - **Constant case.**
    - `name = py_assign_name(node)`;
    - if `not py_is_const_name(str(name))`, return `None`. `str(None)` is `"None"`, which is neither `isupper()` nor prefixed, so this one check replaces `name is None or not ...`;
    - otherwise `defs = sorted(set([name] + py_dict_keys(node.value)))` and return `py_make_item("constant", f"{uri}::{name}", defs, [uri, name], node)`.
  - Total decision points: 5 (CCN 6).
- 例子：with `uri="a.py"`:
  - `"X = 10"` → `{"kind": "constant", "base_fqn": "a.py::X", "defs": ["X"], "context_path": ["a.py", "X"], "start": 1, "end": 1}`
  - `'DEFAULT_MAP = {"alpha": 1, "b-c": 2, 3: 4}'` → `{"kind": "constant", "base_fqn": "a.py::DEFAULT_MAP", "defs": ["DEFAULT_MAP", "alpha"], "context_path": ["a.py", "DEFAULT_MAP"], "start": 1, "end": 1}`
  - `"def f():\n    return 2"` → `{"kind": "function", "base_fqn": "a.py::f", "defs": ["f"], "context_path": ["a.py", "f"], "start": 1, "end": 2}`
  - `"async def g(): ..."` → `{"kind": "function", "base_fqn": "a.py::g", "defs": ["g"], "context_path": ["a.py", "g"], "start": 1, "end": 1}`
  - `"def __main__(): pass"` → `{"kind": "function", "base_fqn": "a.py::__main__", "defs": ["__main__"], "context_path": ["a.py", "__main__"], "start": 1, "end": 1}`
  - `"helper = 1"` → `None`
  - `"X: int = 1"` → `None`
  - `"import os"` → `None`
  - `"A = B = 1"` → `None`
  - `"A, B = 1, 2"` → `None`
  - `"class C: pass"` → `None`
  - `""` → `None`
  - `"X = ("` → `None`
  - `None` → `None`

### py_collect_items
- 拿到：uri: str, tree: ast.Module | str
- 交出：list[dict]. Each element is an item dict with exactly six keys: `kind`, `base_fqn`, `defs`, `context_path`, `start`, `end`. `py_class_items` and `py_top_item` (via `py_make_item`) build every item; this function never builds one.
  - `kind`: str, one of `"function"`, `"class"`, `"method"`, `"attribute"`, `"constant"`;
  - `base_fqn`: str, the fqn before disambiguation, such as `"a.py::f"` or `"a.py::A.run"`;
  - `defs`: list[str], the definition names, sorted;
  - `context_path`: list[str], such as `["a.py", "f"]` or `["a.py", "A", "run"]`;
  - `start`: int, the 1-based `node.lineno`;
  - `end`: int, the 1-based `node.end_lineno`.
- 要做的事：
  - **str input.** If `isinstance(tree, str)`:
    - `try: tree = ast.parse(tree)`;
    - `except SyntaxError: return []`.
    - JSON test cases pass Python source strings for `tree`. `parse_python` always passes a real `ast.Module`.
  - `items = []`.
  - **Walk the body.** Loop `for node in tree.body` in source order:
    - if `isinstance(node, ast.ClassDef)`, call `items.extend(py_class_items(uri, node))`. This adds the class item and then its members.
    - else `it = py_top_item(uri, node)`, and `items.append(it)` only if `it is not None`.
    - Always pass the AST node itself, never a string.
  - **Return.** Return `items`. Item dicts pass through unchanged: no key is added, removed or renamed, and there is no re-sorting.
  - Total decision points: 5 (CCN 6).
- 例子：with `uri="a.py"`:
  - tree of `"X = 10\n\ndef f():\n    return 2\n"` → `[{"kind": "constant", "base_fqn": "a.py::X", "defs": ["X"], "context_path": ["a.py", "X"], "start": 1, "end": 1}, {"kind": "function", "base_fqn": "a.py::f", "defs": ["f"], "context_path": ["a.py", "f"], "start": 3, "end": 4}]`
  - the same source passed as the str `"X = 10\n\ndef f():\n    return 2\n"` → the same list as above.
  - `"class E:\n    pass\n"` → `[{"kind": "class", "base_fqn": "a.py::E", "defs": ["E"], "context_path": ["a.py", "E"], "start": 1, "end": 2}]`
  - `"class A:\n    def run(self): return 1\nY = 2\n"` → `[{"kind": "class", "base_fqn": "a.py::A", "defs": ["A"], "context_path": ["a.py", "A"], "start": 1, "end": 2}, {"kind": "method", "base_fqn": "a.py::A.run", "defs": ["A.run", "run"], "context_path": ["a.py", "A", "run"], "start": 2, "end": 2}, {"kind": "constant", "base_fqn": "a.py::Y", "defs": ["Y"], "context_path": ["a.py", "Y"], "start": 3, "end": 3}]`
  - `"helper = 1\n"` → `[]`
  - `"import os\n"` → `[]`
  - `""` → `[]`
  - `"def (:\n"` → `[]`

### py_build_part
- 拿到：uri: str, fqn: str, item: dict, lines: list[str]
- 交出：Part dict (keys: `id`, `side`, `file_role`, `section_role`, `granularity`, `physical`, `logical`, `anchors`, `hash`)
- 要做的事：
  - `s = item["start"]`; `e = item["end"]`;
  - `snippet = py_snippet(lines, s, e)`;
  - `literals = py_literals(snippet)`;
  - `content_hash = norm_hash(snippet)`;
  - return `make_part(side="code", uri=uri, fqn=fqn, kind=item["kind"], start_line=s, end_line=s, enclosing_start=s, enclosing_end=e, context_path=item["context_path"], anchors={"defs": item["defs"], "literals": literals}, content_hash=content_hash, section_role="active", file_role="active_code")`;
  - `end_line` is deliberately `s`, because the anchor is the definition line and only the enclosing range spans to `e`.
- 例子：
  - With `uri="a.py"`, `fqn="a.py::f"`, `item={"kind": "function", "base_fqn": "a.py::f", "defs": ["f"], "context_path": ["a.py", "f"], "start": 3, "end": 4}` and `lines=["X = 10", "", "def f():", "    return 2"]`, this returns the `make_part` dict with:
    - `start_line=3`, `end_line=3`, `enclosing_start=3`, `enclosing_end=4`;
    - anchors `{"defs": ["f"], "literals": ["2"]}`;
    - `content_hash = norm_hash("def f():\n    return 2")`.
  - A one-line item gives `start=end=enclosing_start=enclosing_end`.

### parse_python
- 拿到：uri: str | None, text: str | None
- 交出：dict with keys `"parts"` (`list[dict]`, each Part having keys `id`, `side`, `file_role`, `section_role`, `granularity`, `physical`, `logical`, `anchors`, `hash`) and `"duplicates"` (`dict[str, int]`)
- 要做的事：
  1. If `not isinstance(uri, str) or uri == ""`, raise `ValueError("uri must be a non-empty str")`.
  2. If `not isinstance(text, str)`, raise `ValueError("text must be a str")`. The uri check comes first.
  3. `try: tree = ast.parse(text)`; on `except SyntaxError`, return `{"parts": [], "duplicates": {}}`.
  4. `items = py_collect_items(uri, tree)`.
  5. `lines = re.split(r"\r\n|\r|\n", text)`.
  6. Compute `res = disambiguate_fqns(list(map(lambda it: {"base_fqn": it["base_fqn"].replace("#", "")}, items)))` (note: `disambiguate_fqns([])` returns `{"fqns": [], "duplicates": {}}`, so no separate empty check is needed, and using `map` keeps control-flow paths <= 6).
  7. Compute `parts = list(map(lambda pair: py_build_part(uri, pair[0], pair[1], lines), zip(res["fqns"], items)))`.
  8. Return `{"parts": parts, "duplicates": res["duplicates"]}`.
- 例子：
  - `parse_python("a.py", "X = 10\n\ndef f():\n    return 2\n")` → `{"parts": [part_X, part_f], "duplicates": {}}`, where:
    - `part_X` has fqn `"a.py::X"`, kind `"constant"`, lines 1/1/1/1 and anchors `{"defs": ["X"], "literals": ["10"]}`;
    - `part_f` has fqn `"a.py::f"`, kind `"function"`, start/end 3/3, enclosing 3/4 and anchors `{"defs": ["f"], "literals": ["2"]}`.
  - `parse_python("a.py", "def (:\n")` → `{"parts": [], "duplicates": {}}`
  - `parse_python("a.py", "")` → `{"parts": [], "duplicates": {}}`
  - `parse_python("", "x = 1")` raises `ValueError("uri must be a non-empty str")`
  - `parse_python(None, "x = 1")` raises `ValueError("uri must be a non-empty str")`
  - `parse_python(5, "x = 1")` raises `ValueError("uri must be a non-empty str")`
  - `parse_python("a.py", None)` raises `ValueError("text must be a str")`
  - `parse_python("a.py", 3)` raises `ValueError("text must be a str")`

## Requirement Coverage
- 1: parse_python, py_collect_items, py_top_item, py_class_items, py_member_item, py_make_item, py_assign_name, py_is_dunder, py_is_const_name, py_dict_keys, py_build_part, py_snippet, py_literals
  - Input validation and the exact ValueError messages: parse_python
  - `ast.parse` with SyntaxError returning `{"parts": [], "duplicates": {}}`: parse_python
  - Source-order walk of `tree.body`: py_collect_items
  - Top-level FunctionDef/AsyncFunctionDef as kind="function": py_top_item
  - Top-level ClassDef as kind="class" plus its direct children: py_class_items
  - Methods with dunder skip, and the defs/context_path format: py_member_item, py_is_dunder
  - Class attributes from AnnAssign with a Name target, or a single-Name Assign: py_member_item, py_assign_name
  - Top-level constant Assign (isupper or the FACTORY_/VALID_/DEFAULT_ prefixes) plus identifier dict keys, sorted unique: py_top_item, py_is_const_name, py_dict_keys
  - Snippet from lineno..end_lineno: py_snippet
  - `literals = sorted(set(numbers))[:12]`: py_literals
  - `content_hash = norm_hash(snippet)`: py_build_part
  - `#` removal and `disambiguate_fqns`: parse_python
  - `make_part(...)` with side="code", section_role="active", file_role="active_code": py_build_part
  - Return `{"parts", "duplicates"}`: parse_python
