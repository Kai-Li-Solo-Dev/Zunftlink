# Unit: readers_rust

## Goal
Implement Base 2 of the v0.2 Swappable Adapter Layer: the **Format Readers & External JSON Reader Socket** (`readers_rust`) in Rust. It converts in-scope repository files (Markdown, `.toml.example`, Python, Rust, TOML, or external stdin/stdout JSON Reader plugins) into uniform `Part` records with deterministic `by-path` logical identities (`Part.id`), normalized SHA-256[:12] fingerprints, and extracted anchors, while routing external adapter failures into `unreadable_files` without violating closed coverage accounting.

## Requirements

1. **Normalized Fingerprint & Logical Identity (`norm_hash`, `disambiguate_fqns`)**:
- `norm_hash(text: &str) -> String`: strip leading UTF-8 BOM (`\u{feff}`), normalize line endings (`\r\n` and `\r` to `\n`), trim trailing spaces/tabs per line, trim leading/trailing `\n` (preserving leading indentation and interior whitespace so semantic string/indentation changes are never hidden), and return the first 12 lowercase hex characters of SHA-256 (`sha2::Sha256`).
- `disambiguate_fqns(raw_fqns: &[String]) -> Vec<String>`: preserve exact order; first occurrence of an FQN stays unchanged, second occurrence becomes `"{fqn}#2"`, third becomes `"{fqn}#3"`, etc. Never include line numbers in `Part.id`.

2. **Markdown Spec Reader (`classify_heading_role`, `extract_md_anchors`, `parse_markdown`)**:
- `classify_heading_role(heading: &str) -> SectionRole`: deterministic classification from lowercase heading text:
  - `SectionRole::Snapshot` if heading contains `"changelog"`, `"release notes"`, `"history"`, `"migration log"`, or `"snapshot"`.
  - `SectionRole::Reference` if heading contains `"reference"`, `"appendix"`, `"glossary"`, `"credits"`, `"acknowledgements"`, or `"license"`.
  - `SectionRole::Active` otherwise.
- `extract_md_anchors(body: &str, ref_defs: &[(String, String)]) -> MdAnchors`:
  - Ignore fenced code blocks (` ``` ` / `~~~`).
  - Extract explicit links `<!-- @link: target -->` into `explicit_links` and detect `<!-- @ignore -->` (`is_ignored = true`).
  - Extract inline Markdown links `[text](target)` and reference links `[text][id]` (resolved via `ref_defs`), stripping `#...` fragments and ignoring `http://`, `https://`, `mailto:`, and `#...` targets, into `paths`.
  - Extract backtick spans `` `...` ``: file-like tokens (containing `/` or ending with `.py`, `.rs`, `.md`, `.toml`, `.json`, `.ts`, `.js`, `.go`) into `paths`; identifier/qualified tokens into `symbols`; `--flag` or `UPPER_KEY` tokens into `literals`.
  - All returned lists are sorted and deduplicated.
- `parse_markdown(uri: &str, text: &str) -> Vec<Part>`:
  - Strip leading UTF-8 BOM (`\u{feff}`) from `text` before splitting lines so line 1 headings are never eaten by BOM.
  - Split document into heading sections (`#`..`####`, ignoring headings inside fenced code blocks), maintaining a breadcrumb stack (`H1 > H2 > H3`) and inheriting non-active section roles (`Reference`/`Snapshot`) to child headings unless overridden.
  - Collect reference-style link definitions `[id]: url` across the file.
  - Emit one `Part` per non-empty section (or `_root` if prose precedes the first heading) directly inside `parse_markdown` (do NOT keep a separate `build_md_part` function; keep unit at ≤ 20 functions) with `side: PartSide::Spec`, 1-based `start_line`..`end_line`, `norm_hash`, `section_role` (overridden to `SectionRole::Ignored` if `<!-- @ignore -->` is present), and disambiguated `id = "<uri>::<breadcrumb>"`.

3. **TOML & `.toml.example` Reader (`parse_toml_file`)**:
- `parse_toml_file(uri: &str, text: &str, side: PartSide) -> Vec<Part>`:
  - Strip leading UTF-8 BOM (`\u{feff}`) from `text` before scanning lines.
  - Scan lines for `[section]` headers and `key = value` assignments (ignoring `#` comment lines and blank lines).
  - Emit one `Part` per section (or `_root` for top-level keys) with `id = "<uri>::<section>"` (disambiguated via `disambiguate_fqns`), 1-based `start_line`..`end_line`, `norm_hash`, `side`, `section_role: SectionRole::Active`, and sorted/deduped keys in `symbols` and `literals`.

4. **Built-in Code Readers (`parse_python`, `rust_line_braces`, `parse_rust`)**:
- `parse_python(uri: &str, text: &str) -> Vec<Part>`:
  - Strip leading UTF-8 BOM (`\u{feff}`) from `text` before splitting lines.
  - Indentation-aware scanner extracting `class Name`, `def name` / `async def name` (nested methods use `Class.method`), and top-level `UPPER_CASE = ...` constants.
  - Compute 1-based `start_line`..`end_line` enclosing range for each item, `norm_hash` of its slice, `symbols` containing the bare symbol name (and `Class.method` for methods), `side: PartSide::Code`, `section_role: SectionRole::Active`, and disambiguated `id = "<uri>::<qual_name>"`.
- `rust_line_braces(line: &str) -> (usize, usize)`:
  - Count `(open_braces, close_braces)` on a single Rust source line, ignoring `//` line comments, `"..."` string literals (handling `\"` and `\\` escapes), and `'...'` char literals (`'c'` and `'\c'`, e.g. `'{'`, `'}'`, `'\''`, `'\\'`) while NOT mistaking Rust lifetimes (`'a`, `'static`, `'_`) for char literals.
- `parse_rust(uri: &str, text: &str) -> Vec<Part>`:
  - Strip leading UTF-8 BOM (`\u{feff}`) from `text` before splitting lines.
  - Brace-depth-aware scanner using `rust_line_braces` for both item block scanning and outer `depth` tracking, extracting `fn`, `struct`, `enum`, `trait`, `const`, `static`, `mod`, and methods inside `impl Type` blocks (`Type::method`), supporting visibility/modifier prefixes (`pub`, `pub(...)`, `async`, `unsafe`, `const`).
  - **Unbalanced-brace fail-safe**: if braces never balance to `<= 0` (and no `;` ends a brace-less item), NEVER silently truncate `end_line` to `i + 1` (1 line); conservatively cover through EOF (`lines.len()`) so edits inside the body can never be missed as `Clean`.
  - Compute 1-based `start_line`..`end_line` enclosing range, `norm_hash` of its slice, `symbols` containing bare name (and `Type::method` for impl methods), `side: PartSide::Code`, `section_role: SectionRole::Active`, and disambiguated `id = "<uri>::<qual_name>"`.

5. **External stdin/stdout JSON Reader Socket & Closed-Coverage Rollback (`parse_external_json_parts`, `run_external_reader`, `record_reader_failure`)**:
- `parse_external_json_parts(uri: &str, side: PartSide, raw_json: &str) -> Result<Vec<Part>, String>`:
  - Parse `raw_json` via `serde_json::Value` accepting either `{"parts": [...]}` or `[...]`.
  - Validate every part has non-empty `id`, 1-based `start_line >= 1`, `end_line >= start_line`, and valid 12-char lowercase hex `norm_hash`.
  - Return `Err("adapter_error")` on invalid JSON or any missing/invalid required field.
- `run_external_reader(command: &str, args: &[String], uri: &str, side: PartSide, text: &str, timeout_ms: u64) -> Result<Vec<Part>, String>`:
  - Spawn `command` with `args`, write JSON `{"uri": uri, "text": text}` to stdin, and poll `try_wait` up to `timeout_ms`.
  - On timeout: kill child and return `Err("adapter_timeout")`.
  - On spawn error, non-zero exit, or non-UTF-8 stdout: return `Err("adapter_error")`.
  - Otherwise parse stdout with `parse_external_json_parts`.
- `record_reader_failure(uri: &str, err_code: &str, scanned_files: &mut Vec<String>, spec_files: &mut Vec<String>, code_files: &mut Vec<String>, unreadable_files: &mut Vec<(String, String)>)`:
  - Remove `uri` from `scanned_files`, `spec_files`, and `code_files`, and record `(uri.to_string(), err_code.to_string())` in `unreadable_files` (sorted by uri) so closed coverage accounting stays exact for `core_verdict`.

## Scope
- Pure Rust using `std` + approved crates `sha2`, `serde_json` (from `rust_units/套件/`).
- No verdict logic (verdicts belong exclusively to `core_verdict`).
- No directory walking (walking belongs to `scope_rust`).
- Keep every function within Rust simplicity bounds (paths ≤ 10, nesting ≤ 3, lines ≤ 40).
