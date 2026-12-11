import re

from model import norm_hash, disambiguate_fqns, make_part

# Line prefix (after .strip()) that starts a brace-balanced test-only block to skip entirely.
RS_CFG_TEST = "#[cfg(test)]"

# Max number of numeric literals kept per declaration (literals = sorted(set(numbers))[:12]).
RS_MAX_LITERALS = 12

# impl header: optional `pub`/`pub(...)` and `unsafe`, then `impl` keyword; group(1) = everything after `impl`.
# Anchored at line start (after indentation), so `fn foo() -> impl Iterator {` does NOT match.
RS_IMPL_RE = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:unsafe\s+)?impl\b(.*)$")

# Splits off a trailing `where` clause from an impl header.
RS_WHERE_RE = re.compile(r"\bwhere\b")

# Splits `Trait for Type` into [Trait, Type] (used with maxsplit=1).
RS_FOR_RE = re.compile(r"\s+for\s+")

# Declaration line: any run of modifiers (`pub`, `pub(...)`, `async`, `unsafe`, and `const` ONLY when followed by `fn`),
# then group(1) = kind in fn/struct/enum/const, group(2) = identifier name.
# `pub const fn new` -> ("fn", "new"); `const MAX: usize = 10;` -> ("const", "MAX").
RS_DECL_RE = re.compile(
    r"^\s*(?:(?:pub(?:\([^)]*\))?|async|unsafe|const(?=\s+(?:async\s+|unsafe\s+)*fn\b))\s+)*"
    r"(fn|struct|enum|const)\s+([A-Za-z_][A-Za-z0-9_]*)"
)

# Numeric literal tokens (integers or decimals) standing alone as words; `u8` / `u32` do NOT yield numbers.
RS_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")


def rs_check_inputs(uri, text):
    if not isinstance(uri, str) or uri == "":
        raise ValueError("uri must be a non-empty str")
    if not isinstance(text, str):
        raise ValueError("text must be a str")
    return None


def rs_strip_generics(s):
    depth = 0
    out = []
    for ch in s:
        if ch == "<":
            depth += 1
        elif ch == ">" and depth > 0:
            depth -= 1
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def rs_impl_parent(line):
    m = RS_IMPL_RE.match(line)
    if not m:
        return None
    rest = m.group(1).split("{")[0]
    rest = RS_WHERE_RE.split(rest)[0]
    rest = rs_strip_generics(rest).strip()
    pieces = RS_FOR_RE.split(rest, maxsplit=1)
    if len(pieces) == 2:
        return f"{pieces[1].strip()}<{pieces[0].strip()}>"
    return rest if rest else None


def rs_match_decl(line):
    m = RS_DECL_RE.match(line)
    if not m:
        return None
    return (m.group(1), m.group(2))


def rs_block_end(lines, start):
    depth = 0
    seen = False
    for idx in range(start, len(lines)):
        line = lines[idx]
        if not seen and "{" not in line:
            if ";" in line:
                return idx
            continue
        seen = True
        depth += line.count("{") - line.count("}")
        if depth <= 0:
            return idx
    return len(lines) - 1


def rs_numbers(snippet):
    return sorted(set(RS_NUM_RE.findall(snippet)))[:RS_MAX_LITERALS]


def rs_decl_record(uri, parent, kind, name, lines, start, end):
    snippet = "\n".join(lines[start:end + 1])
    if parent:
        base = f"{uri}::{parent}::{name}"
        defs = sorted({f"{parent}::{name}", name})
        ctx = [uri, parent, name]
    else:
        base = f"{uri}::{name}"
        defs = [name]
        ctx = [uri, name]
    base = base.replace("#", "")
    return {
        "base_fqn": base,
        "kind": kind,
        "start_line": start + 1,
        "end_line": end + 1,
        "context_path": ctx,
        "defs": defs,
        "literals": rs_numbers(snippet),
        "content_hash": norm_hash(snippet),
    }


def rs_scan_step(uri, lines, i, state):
    line = lines[i]
    if line.strip().startswith(RS_CFG_TEST):
        return rs_block_end(lines, i) + 1
    parent = rs_impl_parent(line)
    if parent is not None:
        state["parent"] = parent
        state["impl_end"] = rs_block_end(lines, i)
        return i + 1
    decl = rs_match_decl(line)
    if decl is None:
        return i + 1
    kind, name = decl
    end = rs_block_end(lines, i)
    is_test = (kind, name[:5]) == ("fn", "test_")
    if not is_test:
        cur = state["parent"] if i <= state["impl_end"] else None
        state["records"].append(rs_decl_record(uri, cur, kind, name, lines, i, end))
    return end + 1


def rs_scan(uri, text):
    lines = text.splitlines()
    state = {"parent": None, "impl_end": -1, "records": []}
    i = 0
    while i < len(lines):
        i = rs_scan_step(uri, lines, i, state)
    return state["records"]


def rs_record_part(uri, fqn, rec):
    s = rec["start_line"]
    e = rec["end_line"]
    return make_part(side="code", uri=uri, fqn=fqn, kind=rec["kind"], start_line=s, end_line=s, enclosing_start=s, enclosing_end=e, context_path=rec["context_path"], anchors={"defs": rec["defs"], "literals": rec["literals"]}, content_hash=rec["content_hash"], section_role="active", file_role="active_code")


def parse_rust(uri, text):
    rs_check_inputs(uri, text)
    records = rs_scan(uri, text)
    if not records:
        return {"parts": [], "duplicates": {}}
    res = disambiguate_fqns([{"base_fqn": r["base_fqn"]} for r in records])
    parts = [rs_record_part(uri, fqn, r) for r, fqn in zip(records, res["fqns"])]
    return {"parts": parts, "duplicates": res["duplicates"]}
