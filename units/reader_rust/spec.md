# reader_rust Specification

## Goal
Pure deterministic Rust Format Reader emitting uniform `code` Parts via `model` (`norm_hash`, `disambiguate_fqns`, `make_part`). Zero disk I/O, zero LLM, Python stdlib only.

## Requirements
1. **Rust Format Reader (`parse_rust`)**:
   - Inputs: `uri: str`, `text: str`. Raise `ValueError` if `uri` is empty/non-`str` or `text` is not `str`.
   - Skip brace-balanced `#[cfg(test)]` blocks and skip any `fn test_*` function.
   - Track enclosing `impl` header when present:
     - `impl ... Trait for Type` → parent prefix `f"{Type}<{Trait}>"` (strip generics like `<T>` from `Trait` and `Type`).
     - `impl ... Type` → parent prefix `f"{Type}"` (strip generics).
   - Extract `fn`, `struct`, `enum`, `const` declarations (with optional `pub` / `pub(...)` / `async` modifiers), matching braces (or `;`-termination) to find `enclosing_end`.
   - Build `base_fqn`: `f"{uri}::{parent}::{name}"` if inside an `impl` block else `f"{uri}::{name}"` (removing any `#`), `defs = sorted({f"{parent}::{name}", name})` if inside `impl` else `[name]`, `context_path = [uri, parent, name]` if inside `impl` else `[uri, name]`. Compute `literals = sorted(set(numbers))[:12]` (matching `\b\d+(?:\.\d+)?\b`, lexicographically sorted) and `content_hash = norm_hash(snippet)` from the **full enclosing body snippet** (`s..e`), while intentionally pinning anchor `range` to declaration line `s..s`.
   - Disambiguate via `res = disambiguate_fqns([{"base_fqn": b} for b in bases])`, construct Parts via `make_part(side="code", uri=uri, fqn=fqn, kind=kind, start_line=s, end_line=s, enclosing_start=s, enclosing_end=e, context_path=ctx, anchors={"defs": defs, "literals": literals}, content_hash=content_hash, section_role="active", file_role="active_code")`, and return `{"parts": parts, "duplicates": res["duplicates"]}`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Only Python standard library (`re`) plus `model` (`norm_hash`, `disambiguate_fqns`, `make_part`).
- Prefix shared constants with `RS_` to avoid name collisions. Never return Python `set`. All JSON test case expected values must be literal JSON objects/lists.
