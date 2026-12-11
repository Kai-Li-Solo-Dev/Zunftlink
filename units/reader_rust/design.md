# reader_rust Design

Pure, deterministic Rust Format Reader. Zero disk I/O, zero LLM, stdlib `re` only plus `model` (`norm_hash`, `disambiguate_fqns`, `make_part`). Every shared regex/constant lives in `import.txt` with the `RS_` prefix. No function ever returns a Python `set`.

Line conventions: `lines = text.splitlines()`; internal indexes are **0-based**; Part line numbers are **1-based** (`s = start + 1`, `e = end + 1`). Conversion happens ONLY in `rs_decl_record`.

Scan state dict shared between `rs_scan` and `rs_scan_step`: `{"parent": str | None, "impl_end": int, "records": list}` (initial `{"parent": None, "impl_end": -1, "records": []}`).

Record dict (produced by `rs_decl_record`, consumed by `rs_record_part`) keys: `"base_fqn"`, `"kind"`, `"start_line"`, `"end_line"`, `"context_path"`, `"defs"`, `"literals"`, `"content_hash"`.

`disambiguate_fqns(items)` contract assumed: returns dict with `"fqns"` (list[str], same length and order as `items`) and `"duplicates"` (dict[str, int]).

### rs_check_inputs
- 拿到：uri: object (expected non-empty str; None / "" / int must raise), text: object (expected str; None / int must raise)
- 交出：None
- 要做的事：if `not isinstance(uri, str) or uri == ""` → `raise ValueError("uri must be a non-empty str")`; then if `not isinstance(text, str)` → `raise ValueError("text must be a str")`; otherwise return None. Two plain `if` statements, no else.
- 例子：rs_check_inputs("a.rs", "") → None；rs_check_inputs("", "x") → raises ValueError("uri must be a non-empty str")；rs_check_inputs(None, "x") → raises ValueError("uri must be a non-empty str")；rs_check_inputs(5, "x") → raises ValueError("uri must be a non-empty str")；rs_check_inputs("a.rs", None) → raises ValueError("text must be a str")；rs_check_inputs("a.rs", 3) → raises ValueError("text must be a str")

### rs_strip_generics
- 拿到：s: str
- 交出：str
- 要做的事：remove every character inside angle brackets (including the brackets), supporting nesting; use a single `for ch in s` loop with an int `depth = 0` and a list `out`: if `ch == "<"` → `depth += 1`; elif `ch == ">" and depth > 0` → `depth -= 1`; elif `depth == 0` → `out.append(ch)`; return `"".join(out)` (do NOT strip whitespace here).
- 例子：rs_strip_generics("Wrapper<T>") → "Wrapper"；rs_strip_generics("<T> Display for Wrapper<T>") → " Display for Wrapper"；rs_strip_generics("Map<K, Vec<V>>") → "Map"；rs_strip_generics("Plain") → "Plain"；rs_strip_generics("") → ""

### rs_impl_parent
- 拿到：line: str
- 交出：str | None
- 要做的事：`m = RS_IMPL_RE.match(line)`; if no match return None; `rest = m.group(1).split("{")[0]`; `rest = RS_WHERE_RE.split(rest)[0]`; `rest = rs_strip_generics(rest).strip()` (call the sibling, do not re-implement); `pieces = RS_FOR_RE.split(rest, maxsplit=1)`; if `len(pieces) == 2` → return `f"{pieces[1].strip()}<{pieces[0].strip()}>"` (i.e. `Type<Trait>`); else return `rest` if `rest` is non-empty, otherwise None.
- 例子：rs_impl_parent("impl<T> Display for Wrapper<T> {") → "Wrapper<Display>"；rs_impl_parent("impl Foo {") → "Foo"；rs_impl_parent("impl<T> Stack<T> where T: Clone {") → "Stack"；rs_impl_parent("unsafe impl Send for Ptr {}") → "Ptr<Send>"；rs_impl_parent("impl fmt::Debug for Bar {") → "Bar<fmt::Debug>"；rs_impl_parent("fn foo() -> impl Iterator {") → None；rs_impl_parent("") → None；rs_impl_parent("impl {") → None

### rs_match_decl
- 拿到：line: str
- 交出：tuple[str, str] | None
- 要做的事：`m = RS_DECL_RE.match(line)`; if no match return None; else return `(m.group(1), m.group(2))` i.e. `(kind, name)` where kind is one of "fn"/"struct"/"enum"/"const" (modifiers `pub`, `pub(...)`, `async`, `unsafe`, and `const` before `fn` are already handled by the regex; `const fn x` yields kind "fn").
- 例子：rs_match_decl("pub struct Foo {") → ("struct", "Foo")；rs_match_decl("    pub(crate) async fn load(x: u8) {") → ("fn", "load")；rs_match_decl("const MAX: usize = 10;") → ("const", "MAX")；rs_match_decl("pub const fn new() -> Self {") → ("fn", "new")；rs_match_decl("enum Mode { A, B }") → ("enum", "Mode")；rs_match_decl("let x = 5;") → None；rs_match_decl("") → None

### rs_block_end
- 拿到：lines: list[str], start: int
- 交出：int
- 要做的事：find the 0-based index of the line that ends the item starting at `lines[start]`; `depth = 0`, `seen = False`; loop `for idx in range(start, len(lines))`: `line = lines[idx]`; if `not seen and "{" not in line` → if `";" in line` return `idx` (semicolon-terminated item), otherwise `continue` to the next line (so an attribute line like `#[cfg(test)]` with neither `{` nor `;` advances into the following `mod tests { ... }` block); otherwise set `seen = True`, `depth += line.count("{") - line.count("}")`, and if `depth <= 0` return `idx`; after the loop (never balanced) return `len(lines) - 1`.
- 例子：rs_block_end(["pub struct Foo {", "    x: u32,", "}"], 0) → 2；rs_block_end(["fn f() { 1 }"], 0) → 0；rs_block_end(["const MAX: usize = 10;"], 0) → 0；rs_block_end(["#[cfg(test)]", "mod tests {", "    fn h() {}", "}"], 0) → 3；rs_block_end(["const P: Pt = Pt { x: 1 };"], 0) → 0；rs_block_end(["fn open() {", "    1"], 0) → 1；rs_block_end(["a", "b"], 1) → 1

### rs_numbers
- 拿到：snippet: str
- 交出：list[str]
- 要做的事：return `sorted(set(RS_NUM_RE.findall(snippet)))[:RS_MAX_LITERALS]` — a list of unique numeric-literal strings sorted lexicographically as strings (so "10" sorts before "9"), truncated to the first 12; one expression, no loop.
- 例子：rs_numbers("fn f() -> u8 { 42 }") → ["42"]；rs_numbers("const A: [u8; 9] = 10;") → ["10", "9"]；rs_numbers("x = 1.5 + 1.5") → ["1.5"]；rs_numbers("struct Foo { x: u32 }") → []；rs_numbers("") → []

### rs_decl_record
- 拿到：uri: str, parent: str | None, kind: str, name: str, lines: list[str], start: int, end: int
- 交出：dict
- 要做的事：`snippet = "\n".join(lines[start:end + 1])`; use one `if parent:` / `else:` block — inside impl: `base = f"{uri}::{parent}::{name}"`, `defs = sorted({f"{parent}::{name}", name})`, `ctx = [uri, parent, name]`; else: `base = f"{uri}::{name}"`, `defs = [name]`, `ctx = [uri, name]`; then `base = base.replace("#", "")`; return dict `{"base_fqn": base, "kind": kind, "start_line": start + 1, "end_line": end + 1, "context_path": ctx, "defs": defs, "literals": rs_numbers(snippet), "content_hash": norm_hash(snippet)}` (call sibling `rs_numbers` and model `norm_hash`; `defs` is a list, never a set).
- 例子：rs_decl_record("a.rs", None, "struct", "Foo", ["pub struct Foo {", "    x: u32,", "}"], 0, 2) → {"base_fqn": "a.rs::Foo", "kind": "struct", "start_line": 1, "end_line": 3, "context_path": ["a.rs", "Foo"], "defs": ["Foo"], "literals": [], "content_hash": norm_hash("pub struct Foo {\n    x: u32,\n}")}；rs_decl_record("a.rs", "Wrapper<Display>", "fn", "fmt", ["impl<T> Display for Wrapper<T> {", "    fn fmt(&self) -> u8 { 42 }", "}"], 1, 1) → {"base_fqn": "a.rs::Wrapper<Display>::fmt", "kind": "fn", "start_line": 2, "end_line": 2, "context_path": ["a.rs", "Wrapper<Display>", "fmt"], "defs": ["Wrapper<Display>::fmt", "fmt"], "literals": ["42"], "content_hash": norm_hash("    fn fmt(&self) -> u8 { 42 }")}；rs_decl_record("x#y.rs", None, "const", "MAX", ["const MAX: u8 = 10;"], 0, 0) → base_fqn "xy.rs::MAX", context_path ["x#y.rs", "MAX"], literals ["10"]

### rs_scan_step
- 拿到：uri: str, lines: list[str], i: int, state: dict
- 交出：int
- 要做的事：process `line = lines[i]` and return the next index to scan, mutating `state` (`{"parent", "impl_end", "records"}`); use flat early-return `if` statements only (no `and`/`or` operators, no nested `if`) so control flow stays at 6 paths or fewer; step 1: if `line.strip().startswith(RS_CFG_TEST)` → return `rs_block_end(lines, i) + 1` (skip the whole brace-balanced test block); step 2: `parent = rs_impl_parent(line)`; if `parent is not None` → set `state["parent"] = parent`, `state["impl_end"] = rs_block_end(lines, i)`, return `i + 1` (do NOT skip the impl body); step 3: `decl = rs_match_decl(line)`; if `decl is None` → return `i + 1`; step 4: `kind, name = decl`; `end = rs_block_end(lines, i)`; `is_test = (kind, name[:5]) == ("fn", "test_")` (single tuple comparison instead of `kind == "fn" and name.startswith("test_")`, which avoids an extra boolean branch); if `not is_test` → `cur = state["parent"] if i <= state["impl_end"] else None` and append `rs_decl_record(uri, cur, kind, name, lines, i, end)` to `state["records"]`; step 5: return `end + 1` (skip the declaration body, so nested items are not re-scanned). Call siblings `rs_block_end`, `rs_impl_parent`, `rs_match_decl`, `rs_decl_record`; never re-implement brace matching.
- 例子：rs_scan_step("a.rs", ["#[cfg(test)]", "mod tests {", "    fn h() {}", "}"], 0, {"parent": None, "impl_end": -1, "records": []}) → 4 (records stays [])；rs_scan_step("a.rs", ["impl Foo {", "    fn a() {}", "}"], 0, st) → 1 and st["parent"] == "Foo", st["impl_end"] == 2；rs_scan_step("a.rs", ["fn test_a() {}"], 0, {"parent": None, "impl_end": -1, "records": []}) → 1 (records stays [])；rs_scan_step("a.rs", ["struct test_s;"], 0, {"parent": None, "impl_end": -1, "records": []}) → 1 and the appended record has base_fqn "a.rs::test_s" (only `fn test_*` is skipped)；rs_scan_step("a.rs", ["}"], 0, st) → 1 (no change)；rs_scan_step("a.rs", ["const M: u8 = 1;"], 0, {"parent": "Foo", "impl_end": -1, "records": []}) → 1 and the appended record has base_fqn "a.rs::M" (impl already ended, so parent is None)

### rs_scan
- 拿到：uri: str, text: str
- 交出：list[dict]
- 要做的事：`lines = text.splitlines()`; `state = {"parent": None, "impl_end": -1, "records": []}`; `i = 0`; repeat `while i < len(lines)`: `i = rs_scan_step(uri, lines, i, state)` (call sibling, never re-implement matching/skipping); after the loop return `state["records"]` (a plain list of record dicts in source order, each with keys "base_fqn", "kind", "start_line", "end_line", "context_path", "defs", "literals", "content_hash"; never a set).
- 例子：rs_scan("a.rs", "") → []；rs_scan("a.rs", "fn test_x() {}\n#[cfg(test)]\nmod t {\n}") → []；rs_scan("a.rs", "}") → []；rs_scan("a.rs", "struct S;\nfn go() { 3 }") → [{"base_fqn": "a.rs::S", "kind": "struct", "start_line": 1, "end_line": 1, "context_path": ["a.rs", "S"], "defs": ["S"], "literals": [], "content_hash": norm_hash("struct S;")}, {"base_fqn": "a.rs::go", "kind": "fn", "start_line": 2, "end_line": 2, "context_path": ["a.rs", "go"], "defs": ["go"], "literals": ["3"], "content_hash": norm_hash("fn go() { 3 }")}]；rs_scan("a.rs", "impl Foo {\n    fn a() {}\n}\nfn b() {}") → [{"base_fqn": "a.rs::Foo::a", "kind": "fn", "start_line": 2, "end_line": 2, "context_path": ["a.rs", "Foo", "a"], "defs": ["Foo::a", "a"], "literals": [], "content_hash": norm_hash("    fn a() {}")}, {"base_fqn": "a.rs::b", "kind": "fn", "start_line": 4, "end_line": 4, "context_path": ["a.rs", "b"], "defs": ["b"], "literals": [], "content_hash": norm_hash("fn b() {}")}]

### rs_record_part
- 拿到：uri: str, fqn: str, rec: dict
- 交出：Part dict (keys: `id`, `side`, `file_role`, `section_role`, `granularity`, `physical`, `logical`, `anchors`, `hash`)
- 要做的事：`s = rec["start_line"]`; `e = rec["end_line"]`; return exactly `make_part(side="code", uri=uri, fqn=fqn, kind=rec["kind"], start_line=s, end_line=s, enclosing_start=s, enclosing_end=e, context_path=rec["context_path"], anchors={"defs": rec["defs"], "literals": rec["literals"]}, content_hash=rec["content_hash"], section_role="active", file_role="active_code")`; no branches, no loops, no extra keys; the `fqn` argument (already disambiguated) is used instead of `rec["base_fqn"]`; `end_line` is `s` (declaration line), only `enclosing_end` is `e`; do not modify `rec`.
- 例子：rs_record_part("a.rs", "a.rs::Foo", {"base_fqn": "a.rs::Foo", "kind": "struct", "start_line": 1, "end_line": 3, "context_path": ["a.rs", "Foo"], "defs": ["Foo"], "literals": [], "content_hash": h}) → same dict as make_part(side="code", uri="a.rs", fqn="a.rs::Foo", kind="struct", start_line=1, end_line=1, enclosing_start=1, enclosing_end=3, context_path=["a.rs", "Foo"], anchors={"defs": ["Foo"], "literals": []}, content_hash=h, section_role="active", file_role="active_code")；rs_record_part("a.rs", "a.rs::M#2", {"base_fqn": "a.rs::M", "kind": "const", "start_line": 7, "end_line": 7, "context_path": ["a.rs", "M"], "defs": ["M"], "literals": ["1"], "content_hash": h}) → same dict as make_part(side="code", uri="a.rs", fqn="a.rs::M#2", kind="const", start_line=7, end_line=7, enclosing_start=7, enclosing_end=7, context_path=["a.rs", "M"], anchors={"defs": ["M"], "literals": ["1"]}, content_hash=h, section_role="active", file_role="active_code")

### parse_rust
- 拿到：uri: str | None, text: str | None (uri None / "" / non-str and text None / non-str must raise)
- 交出：dict（keys: "parts" list[dict] where each part is built via `make_part` with keys id, side, file_role, section_role, granularity, physical, logical, anchors, hash; "duplicates" dict[str, int]）
- 要做的事：call `rs_check_inputs(uri, text)` first (raises ValueError("uri must be a non-empty str") / ValueError("text must be a str")); `records = rs_scan(uri, text)`; if `not records` → return `{"parts": [], "duplicates": {}}`; `res = disambiguate_fqns([{"base_fqn": r["base_fqn"]} for r in records])`; `parts = [rs_record_part(uri, fqn, r) for r, fqn in zip(records, res["fqns"])]` (list comprehension, no explicit loop, keeps source order); return `{"parts": parts, "duplicates": res["duplicates"]}` (list and dict, never sets).
- 例子：parse_rust("a.rs", "") → {"parts": [], "duplicates": {}}；parse_rust("a.rs", "fn test_a() {}") → {"parts": [], "duplicates": {}}；parse_rust("a.rs", "#[cfg(test)]\nmod tests {\n    fn helper() {}\n}") → {"parts": [], "duplicates": {}}；parse_rust("", "fn a() {}") → raises ValueError("uri must be a non-empty str")；parse_rust(None, "x") → raises ValueError("uri must be a non-empty str")；parse_rust(7, "x") → raises ValueError("uri must be a non-empty str")；parse_rust("a.rs", None) → raises ValueError("text must be a str")；parse_rust("a.rs", 3) → raises ValueError("text must be a str")；parse_rust("a.rs", "pub struct Foo {\n    x: u32,\n}\nimpl<T> Display for Wrapper<T> {\n    fn fmt(&self) -> u8 { 42 }\n}\n#[cfg(test)]\nmod tests {\n    fn helper() {}\n}\nfn test_a() {}\nconst MAX: usize = 10;") → "duplicates" {} and 3 parts in order: (1) fqn "a.rs::Foo", kind "struct", start_line 1, end_line 1, enclosing_start 1, enclosing_end 3, context_path ["a.rs", "Foo"], anchors {"defs": ["Foo"], "literals": []}, content_hash norm_hash("pub struct Foo {\n    x: u32,\n}"); (2) fqn "a.rs::Wrapper<Display>::fmt", kind "fn", start_line 5, end_line 5, enclosing_start 5, enclosing_end 5, context_path ["a.rs", "Wrapper<Display>", "fmt"], anchors {"defs": ["Wrapper<Display>::fmt", "fmt"], "literals": ["42"]}, content_hash norm_hash("    fn fmt(&self) -> u8 { 42 }"); (3) fqn "a.rs::MAX", kind "const", start_line 12, end_line 12, enclosing_start 12, enclosing_end 12, context_path ["a.rs", "MAX"], anchors {"defs": ["MAX"], "literals": ["10"]}, content_hash norm_hash("const MAX: usize = 10;"); every part built via make_part with side "code", section_role "active", file_role "active_code"; `helper` and `test_a` are skipped

## Dry-run (end-to-end)
Input `uri="a.rs"`, text from the last `parse_rust` example (12 lines, 0-based idx 0–11):
- idx 0 `pub struct Foo {` → `rs_match_decl` → ("struct","Foo"); `rs_block_end` → 2; record start_line 1 / end_line 3; next idx 3.
- idx 3 `impl<T> Display for Wrapper<T> {` → `rs_impl_parent` → "Wrapper<Display>"; impl_end = `rs_block_end` → 5; next idx 4.
- idx 4 `fn fmt(...) -> u8 { 42 }` → end 4; 4 <= 5 so parent "Wrapper<Display>"; record line 5; literals ["42"]; next idx 5.
- idx 5 `}` → no match; idx 6 `#[cfg(test)]` → `rs_block_end` → 9; next idx 10.
- idx 10 `fn test_a() {}` → skipped (fn + `test_` prefix); next idx 11.
- idx 11 `const MAX: usize = 10;` → end 11 (`;` before any `{`); 11 > 5 so parent None; record line 12; literals ["10"].
- 0-based → 1-based conversion happens only in `rs_decl_record`; `rs_record_part` sets `end_line = start_line` and `enclosing_end = record end_line`.

## Shared Constants (defined in import.txt)
- `RS_CFG_TEST = "#[cfg(test)]"`
- `RS_MAX_LITERALS = 12`
- `RS_IMPL_RE = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:unsafe\s+)?impl\b(.*)$")`
- `RS_WHERE_RE = re.compile(r"\bwhere\b")`
- `RS_FOR_RE = re.compile(r"\s+for\s+")`
- `RS_DECL_RE = re.compile(r"^\s*(?:(?:pub(?:\([^)]*\))?|async|unsafe|const(?=\s+(?:async\s+|unsafe\s+)*fn\b))\s+)*(fn|struct|enum|const)\s+([A-Za-z_][A-Za-z0-9_]*)")`
- `RS_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")`

## Requirement Coverage
- 1: parse_rust, rs_check_inputs, rs_scan, rs_scan_step, rs_block_end, rs_impl_parent, rs_strip_generics, rs_match_decl, rs_numbers, rs_decl_record, rs_record_part
  - Input validation / ValueError (uri empty/non-str, text non-str): rs_check_inputs (called by parse_rust)
  - Skip brace-balanced `#[cfg(test)]` blocks: rs_scan_step + rs_block_end
  - Skip `fn test_*`: rs_scan_step
  - Track enclosing impl, `Trait for Type` → `Type<Trait>`, plain `Type`, strip generics: rs_impl_parent + rs_strip_generics, applied in rs_scan_step via impl_end
  - Extract fn/struct/enum/const with `pub` / `pub(...)` / `async` modifiers: rs_match_decl (RS_DECL_RE)
  - Brace matching or `;`-termination for enclosing_end: rs_block_end
  - base_fqn (with/without parent, removing `#`), defs, context_path, literals `sorted(set(numbers))[:12]`, content_hash `norm_hash(snippet)`: rs_decl_record + rs_numbers
  - Disambiguate via disambiguate_fqns, make_part with side "code", section_role "active", file_role "active_code", return {"parts", "duplicates"}: parse_rust + rs_record_part
