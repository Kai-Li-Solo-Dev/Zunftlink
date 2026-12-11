# core_guide Specification

## Goal
Pure deterministic high-value unlinked rule detector, context-weighted Top-K candidate ranker, and compact Fix Guide Markdown renderer for `speclink` (zero disk I/O, zero LLM, Python stdlib only).

## Requirements
1. **High-value unlinked rule detection (`classify_rule`)**:
   - Inputs: `spec_part: dict`, `text: str`, `include_all: bool = False`. Raise `ValueError` if `spec_part` is not `dict` or `text` is not `str`.
   - If `spec_part.get("file_role") == "config_example"` and not `include_all` → return `[]`.
   - Strip URLs (`https?://\S+`) from `text` before matching so URL query parameters like `t=320s` never trigger numeric limits.
   - Check two rule signals:
     - `"normative_rule"`: matches Chinese normative keywords (`必須|禁止|不可|不得|一律|超過|上限|下限|預設|0\s*處|零\s*處`) OR strong English rule patterns (`must not ... \`...\``, `forbidden`, `default/defaults/limit/max/maximum/min/minimum/timeout/at most/at least/up to` followed within 40 chars on the same sentence by a digit or backtick token, or `requires Python/Rust <digit>`).
     - `"numeric_limit"`: matches a number followed by a concrete unit (`行|次|秒|分|分鐘|小時|天|處|個|站|類|關|%|ms|s|sec|seconds?|min|minutes?|hours?|days?|MB|MiB|KB|GB|bytes|redirects?|retries|connections?|L`).
   - If `include_all` is True and neither signal matched → return `["unlinked"]`.
   - Otherwise return the matched signal list (empty list `[]` if not high-value).
2. **Context-weighted Top-K candidate ranking (`rank_candidates`)**:
   - Inputs: `spec_text: str`, `spec_context: str`, `spec_uri: str`, `spec_literals: list[str]`, `code_parts: list[dict]`, `top_k: int = 5`. Raise `ValueError` if `top_k < 1` or `code_parts` is not a `list`.
   - Tokenize text by extracting ASCII identifiers/words (len >= 3, splitting `snake_case` and `CamelCase` into lowercase sub-tokens) and Chinese 2-character bigrams; exclude common stopwords (including `"readme"`, `"default"`, `"response"`, `"request"`, `"client"`, `"config"`, `"value"`, `"file"`, `"path"`, `"text"`, `"data"`, `"true"`, `"false"`, `"none"`, `"return"`, `"class"`, `"method"`, `"function"`, `"option"`, `"docs"`, `"guide"`).
   - Score each `code_part` against `spec_text` tokens (`* 4`), `spec_context + spec_uri_stem` tokens (`* 5`), 4-char ASCII stem prefixes of context tokens (`* 3`), and overlapping numeric literals excluding `{"0", "1", "2"}` (`* 2`).
   - Keep only candidates with `score > 0`, sort by `(-score, fqn)`, and return top `top_k` dicts: `{"score": int, "fqn": str, "uri": str, "line": int}`.
3. **Compact Fix Guide Markdown renderer (`render_fix_guide`)**:
   - Inputs: `repo_name: str`, `total_unlinked: int`, `items: list[dict]`, `max_items: int = 10`. Raise `ValueError` if `max_items < 1` or `items` is not a `list`.
   - Each item in `items` has `uri`, `start_line`, `end_line`, `context`, `reasons`, `text`, and `candidates` (list from `rank_candidates`).
   - Render concise Markdown containing:
     - Title `# Fix Guide — \`<repo_name>\``
     - Summary line with `total_unlinked`, total high-value count `len(items)`, and shown count `min(len(items), max_items)`.
     - Short 2-bullet instruction (`<!-- @link: file::symbol -->` and `<!-- @ignore -->`).
     - Numbered sections `### 1. ...` (truncating `text` single-line preview to 160 chars with `...` if longer) listing Top candidates or `*(none — likely policy/doc-only -> consider \`<!-- @ignore -->\`)*`.

## Scope & Boundaries
- Pure logic only: no disk I/O, no subprocess, no network calls.
- Only Python standard library (`re`, `pathlib.PurePosixPath`).
- Note for test cases: pass all default arguments (`include_all`, `top_k`, `max_items`) explicitly in JSON test cases so precheck stubs accept them.
