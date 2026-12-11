from pathlib import PurePosixPath

from model import make_link

STOPWORDS = frozenset({
    "build", "check", "run", "main", "init", "review", "test", "load", "save",
    "read", "write", "get", "set", "add", "del", "list", "show", "say", "over",
    "git", "details", "workspace", "metadata", "structure", "guard", "status",
    "config", "mode", "lang", "url", "model", "port", "path", "name", "type",
    "value", "data", "text", "line", "file", "dir", "root", "out", "err", "log",
    "ruff", "python", "rust",
})

STRATEGY_ORDER = ("@link", "qualified", "colocated", "unique")

BAD_REF_PREFIXES = ("/", "~", "path/to/")


def is_distinctive_symbol(sym):
    if not isinstance(sym, str):
        raise ValueError("sym must be str")
    is_snake = "_" in sym
    is_camel = sym != sym.lower() and sym != sym.upper()
    is_const = sym.isupper() and len(sym) >= 5
    gates = [len(sym) >= 4, sym.lower() not in STOPWORDS, any([is_snake, is_camel, is_const])]
    return all(gates)


def file_stem(uri):
    return PurePosixPath(uri).stem


def colocated_stems(anchors):
    stems = {file_stem(p) for p in anchors.get("paths", [])}
    stems |= {q.rsplit(".", 1)[0] for q in anchors.get("qualified", []) if "." in q}
    return sorted(stems)


def collect_code_matches(anchors, code_parts):
    finders = {
        "@link": match_explicit,
        "qualified": match_qualified,
        "colocated": match_colocated,
        "unique": match_unique,
    }
    ids = set()
    match_by = None
    for name in STRATEGY_ORDER:
        found = finders[name](anchors, code_parts)
        if found and match_by is None:
            match_by = name
        ids.update(found)
    return (sorted(ids), match_by)


def is_repo_relative_ref(path):
    return "/" in path and not path.startswith(BAD_REF_PREFIXES)


def resolve_paths(paths, all_files):
    refs = set()
    missing = set()
    for path in paths:
        hits = [f for f in all_files if path in (f, PurePosixPath(f).name)]
        if hits:
            refs.update(hits)
        elif is_repo_relative_ref(path):
            missing.add(path)
    return (sorted(refs), sorted(missing))


def non_binding_link(spec_part):
    anchors = spec_part["anchors"]
    role = spec_part["section_role"]
    if anchors.get("ignored") is True:
        status = "non_binding:ignored"
    elif role != "active":
        status = f"non_binding:{role}"
    else:
        return None
    return make_link(spec_part["id"], spec_part["logical"]["fqn"], status, None, [], [], [], spec_part["hash"], {})


def match_explicit(anchors, code_parts):
    links = set(anchors.get("explicit_links", []))
    if not links:
        return []
    parts = code_parts["parts"] if isinstance(code_parts, dict) else code_parts
    return sorted({p["id"] for p in parts if p["logical"]["fqn"] in links})


def match_colocated(anchors, code_parts):
    stems = colocated_stems(anchors)
    if not stems:
        return []
    parts = code_parts["parts"] if isinstance(code_parts, dict) else code_parts
    syms = set(anchors.get("symbols", []))
    return sorted({p["id"] for p in parts if file_stem(p.get("physical", {}).get("uri", p.get("uri", ""))) in stems and syms & set(p["anchors"].get("defs", []))})


def match_unique(anchors, code_parts):
    if isinstance(code_parts, dict):
        by_def = code_parts["by_def"]
    else:
        by_def = {}
        for p in code_parts:
            list(map(lambda s: by_def.setdefault(s, []).append(p["id"]), p["anchors"].get("defs", [])))
    syms = list(filter(is_distinctive_symbol, anchors.get("symbols", [])))
    hits_list = list(filter(lambda h: 1 <= len(h) <= 3, map(lambda s: by_def.get(s, ()), syms)))
    return sorted({pid for h in hits_list for pid in h})


def link_spec_part(spec_part, code_parts, all_files):
    nb = non_binding_link(spec_part)
    if nb is not None:
        return nb
    anchors = spec_part["anchors"]
    code_ids, code_by = collect_code_matches(anchors, code_parts)
    file_refs, missing = resolve_paths(anchors.get("paths", []), all_files)
    table = [
        (bool(code_ids), "linked", code_by),
        (bool(file_refs), "linked", "file_ref"),
        (bool(missing), "missing_ref", None),
    ]
    status, match_by = next(((s, m) for hit, s, m in table if hit), ("unlinked", None))
    by_id = code_parts["hash_by_id"] if isinstance(code_parts, dict) else dict(map(lambda p: (p["id"], p["hash"]), code_parts))
    code_hashes = dict(map(lambda i: (i, by_id[i]), code_ids))
    return make_link(spec_part["id"], spec_part["logical"]["fqn"], status, match_by, code_ids, file_refs, missing, spec_part["hash"], code_hashes)


def build_links(spec_parts, code_parts, all_files):
    if not all(map(lambda x: isinstance(x, list), (spec_parts, code_parts, all_files))):
        raise ValueError("spec_parts, code_parts and all_files must be lists")
    by_def, hash_by_id = {}, {}
    for p in code_parts:
        hash_by_id[p["id"]] = p["hash"]
        list(map(lambda s: by_def.setdefault(s, []).append(p["id"]), p["anchors"].get("defs", [])))
    idx = {"parts": code_parts, "by_def": by_def, "hash_by_id": hash_by_id}
    return list(map(lambda sp: link_spec_part(sp, idx, all_files), spec_parts))


def match_qualified(anchors, code_parts):
    pairs = set(map(lambda q: tuple(q.rsplit(".", 1)), filter(lambda q: "." in q, anchors.get("qualified", []))))
    if not pairs:
        return []
    parts = code_parts["parts"] if isinstance(code_parts, dict) else code_parts
    return sorted({p["id"] for p in parts for s in p["anchors"].get("defs", []) if (file_stem(p.get("physical", {}).get("uri", p.get("uri", ""))), s) in pairs})
