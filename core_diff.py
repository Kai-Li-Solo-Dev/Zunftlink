from typing import Any


def find_missing_codes(code_ids: list[str], current_code_ids: list[str]) -> list[str]:
    present = set(current_code_ids)
    return [cid for cid in code_ids if cid not in present]


def classify_orphan(old: dict, cur: dict | None, current_code_ids: list[str]) -> dict | None:
    missing_codes = find_missing_codes(old["code_ids"], current_code_ids)
    if cur is None and missing_codes:
        return {"spec_id": old["spec_id"], "reason": "orphan_both", "missing_codes": missing_codes, "old_link": old}
    if cur is None:
        return {"spec_id": old["spec_id"], "reason": "orphan_spec", "missing_codes": [], "old_link": old}
    if missing_codes:
        return {"spec_id": old["spec_id"], "reason": "orphan_code", "missing_codes": missing_codes, "old_link": old}
    return None


def changed_code_ids(old_hashes, cur_hashes):
    return sorted([cid for cid, h in cur_hashes.items() if old_hashes.get(cid) != h])


def classify_suspect(old, cur):
    spec_changed = cur["spec_hash"] != old["spec_hash"]
    changed_codes = changed_code_ids(old["code_hashes"], cur["code_hashes"])
    reasons = {
        (True, True): "suspect_both",
        (True, False): "suspect_spec",
        (False, True): "suspect_code",
    }
    reason = reasons.get((spec_changed, bool(changed_codes)))
    if reason is None:
        return None
    return {"spec_id": old["spec_id"], "reason": reason, "changed_codes": changed_codes, "link": cur}


def classify_link(old, cur, current_code_ids):
    orphan = classify_orphan(old, cur, current_code_ids)
    if orphan is not None:
        return ("orphan", orphan)
    suspect = classify_suspect(old, cur)
    if suspect is not None:
        return ("suspect", suspect)
    return ("clean", old["spec_id"])


def compute_added(baseline_links: list[dict], current_links: list[dict]) -> list[str]:
    was_linked = {l["spec_id"] for l in baseline_links if l.get("status") == "linked"}
    return sorted({l["spec_id"] for l in current_links if l.get("status") == "linked" and l["spec_id"] not in was_linked})


def diff_link_maps(baseline_links, current_links, current_code_ids):
    for name, value in (("baseline_links", baseline_links), ("current_links", current_links), ("current_code_ids", current_code_ids)):
        if not isinstance(value, list):
            raise ValueError(f"{name} must be a list")
    cur_by_id = {l["spec_id"]: l for l in current_links}
    buckets = {"clean": [], "suspect": [], "orphan": []}
    for old in baseline_links:
        if old.get("status") == "linked":
            kind, item = classify_link(old, cur_by_id.get(old["spec_id"]), current_code_ids)
            buckets[kind].append(item)
    added = compute_added(baseline_links, current_links)
    return {
        "clean": sorted(buckets["clean"]),
        "suspects": sorted(buckets["suspect"], key=lambda d: d["spec_id"]),
        "orphans": sorted(buckets["orphan"], key=lambda d: d["spec_id"]),
        "added": added,
    }
