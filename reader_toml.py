import re

from model import norm_hash, disambiguate_fqns, make_part

# [section] or [[section]]; group(1) = section name (inner whitespace trimmed)
TOML_SECTION_RE = re.compile(r"^\[{1,2}\s*([^\[\]]+?)\s*\]{1,2}$")

# key = value; group(1) = key, group(2) = raw value
TOML_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*=\s*(.*)$")

# Tokens for comment stripping: double-quoted string (with \" escapes), single-quoted string, or a # comment to end of line
TOML_COMMENT_RE = re.compile(r'"(?:\\.|[^"\\])*"' + r"|'[^']*'" + r"|#.*")

# Numeric literals inside a value, e.g. "10", "0.1.0", "3.5"
TOML_NUMBER_RE = re.compile(r"\d+(?:\.\d+)*")

TOML_DEFAULT_SECTION = "root"


def toml_strip_comment(line):
    def repl(m):
        if m.group(0).startswith("#"):
            return ""
        return m.group(0)
    return TOML_COMMENT_RE.sub(repl, line).strip()


def toml_section(line):
    m = TOML_SECTION_RE.match(line)
    if m is None:
        return None
    return m.group(1)


def toml_entries(text):
    section = TOML_DEFAULT_SECTION
    out = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        s = toml_strip_comment(raw)
        if s == "":
            continue
        sec = toml_section(s)
        if sec is not None:
            section = sec
            continue
        m = TOML_KEY_RE.match(s)
        if m:
            out.append({"line": line_no, "section": section, "key": m.group(1), "code_line": s, "value": m.group(2)})
    return out


def toml_base_fqn(uri, section, key):
    return f"{uri}::[{section}].{key}".replace("#", "")


def toml_defs(key):
    return sorted({key, key.replace("-", "_")})


def toml_literals(value):
    nums = TOML_NUMBER_RE.findall(value)
    return sorted(set(nums))[:5]


def toml_assign_fqns(bases):
    res = disambiguate_fqns([{"base_fqn": b} for b in bases])
    if "fqns" in res:
        fqns = list(res["fqns"])
    elif "items" in res:
        fqns = [it.get("fqn", it["base_fqn"]) for it in res["items"]]
    else:
        fqns = list(bases)
    duplicates = res.get("duplicates", [])
    return {"fqns": fqns, "duplicates": duplicates}


def toml_entry_part(uri, fqn, entry):
    n = entry["line"]
    return make_part(
        side="code",
        uri=uri,
        fqn=fqn,
        kind="config_key",
        start_line=n,
        end_line=n,
        enclosing_start=n,
        enclosing_end=n,
        context_path=[uri, f"[{entry['section']}]"],
        anchors={"defs": toml_defs(entry["key"]), "literals": toml_literals(entry["value"])},
        content_hash=norm_hash(entry["code_line"]),
        section_role="active",
        file_role="active_code",
    )


def parse_config_toml(uri, text):
    if not isinstance(uri, str) or uri == "":
        raise ValueError("uri must be a non-empty str")
    if not isinstance(text, str):
        raise ValueError("text must be a str")
    entries = toml_entries(text)
    bases = [toml_base_fqn(uri, e["section"], e["key"]) for e in entries]
    res = toml_assign_fqns(bases)
    parts = [toml_entry_part(uri, f, e) for f, e in zip(res["fqns"], entries)]
    return {"parts": parts, "duplicates": res["duplicates"]}
