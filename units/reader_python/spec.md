# reader_python Specification

## Goal
Pure deterministic Python AST Format Reader emitting uniform `code` Parts via `model` (`norm_hash`, `disambiguate_fqns`, `make_part`). Zero disk I/O, zero LLM, Python stdlib only.

## Requirements
1. **Python AST Format Reader (`parse_python`)**:
   - Inputs: `uri: str`, `text: str`. Raise `ValueError` if `uri` is empty/non-`str` or `text` is not `str`.
   - Parse `text` with `ast.parse`; on `SyntaxError`, return `{"parts": [], "duplicates": {}}`.
   - Extract from `tree.body` in source order:
     - Top-level `FunctionDef` / `AsyncFunctionDef`: `kind="function"`, `base_fqn=f"{uri}::{name}"`, `defs=[name]`, `context_path=[uri, name]`.
     - Top-level `ClassDef`: `kind="class"`, `base_fqn=f"{uri}::{name}"`, `defs=[name]`, `context_path=[uri, name]`, plus its direct children:
       - Methods (`FunctionDef` / `AsyncFunctionDef`, skipping `__dunder__` where `m.startswith("__") and m.endswith("__")`): `kind="method"`, `base_fqn=f"{uri}::{cls}.{m}"`, `defs=sorted({f"{cls}.{m}", m})`, `context_path=[uri, cls, m]`.
       - Class attributes (`AnnAssign` with `ast.Name` target, or single-`ast.Name` `Assign`): `kind="attribute"`, `base_fqn=f"{uri}::{cls}.{a}"`, `defs=sorted({f"{cls}.{a}", a})`, `context_path=[uri, cls, a]`.
     - Top-level constant `Assign` (single `ast.Name` target whose id is `isupper()` or starts with `FACTORY_`, `VALID_`, `DEFAULT_`): `kind="constant"`, `base_fqn=f"{uri}::{name}"`, `defs` includes `name` plus any valid identifier string keys if the assigned value is an `ast.Dict` (sorted unique), `context_path=[uri, name]`.
   - For each item, compute `literals = sorted(set(numbers))[:12]` (matching `\b\d+(?:\.\d+)?\b`, lexicographically sorted) and `content_hash = norm_hash(snippet)` from the **full enclosing body snippet** (`node.lineno..node.end_lineno`, i.e. `s..e`).
   - Disambiguate all `base_fqn`s (removing any `#`) via `res = disambiguate_fqns([{"base_fqn": b} for b in bases])` (returns `{"fqns": list[str], "duplicates": dict[str, int]}`), construct each Part with `make_part(side="code", uri=uri, fqn=fqn, kind=kind, start_line=s, end_line=s, enclosing_start=s, enclosing_end=e, context_path=ctx, anchors={"defs": defs, "literals": literals}, content_hash=content_hash, section_role="active", file_role="active_code")` (intentionally pinning anchor `range` to declaration line `s..s` while `enclosing_range` and `content_hash`/`literals` use full body `s..e`; `ast.parse` line numbers are 1-based `>= 1`), and return `{"parts": parts, "duplicates": res["duplicates"]}`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Only Python standard library (`ast`, `re`) plus `model` (`norm_hash`, `disambiguate_fqns`, `make_part`).
- Prefix shared constants with `PY_` to avoid name collisions. Never return Python `set`. All JSON test case expected values must be literal JSON objects/lists (never stringified Python calls).
