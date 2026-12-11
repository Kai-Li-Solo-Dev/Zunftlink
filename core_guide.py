import re
from pathlib import PurePosixPath

# ---------------------------------------------------------------------------
# core_guide shared constants (no functions are defined here).
#
# Return-type contract: tokenize / prefix_stems / code_part_tokens return
# SORTED list[str], not set. Callers that do set math (score_part,
# rank_candidates) must wrap these return values, and any token params that
# arrive as list, in set(...) before using & / | / -.
# ---------------------------------------------------------------------------

# Requirement 1: strip URLs before matching.
URL_RE = re.compile(r"https?://\S+")

# Requirement 1: Chinese normative keywords.
CN_NORMATIVE_RE = re.compile(r"必須|禁止|不可|不得|一律|超過|上限|下限|預設|0\s*處|零\s*處")

# Requirement 1: strong English rule patterns (case-insensitive).
# Same sentence = no "." or newline between keyword and digit/backtick token,
# within 40 chars.
EN_NORMATIVE_RES = (
    re.compile(r"\bmust not\b[^.\n]*`[^`\n]+`", re.IGNORECASE),
    re.compile(r"\bforbidden\b", re.IGNORECASE),
    re.compile(
        r"\b(?:defaults?|limit|max|maximum|min|minimum|timeout|at most|at least|up to)\b"
        r"[^.\n]{0,40}?(?:\d|`[^`\n]+`)",
        re.IGNORECASE,
    ),
    re.compile(r"\brequires (?:Python|Rust) \d", re.IGNORECASE),
)

# Requirement 1: number followed by a concrete unit.
# ASCII units need a trailing word boundary, so "5 sessions" does not match "s".
NUMERIC_LIMIT_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:分鐘|小時|行|次|秒|分|天|處|個|站|類|關|%|"
    r"(?:ms|seconds?|sec|minutes?|min|hours?|days?|MiB|MB|KB|GB|bytes|"
    r"redirects?|retries|connections?|s|L)\b)"
)

# Requirement 2: tokenization.
ASCII_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
CAMEL_PART_RE = re.compile(r"[A-Z]+(?![a-z])|[A-Z][a-z]*|[a-z]+|\d+")
CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
# Overlapping CJK 2-char bigrams via lookahead capture: findall("重試次數") -> ["重試", "試次", "次數"].
CJK_BIGRAM_RE = re.compile(r"(?=([\u4e00-\u9fff]{2}))")

GUIDE_STOPWORDS = frozenset({
    "readme", "default", "defaults", "response", "request", "client", "config",
    "value", "file", "path", "text", "data", "true", "false", "none", "return",
    "class", "method", "function", "option", "docs", "guide",
    "the", "and", "for", "with", "this", "that", "from", "are", "not", "will",
    "can", "you", "your", "use", "used", "when", "into", "than", "then", "its",
    "has", "have", "also", "all", "any", "each", "see", "via",
    "可以", "我們", "這個", "如果", "因為", "所以",
})

IGNORED_LITERALS = frozenset({"0", "1", "2"})

# Requirement 3: rendering.
PREVIEW_LIMIT = 160
NONE_CANDIDATES_LINE = "*(none — likely policy/doc-only -> consider `<!-- @ignore -->`)*"


def strip_urls(text):
    return URL_RE.sub("", text)


def has_normative(text):
    if CN_NORMATIVE_RE.search(text):
        return True
    return any(p.search(text) for p in EN_NORMATIVE_RES)


def has_numeric_limit(text):
    return NUMERIC_LIMIT_RE.search(text) is not None


def classify_rule(spec_part, text, include_all=False):
    if not isinstance(spec_part, dict):
        raise ValueError("spec_part must be dict")
    if not isinstance(text, str):
        raise ValueError("text must be str")
    if (spec_part.get("file_role"), bool(include_all)) == ("config_example", False):
        return []
    clean = strip_urls(text)
    signals = ["normative_rule"] * has_normative(clean) + ["numeric_limit"] * has_numeric_limit(clean)
    if signals:
        return signals
    return ["unlinked"] * bool(include_all)


def split_identifier(word):
    return [part.lower() for piece in word.split("_") if piece for part in CAMEL_PART_RE.findall(piece)]


def tokenize(text):
    if not text:
        return []
    pieces = split_identifier("_".join(ASCII_WORD_RE.findall(text)))
    words = {t for t in pieces if len(t) >= 3}
    bigrams = set(CJK_BIGRAM_RE.findall(text))
    return sorted((words | bigrams) - GUIDE_STOPWORDS)


def prefix_stems(tokens):
    return sorted({t[:4] for t in (tokens or []) if t.isascii() and len(t) >= 4})


def code_part_tokens(part):
    fqn = part.get("fqn") or ""
    uri = part.get("uri") or ""
    stem = PurePosixPath(uri).stem if uri else ""
    extra = part.get("text")
    if not isinstance(extra, str):
        extra = ""
    return tokenize(f"{fqn} {stem} {extra}")


def code_part_line(part):
    for key in ("line", "start_line"):
        v = part.get(key)
        if isinstance(v, int) and not isinstance(v, bool):
            return v
    return 0


def score_part(spec_tokens, ctx_tokens, ctx_prefixes, spec_literals, part):
    code_tokens = set(code_part_tokens(part))
    raw = part.get("literals") or []
    code_lits = {x for x in raw if isinstance(x, str)}
    lits = (set(spec_literals or []) & code_lits) - IGNORED_LITERALS
    return (
        4 * len(set(spec_tokens) & code_tokens)
        + 5 * len(set(ctx_tokens) & code_tokens)
        + 3 * len(set(ctx_prefixes) & set(prefix_stems(code_tokens)))
        + 2 * len(lits)
    )


def rank_candidates(spec_text, spec_context, spec_uri, spec_literals, code_parts, top_k=5):
    if top_k < 1:
        raise ValueError("top_k must be >= 1")
    if not isinstance(code_parts, list):
        raise ValueError("code_parts must be list")
    spec_tokens = set(tokenize(spec_text))
    stem = PurePosixPath(str(spec_uri)).stem
    ctx_tokens = set(tokenize(f"{spec_context} {stem}"))
    ctx_prefixes = set(prefix_stems(ctx_tokens))
    cands = [
        {
            "score": score_part(spec_tokens, ctx_tokens, ctx_prefixes, spec_literals, p),
            "fqn": p["fqn"],
            "uri": str(p.get("uri", "")),
            "line": code_part_line(p),
        }
        for p in code_parts
        if isinstance(p, dict) and isinstance(p.get("fqn"), str)
    ]
    kept = filter(lambda c: c["score"] > 0, cands)
    return sorted(kept, key=lambda c: (-c["score"], c["fqn"]))[:top_k]


def preview_text(text):
    flat = " ".join((text or "").split())
    if len(flat) > PREVIEW_LIMIT:
        return flat[:PREVIEW_LIMIT] + "..."
    return flat


def render_candidates(candidates):
    if not candidates:
        return [NONE_CANDIDATES_LINE]
    return [f"- `{c['fqn']}` — `{c['uri']}:L{c['line']}` (score {c['score']})" for c in candidates]


def render_item(index, item):
    ctx = item.get("context")
    if isinstance(ctx, list):
        ctx = " > ".join(str(x) for x in ctx)
    elif ctx is None:
        ctx = ""
    else:
        ctx = str(ctx)
    reasons = ", ".join(item.get("reasons") or [])
    lines = [
        f"### {index}. `{item.get('uri', '')}:L{item.get('start_line', 0)}-L{item.get('end_line', 0)}` — {ctx}",
        f"Reasons: {reasons}",
        f"> {preview_text(item.get('text'))}",
        "Candidates:",
    ]
    lines.extend(render_candidates(item.get("candidates")))
    return lines


def render_fix_guide(repo_name, total_unlinked, items, max_items=10):
    if not isinstance(max_items, int) or max_items < 1:
        raise ValueError("max_items must be >= 1")
    if not isinstance(items, list):
        raise ValueError("items must be list")
    n = len(items)
    shown = min(n, max_items)
    lines = [
        "# Fix Guide — `" + repo_name + "`",
        "",
        f"Unlinked: {total_unlinked} | High-value: {n} | Shown: {shown}",
        "",
        "- Link: add `<!-- @link: file::symbol -->` above the rule",
        "- Ignore: add `<!-- @ignore -->` if it is policy/doc-only",
    ]
    for i, item in enumerate(items[:shown], start=1):
        lines.append("")
        lines.extend(render_item(i, item))
    return "\n".join(lines) + "\n"
