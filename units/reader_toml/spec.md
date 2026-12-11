# reader_toml Specification

## Goal
Pure deterministic TOML build-config Format Reader (`pyproject.toml` / `Cargo.toml`) emitting uniform `code` Parts via `model` (`norm_hash`, `disambiguate_fqns`, `make_part`). Zero disk I/O, zero LLM, Python stdlib only.

## Requirements
1. **Config TOML Format Reader (`parse_config_toml`)**:
   - Inputs: `uri: str`, `text: str`. Raise `ValueError` if `uri` is empty/non-`str` or `text` is not `str`.
   - Track current `[section]` / `[[section]]` header (default `"root"`), strip inline `# ...` comments outside single/double quotes (handling escaped `\"` inside double quotes), skip blank/comment lines, and match `key = value` lines (`^[A-Za-z_][A-Za-z0-9_-]*\s*=\s*(.*)$`).
   - Build `base_fqn = f"{uri}::[{section}].{key}"` (removing any `#`), `defs = sorted({key, key.replace("-", "_")})`, `literals = sorted(set(numbers_from_value))[:5]`, `content_hash = norm_hash(code_line)`, `context_path = [uri, f"[{section}]"]`.
   - Disambiguate via `res = disambiguate_fqns([{"base_fqn": b} for b in bases])`, construct Parts via `make_part(side="code", uri=uri, fqn=fqn, kind="config_key", start_line=line_no, end_line=line_no, enclosing_start=line_no, enclosing_end=line_no, context_path=ctx, anchors={"defs": defs, "literals": literals}, content_hash=content_hash, section_role="active", file_role="active_code")`, and return `{"parts": parts, "duplicates": res["duplicates"]}`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Only Python standard library (`re`) plus `model` (`norm_hash`, `disambiguate_fqns`, `make_part`).
- Prefix shared constants with `TOML_` to avoid name collisions. Never return Python `set`. All JSON test case expected values must be literal JSON objects/lists.
