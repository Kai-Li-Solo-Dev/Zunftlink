import re

from model import norm_hash, disambiguate_fqns, make_part

SPEC_H1_RE = re.compile(r"^#\s")
SPEC_H1_LINE_RE = re.compile(r"^#[^\S\n].*$", re.MULTILINE)
SPEC_REFERENCE_RE = re.compile(r"參考的結構|參考對象|\bReferences?\b")
SPEC_SNAPSHOT_RE = re.compile(r"現在的結構|20\d{2}-\d{2}-\d{2}|舊版快照|Changelog|Migration\s+History", re.IGNORECASE)
SPEC_BACKTICK_RE = re.compile(r"`([^`\n]*)`")
SPEC_FLAG_RE = re.compile(r"^--([a-z][a-z0-9-]{2,})$")
SPEC_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
SPEC_FILE_EXTS = ("toml.example", "example", "jsonl", "json", "yaml", "yml", "toml", "py", "rs", "tsx", "ts", "jsx", "js", "sh", "md", "cpp", "hpp", "h", "c", "go")
SPEC_PATH_RE = re.compile(r"[A-Za-z0-9_./-]+\.(?:toml\.example|jsonl|json|yaml|yml|toml|py|rs|tsx|ts|jsx|js|sh|md|cpp|hpp|h|c|go)(?!\w)")
SPEC_QUALIFIED_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\b")
SPEC_CALL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(")
SPEC_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
SPEC_LONG_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")
SPEC_TYPE_WORDS = frozenset({"str", "int", "float", "bool", "dict", "list", "None", "String", "Vec", "Option", "Result", "u64", "f64", "usize"})
SPEC_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
SPEC_LINK_RE = re.compile(r"<!--\s*@link:\s*(.*?)\s*-->")
SPEC_IGNORE_RE = re.compile(r"<!--\s*@ignore\s*-->")
SPEC_HEADING_RE = re.compile(r"^#{1,4}\s+\S")
SPEC_LIST_ITEM_RE = re.compile(r"^(?:[-*] |\d+\. )")
SPEC_BREAK_KINDS = ("fence", "heading", "blank", "item")
SPEC_TOML_SECTION_RE = re.compile(r"^\[\[?\s*([^\[\]]+?)\s*\]\]?$")
SPEC_TOML_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*=\s*(.*)$")
SPEC_TOML_COMMENT_RE = re.compile(r'^((?:[^"\'#]|"(?:[^"\\]|\\.)*"|\'[^\']*\')*?)#.*$')


def classify_section(context_path):
    joined = "\n".join(context_path or [])
    subs = SPEC_H1_LINE_RE.sub("", joined)
    if SPEC_REFERENCE_RE.search(subs):
        return "reference"
    if SPEC_SNAPSHOT_RE.search(subs):
        return "snapshot"
    return "active"


def spec_backtick_spans(text):
    spans = SPEC_BACKTICK_RE.findall(text)
    return [s for s in spans if 2 <= len(s) <= 80]


def spec_flag_names(span):
    m = SPEC_FLAG_RE.match(span)
    if not m:
        return []
    name = m.group(1)
    snake = name.replace("-", "_")
    camel = "".join(p.capitalize() for p in name.split("-") if p)
    return [snake, camel]


def spec_find_paths(text):
    return sorted(set(SPEC_PATH_RE.findall(text)))


def spec_find_literals(text):
    nums = SPEC_NUMBER_RE.findall(text)
    return sorted(set(nums))[:12]


def spec_find_links(text):
    return sorted({part.strip() for content in SPEC_LINK_RE.findall(text) for part in content.split(",") if part.strip()})


def spec_complex_tokens(span):
    paths = spec_find_paths(span)
    cleaned = SPEC_PATH_RE.sub(" ", span)
    qualified = {q for q in SPEC_QUALIFIED_RE.findall(cleaned) if q.rsplit(".", 1)[1].lower() not in SPEC_FILE_EXTS}
    calls = set(SPEC_CALL_RE.findall(cleaned))
    tokens = set(SPEC_LONG_TOKEN_RE.findall(cleaned))
    symbols = (calls | tokens) - SPEC_TYPE_WORDS
    return {"symbols": sorted(symbols), "qualified": sorted(qualified), "paths": paths}


def spec_classify_span(span):
    s = span.strip()
    flags = spec_flag_names(s)
    if flags:
        return {"symbols": sorted(flags), "qualified": [], "paths": []}
    if SPEC_IDENT_RE.match(s):
        return {"symbols": [s], "qualified": [], "paths": []}
    if SPEC_PATH_RE.fullmatch(s):
        return {"symbols": [], "qualified": [], "paths": [s]}
    return spec_complex_tokens(s)


def extract_spec_anchors(text):
    if not isinstance(text, str):
        raise ValueError("text must be a str")
    symbols, qualified, paths = set(), set(), set()
    for span in spec_backtick_spans(text):
        got = spec_classify_span(span)
        symbols.update(got["symbols"])
        qualified.update(got["qualified"])
        paths.update(got["paths"])
    paths.update(spec_find_paths(text))
    return {
        "symbols": sorted(symbols),
        "qualified": sorted(qualified),
        "explicit_links": spec_find_links(text),
        "paths": sorted(paths),
        "literals": spec_find_literals(text),
        "ignored": bool(SPEC_IGNORE_RE.search(text)),
    }


def spec_line_kind(line, in_fence):
    if line.lstrip().startswith("```"):
        return "fence"
    if in_fence:
        return "code"
    if not line.strip():
        return "blank"
    if SPEC_HEADING_RE.match(line):
        return "heading"
    if SPEC_LIST_ITEM_RE.match(line):
        return "item"
    return "text"


def spec_update_stack(stack, heading):
    def level(h):
        return len(h) - len(h.lstrip("#"))
    lv = level(heading)
    kept = [h for h in stack if level(h) < lv]
    return kept + [heading]


def spec_make_block(cur, stack):
    if not cur:
        return []
    return [{"start": cur[0][0], "end": cur[-1][0], "context_path": list(stack), "body": "\n".join(item[1] for item in cur)}]


def spec_split_blocks(text):
    blocks, cur, stack, in_fence = [], [], [], False
    for idx, line in enumerate(text.splitlines(), start=1):
        kind = spec_line_kind(line, in_fence)
        if kind in SPEC_BREAK_KINDS:
            blocks.extend(spec_make_block(cur, stack))
            cur = []
        if kind == "fence":
            in_fence = not in_fence
        if kind == "heading":
            stack = spec_update_stack(stack, line.strip())
        if kind in ("item", "text"):
            cur.append([idx, line])
    blocks.extend(spec_make_block(cur, stack))
    return blocks


def spec_breadcrumb_fqn(uri, context_path):
    titles = [h.replace("#", "").strip() for h in context_path]
    crumb = " > ".join(titles) if titles else "root"
    return f"{uri}::{crumb}".replace("#", "")


def spec_assign_fqns(base_fqns):
    items = [{"base_fqn": b} for b in base_fqns]
    return disambiguate_fqns(items)["fqns"]


def spec_block_part(uri, fqn, block):
    body = block["body"]
    ctx = block["context_path"]
    s, e = block["start"], block["end"]
    return make_part(side="spec", uri=uri, fqn=fqn, kind="section_block", start_line=s, end_line=e, enclosing_start=s, enclosing_end=e, context_path=ctx, anchors=extract_spec_anchors(body), content_hash=norm_hash(body), section_role=classify_section(ctx), file_role="active_spec")


def parse_markdown(uri, text):
    if not isinstance(uri, str) or not uri:
        raise ValueError("uri must be a non-empty str")
    if not isinstance(text, str):
        raise ValueError("text must be a str")
    blocks = spec_split_blocks(text)
    bases = [spec_breadcrumb_fqn(uri, b["context_path"]) for b in blocks]
    fqns = spec_assign_fqns(bases)
    return [spec_block_part(uri, f, b) for f, b in zip(fqns, blocks)]


def spec_toml_entries(text):
    entries, section = [], "root"
    for idx, line in enumerate(text.splitlines(), start=1):
        code = SPEC_TOML_COMMENT_RE.sub(r"\1", line).strip()
        if not code:
            continue
        m = SPEC_TOML_SECTION_RE.match(code)
        if m:
            section = m.group(1)
            continue
        k = SPEC_TOML_KEY_RE.match(code)
        if not k:
            continue
        entries.append({"line": idx, "section": section, "key": k.group(1), "code_line": code, "numbers": sorted(set(SPEC_NUMBER_RE.findall(k.group(2))))[:5]})
    return entries


def spec_toml_part(uri, fqn, entry):
    idx = entry["line"]
    anchors = {"symbols": [entry["key"]], "qualified": [], "explicit_links": [], "ignored": False, "paths": [], "literals": list(entry["numbers"])}
    return make_part(side="spec", uri=uri, fqn=fqn, kind="config_key", start_line=idx, end_line=idx, enclosing_start=idx, enclosing_end=idx, context_path=[uri, f"[{entry['section']}]"], anchors=anchors, content_hash=norm_hash(entry["code_line"]), section_role="active", file_role="config_example")


def parse_toml_example(uri, text):
    if not isinstance(uri, str) or not uri:
        raise ValueError("uri must be a non-empty str")
    if not isinstance(text, str):
        raise ValueError("text must be a str")
    entries = spec_toml_entries(text)
    bases = [f"{uri}::[{e['section']}].{e['key']}".replace("#", "") for e in entries]
    fqns = spec_assign_fqns(bases)
    return [spec_toml_part(uri, f, e) for f, e in zip(fqns, entries)]
