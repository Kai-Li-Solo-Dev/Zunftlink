import hashlib
import re

FINE_MAX_LINES = 80

SIDES = ("spec", "code")
SECTION_ROLES = ("active", "reference", "snapshot")
FILE_ROLES = ("active_spec", "config_example", "active_code", "excluded")
LINK_STATUSES = ("linked", "unlinked", "missing_ref", "non_binding:reference", "non_binding:snapshot", "non_binding:ignored")
MATCH_BYS = ("@link", "qualified", "colocated", "unique", "file_ref", None)
PACKET_REASONS = ("suspect_spec", "suspect_code", "suspect_both", "orphan_code", "orphan_spec", "initial")


def is_valid_hash(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{12}", value) is not None


def norm_hash(text):
    if not isinstance(text, str):
        raise ValueError("text must be str")
    normalized = " ".join(text.split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12]


def is_nonempty_str(value):
    return isinstance(value, str) and value != ""


def is_line_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def is_str_list(value):
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def check_fqn_items(items):
    if not isinstance(items, list):
        raise ValueError("items must be list")
    for item in items:
        if not isinstance(item, dict) or not is_nonempty_str(item.get("base_fqn")):
            raise ValueError("invalid base_fqn")
        if "#" in item["base_fqn"]:
            raise ValueError("base_fqn must not contain #")
    return None


def disambiguate_fqns(items):
    check_fqn_items(items)
    seen = {}
    fqns = []
    for item in items:
        base = item["base_fqn"]
        seen[base] = seen.get(base, 0) + 1
        if seen[base] == 1:
            fqns.append(base)
        else:
            fqns.append(f"{base}#{seen[base]}")
    duplicates = {k: n for k, n in seen.items() if n > 1}
    return {"fqns": fqns, "duplicates": duplicates}


def check_part_lines(start_line, end_line, enclosing_start, enclosing_end):
    if not all(is_line_int(x) for x in (start_line, end_line, enclosing_start, enclosing_end)):
        raise ValueError("invalid part lines")
    ok = [start_line >= 1, end_line >= start_line, enclosing_start >= 1, enclosing_end >= enclosing_start]
    if not all(ok):
        raise ValueError("invalid part lines")
    return None


def check_part_fields(side, uri, fqn, kind, context_path, anchors, content_hash, section_role, file_role):
    ok = [
        side in SIDES,
        is_nonempty_str(uri),
        is_nonempty_str(fqn),
        is_nonempty_str(kind),
        section_role in SECTION_ROLES,
        file_role in FILE_ROLES,
        is_str_list(context_path),
        isinstance(anchors, dict),
        is_valid_hash(content_hash),
    ]
    if not all(ok):
        raise ValueError("invalid part fields")
    return None


def make_part(side, uri, fqn, kind, start_line, end_line, enclosing_start, enclosing_end, context_path, anchors, content_hash, section_role="active", file_role="active_spec"):
    check_part_lines(start_line, end_line, enclosing_start, enclosing_end)
    check_part_fields(side, uri, fqn, kind, context_path, anchors, content_hash, section_role, file_role)
    size = enclosing_end - enclosing_start + 1
    granularity = "fine" if size <= FINE_MAX_LINES else "coarse"
    id = f"{side}:{fqn}"
    return {
        "id": id,
        "side": side,
        "file_role": file_role,
        "section_role": section_role,
        "granularity": granularity,
        "physical": {
            "uri": uri,
            "range": {"start": start_line, "end": end_line},
            "enclosing_range": {"start": enclosing_start, "end": enclosing_end},
        },
        "logical": {"fqn": fqn, "kind": kind, "context_path": list(context_path)},
        "anchors": dict(anchors),
        "hash": content_hash,
    }


def check_link_fields(spec_id, spec_fqn, status, match_by, code_ids, file_refs, missing_files, spec_hash, code_hashes):
    ok = [
        is_nonempty_str(spec_id),
        is_nonempty_str(spec_fqn),
        status in LINK_STATUSES,
        match_by in MATCH_BYS,
        is_str_list(code_ids),
        is_str_list(file_refs),
        is_str_list(missing_files),
        is_valid_hash(spec_hash),
        isinstance(code_hashes, dict),
    ]
    if not all(ok):
        raise ValueError("invalid link fields")
    if not all(is_valid_hash(v) for v in code_hashes.values()):
        raise ValueError("invalid link fields")
    return None


def check_link_consistency(status, match_by, code_ids, file_refs, code_hashes):
    has_targets = len(code_ids) + len(file_refs) > 0
    linked_ok = any([status != "linked", all([has_targets, match_by is not None])])
    unlinked_ok = any([status == "linked", len(code_ids) == 0])
    keys_ok = set(code_hashes.keys()) == set(code_ids)
    rules = [
        (linked_ok, "linked requires targets and match_by"),
        (unlinked_ok, "non-linked must have no code_ids"),
        (keys_ok, "code_hashes keys must equal code_ids"),
    ]
    for is_valid, message in rules:
        if not is_valid:
            raise ValueError(message)
    return None


def make_link(spec_id, spec_fqn, status, match_by, code_ids, file_refs, missing_files, spec_hash, code_hashes):
    check_link_fields(spec_id, spec_fqn, status, match_by, code_ids, file_refs, missing_files, spec_hash, code_hashes)
    check_link_consistency(status, match_by, code_ids, file_refs, code_hashes)
    sorted_hashes = {k: code_hashes[k] for k in sorted(code_hashes)}
    return {"spec_id": spec_id, "spec_fqn": spec_fqn, "status": status, "match_by": match_by, "code_ids": sorted(set(code_ids)), "file_refs": sorted(set(file_refs)), "missing_files": sorted(set(missing_files)), "spec_hash": spec_hash, "code_hashes": sorted_hashes}


def is_packet_part(part):
    return isinstance(part, dict) and is_nonempty_str(part.get("id")) and isinstance(part.get("physical"), dict) and isinstance(part.get("logical"), dict)


def is_code_entry(entry):
    return isinstance(entry, (tuple, list)) and len(entry) == 2 and is_packet_part(entry[0]) and isinstance(entry[1], str)


def make_packet(spec_part, spec_snippet, code_entries, match_by, reason):
    ok = [reason in PACKET_REASONS, match_by in MATCH_BYS, is_packet_part(spec_part), isinstance(spec_snippet, str), isinstance(code_entries, list)]
    if not all(ok):
        raise ValueError("invalid packet")
    if not all(is_code_entry(e) for e in code_entries):
        raise ValueError("invalid packet")
    related = [{"id": p["id"], "physical": p["physical"], "logical": p["logical"], "snippet": s} for p, s in code_entries]
    related_sorted = sorted(related, key=lambda r: r["id"])
    return {"spec_id": spec_part["id"], "match_by": match_by, "reason": reason, "location": {"physical": spec_part["physical"], "logical": spec_part["logical"], "snippet": spec_snippet}, "relatedLocations": related_sorted}
