# readers_spec Specification

## Goal
Pure deterministic Format Readers for spec documents (Markdown and `*.toml.example`) emitting uniform `Part` dicts via `model` (`norm_hash`, `disambiguate_fqns`, `make_part`). Zero disk I/O, zero LLM, Python stdlib only.

## Requirements
1. **Section role classification (`classify_section`)**:
   - Input: `context_path: list[str]` (heading strings such as `"# Product"`, `"## 1. Reference"`, `"### Details"`).
   - Ignore top-level H1 headings (heading level == 1, i.e., single `#` followed by any whitespace such as space or tab) so domain words in the product name never mark the entire document non-binding.
   - Check remaining sub-headings (level >= 2: `##` / `###` / `####`):
     - If any matches `參考的結構|參考對象|\bReferences?\b` → return `"reference"`.
     - Else if any matches `現在的結構|20\d{2}-\d{2}-\d{2}|舊版快照|Changelog|Migration\s+History` (case-insensitive) → return `"snapshot"`.
     - Else return `"active"`.
2. **Spec anchor extraction (`extract_spec_anchors`)**:
   - Input: `text: str`. Raise `ValueError` if not `str`.
   - Extract from backtick spans `` `...` `` (length 2..80, no newline):
     - CLI flags `--foo-bar` (`^--([a-z][a-z0-9-]{2,})$`): normalize to both `snake_case` (`foo_bar`) and `CamelCase` (`FooBar`) and add to `symbols`.
     - File paths (`.toml.example`, `.jsonl`, `.json`, `.yaml`, `.yml`, `.toml`, `.py`, `.rs`, `.tsx`, `.ts`, `.jsx`, `.js`, `.sh`, `.md`, `.cpp`, `.hpp`, `.h`, `.c`, `.go` with non-word boundary so `.json` is never truncated to `.js`): add to `paths`.
     - Bare identifiers (`^[A-Za-z_][A-Za-z0-9_]*$`): add to `symbols`.
     - Complex expressions inside backticks: extract `mod.sym` into `qualified` (ignoring file extensions like `.py`/`.rs`/`.md`/`.json`), method call names, identifier tokens (len >= 3, excluding common type keywords `str`, `int`, `float`, `bool`, `dict`, `list`, `None`, `String`, `Vec`, `Option`, `Result`, `u64`, `f64`, `usize`), and any embedded file paths.
   - Also scan full `text` for file paths (`paths`), numeric literals (`literals`, deduplicated & lexicographically sorted via `sorted(set(...))[:12]`), `<!-- @link: target1, target2 -->` (`explicit_links`), and `<!-- @ignore -->` (`ignored: bool`).
   - Return dict with sorted unique `list[str]` keys: `symbols`, `qualified`, `explicit_links`, `paths`, `literals`, plus `ignored: bool`.
3. **Markdown Format Reader (`parse_markdown`)**:
   - Inputs: `uri: str`, `text: str`. Raise `ValueError` if `uri` is empty/non-`str` or `text` is not `str`.
   - Track heading stack (`#`..`####`). Skip everything inside fenced code blocks (lines starting with optional whitespace + ```` ``` ````).
   - Split non-fenced content into blocks separated by headings, blank lines, or top-level list items (`- `, `* `, `1. ` without leading indentation).
   - For each non-empty block:
     - Build `base_fqn` WITHOUT any `#` characters (strip leading `#`s from heading titles and replace any remaining `#` with empty string, joining with `" > "`, e.g. `f"{uri}::{breadcrumb}"` or `f"{uri}::root"` if no heading).
     - Compute `section_role = classify_section(context_path)`, `anchors = extract_spec_anchors(body)`, `content_hash = norm_hash(body)`.
   - Run `disambiguate_fqns` across all blocks in the document (never using line numbers) and construct each `Part` via `make_part(side="spec", uri=uri, fqn=fqn, kind="section_block", start_line=s, end_line=e, enclosing_start=s, enclosing_end=e, context_path=context_path, anchors=anchors, content_hash=content_hash, section_role=section_role, file_role="active_spec")`.
   - Return `list[dict]`.
4. **TOML example Format Reader (`parse_toml_example`)**:
   - Inputs: `uri: str`, `text: str`. Raise `ValueError` if `uri` is empty/non-`str` or `text` is not `str`.
   - Skip blank lines and full-line comment lines (`#...`). Track current `[section]` (default `"root"`).
   - For each `key = value` line (key matching `^[A-Za-z_][A-Za-z0-9_-]*$`), strip any inline `# ...` comment outside single/double quotes (preserving `#` inside quoted values such as `color = "#ff0000"` and stripping `# don't change` outside quotes) before extracting numbers and hashing, build `base_fqn = f"{uri}::[{section}].{key}"` (removing any `#`), extract numeric literals from the value side as **sorted unique** `list[str]` capped at 5 (`sorted(set(...))[:5]`), `anchors = {"symbols": [key], "qualified": [], "explicit_links": [], "ignored": False, "paths": [], "literals": literals}`, `content_hash = norm_hash(code_line)`.
   - Disambiguate with `disambiguate_fqns` and construct each `Part` via `make_part(side="spec", uri=uri, fqn=fqn, kind="config_key", start_line=idx, end_line=idx, enclosing_start=idx, enclosing_end=idx, context_path=[uri, f"[{section}]"], anchors=anchors, content_hash=content_hash, section_role="active", file_role="config_example")`.
   - Return `list[dict]`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Only Python standard library (`re`) plus `model` (`norm_hash`, `disambiguate_fqns`, `make_part`).
- Return `sorted list` (never Python `set`) from all functions for JSON test compatibility; prefix shared regex/constant names with `SPEC_` to avoid name collisions.
- Accepted v1 boundaries:
  - Whitespace immunity applies within a block; inserting blank lines or changing top-level list-item boundaries (`- `, `* `, `1. `) that split/merge Markdown blocks can shift `#N` ordinals under the same heading.
  - Repo filenames are assumed not to contain `#` (removing `#` from `base_fqn` will not collide across normal repo files).
  - `@link` and `@ignore` directives apply to the block they appear inside; directives on standalone blank-separated lines or heading lines do not attach across blocks.
  - `readers_spec` performs raw literal extraction for `paths` and `literals` without URL stripping, `./` normalization, or ordered-list ordinal filtering (downstream `linker` and `core_guide` handle filtering).
