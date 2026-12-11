import argparse
import fnmatch
import json
import os
import re
import sys
import types
from pathlib import PurePosixPath

import model
import linker
import core_diff
import core_guide
import readers_spec
from readers_spec import parse_markdown, parse_toml_example
from reader_python import parse_python
from reader_rust import parse_rust
from reader_toml import parse_config_toml
import store

# reader_python, reader_rust and store are not in the upstream unit list, so they may
# be absent when this unit is loaded on its own. Fall back to an empty placeholder
# module so the import does not fail. Calls stay module-qualified, so tests can
# monkeypatch attributes on the placeholder (for example store.save_store).
try:
    import reader_python
except ModuleNotFoundError:
    reader_python = types.ModuleType("reader_python")

try:
    import reader_rust
except ModuleNotFoundError:
    reader_rust = types.ModuleType("reader_rust")

try:
    import store
except ModuleNotFoundError:
    store = types.ModuleType("store")

# Exact message returned (exit_code 2) when no baseline store exists.
NO_BASELINE_MSG = "No baseline found (.zunftlink.json). Run `zunftlink scan` first.\n"

# Lower-cased basename prefixes that are always excluded (case-insensitive startswith).
EXCLUDE_PREFIXES = ("license", "changelog", "contributing", "security")

# Exact basenames of config TOML files treated as code.
CODE_BASENAMES = ("pyproject.toml", "Cargo.toml")

# fullmatch against a BASENAME: matches .py (but not test_*.py / *_test.py), .rs,
# pyproject.toml, Cargo.toml.
CODE_FILE_RE = re.compile(r"(?!test_)[^/]*(?<!_test)\.py|[^/]*\.rs|pyproject\.toml|Cargo\.toml")

# Parser dispatch key -> (side, module name, function name).
# Keys: ".md", ".toml.example", ".py", ".rs", "config.toml" (pyproject.toml / Cargo.toml).
PARSER_TABLE = {
    ".md": ("spec", "readers_spec", "parse_markdown"),
    ".toml.example": ("spec", "readers_spec", "parse_toml_example"),
    ".py": ("code", "reader_python", "parse_python"),
    ".rs": ("code", "reader_rust", "parse_rust"),
    "config.toml": ("code", "reader_toml", "parse_config_toml"),
}

# Module name -> module object; always resolve the parser with getattr at call time.
PARSER_MODULES = {
    "readers_spec": readers_spec,
    "reader_python": reader_python,
    "reader_rust": reader_rust,
    "reader_toml": None,
}

try:
    import reader_toml
except ModuleNotFoundError:
    reader_toml = types.ModuleType("reader_toml")
PARSER_MODULES["reader_toml"] = reader_toml


def is_excluded_file(rel, config):
    p = PurePosixPath(rel)
    name = p.name
    return len(p.parts) > config["max_depth"] or name.lower().startswith(EXCLUDE_PREFIXES) or name in config["exclude_files"]


def file_kind(rel, config):
    name = PurePosixPath(rel).name
    globs = config["spec_globs"] + [g.replace("**/", "") for g in config["spec_globs"]]
    if any(fnmatch.fnmatchcase(rel, g) for g in globs):
        return "spec_files"
    if CODE_FILE_RE.fullmatch(name):
        return "code_files"
    return "other_files"


def collect_repo_files(root_dir, config):
    buckets = {"spec_files": [], "code_files": [], "other_files": [], "all_files": []}
    for cur, dirs, files in os.walk(root_dir):
        dirs[:] = sorted(set(dirs) - set(config["exclude_dirs"]))
        rel_dir = PurePosixPath(os.path.relpath(cur, root_dir))
        for name in sorted(files):
            rel = (rel_dir / name).as_posix()
            if is_excluded_file(rel, config):
                continue
            buckets["all_files"].append(rel)
            buckets[file_kind(rel, config)].append(rel)
    return {
        "spec_files": sorted(buckets["spec_files"]),
        "code_files": sorted(buckets["code_files"]),
        "all_files": sorted(buckets["all_files"]),
    }


def parse_file(uri, text):
    name = PurePosixPath(uri).name
    if name.endswith(".toml.example"):
        key = ".toml.example"
    elif name in CODE_BASENAMES:
        key = "config.toml"
    else:
        key = PurePosixPath(uri).suffix
    entry = PARSER_TABLE.get(key)
    if entry is None:
        return {"side": "none", "parts": [], "duplicates": {}}
    side, mod_name, fn_name = entry
    res = getattr(PARSER_MODULES[mod_name], fn_name)(uri, text)
    if isinstance(res, dict):
        return {"side": side, "parts": res.get("parts", []), "duplicates": res.get("duplicates") or {}}
    return {"side": side, "parts": res, "duplicates": {}}


def scan_repo(root_dir):
    config = store.load_config(root_dir)
    files = collect_repo_files(root_dir, config)
    spec_parts, code_parts, duplicates = [], [], {}
    buckets = {"spec": spec_parts, "code": code_parts, "none": []}
    for uri in files["spec_files"] + files["code_files"]:
        with open(os.path.join(root_dir, uri), encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        res = parse_file(uri, text)
        buckets[res["side"]].extend(res["parts"])
        duplicates.update(res["duplicates"])
    links = linker.build_links(spec_parts, code_parts, files["all_files"])
    return {"spec_parts": spec_parts, "code_parts": code_parts, "links": links, "duplicates": duplicates, "files": files}


def cmd_check(root_dir, as_json=False):
    baseline = store.load_store(root_dir)
    if baseline is None:
        return {"exit_code": 2, "output": NO_BASELINE_MSG}
    current = scan_repo(root_dir)
    diff = core_diff.diff_link_maps(baseline["links"], current["links"], [p["id"] for p in current["code_parts"]])
    packets = store.build_suspect_packets(root_dir, diff["suspects"], current["spec_parts"], current["code_parts"])
    if as_json:
        output = json.dumps({"clean": len(diff["clean"]), "added": len(diff["added"]), "suspects": packets, "orphans": diff["orphans"]}, indent=2, ensure_ascii=False) + "\n"
    else:
        output = format_check_text(diff, packets)
    exit_code = int(bool(diff["suspects"] or diff["orphans"]))
    return {"exit_code": exit_code, "output": output}


def unlinked_spec_parts(links, spec_parts, file_filter):
    ids = {l["spec_id"] for l in links if l["status"] == "unlinked"}
    return [p for p in spec_parts if p["id"] in ids and file_filter in (None, p["physical"]["uri"])]


def cmd_scan(root_dir):
    current = scan_repo(root_dir)
    files = current["files"]
    links = current["links"]
    meta = {
        "spec_files": len(files["spec_files"]),
        "code_files": len(files["code_files"]),
        "spec_parts": len(current["spec_parts"]),
        "code_parts": len(current["code_parts"]),
        "duplicates": current["duplicates"],
    }
    path = store.save_store(root_dir, {"version": 1, "links": links, "meta": meta})
    statuses = [l["status"] for l in links]
    linked = statuses.count("linked")
    unlinked = statuses.count("unlinked")
    non_binding = len(links) - linked - unlinked
    lines = [
        f"Scanned {meta['spec_files']} spec files, {meta['code_files']} code files",
        f"Parts: {meta['spec_parts']} spec, {meta['code_parts']} code",
        f"Links: {linked} linked, {unlinked} unlinked, {non_binding} non_binding",
    ] + [f"WARNING duplicate fqn: {k}" for k in sorted(current["duplicates"])] + [f"Baseline saved: {path}"]
    return {"exit_code": 0, "output": "\n".join(lines) + "\n", "store_path": path}


def cmd_guide(root_dir, file_filter=None, include_all=False, max_items=10):
    current = scan_repo(root_dir)
    parts = unlinked_spec_parts(current["links"], current["spec_parts"], file_filter)
    items = []
    for part in parts:
        item = guide_item(root_dir, part, include_all, current["code_parts"])
        if item is not None:
            items.append(item)
    repo_name = os.path.basename(os.path.abspath(root_dir))
    rendered = core_guide.render_fix_guide(repo_name, len(parts), items, max_items=max_items)
    return {"exit_code": 0, "output": rendered}


def replace_link(links, spec_id, cur):
    ids = [l["spec_id"] for l in links]
    if spec_id not in ids:
        return links + ([cur] if cur is not None else [])
    out = list(links)
    idx = ids.index(spec_id)
    if cur is None:
        out.pop(idx)
    else:
        out[idx] = cur
    return out


def cmd_clear(root_dir, spec_id=None):
    if spec_id is None:
        return cmd_scan(root_dir)
    current = scan_repo(root_dir)
    baseline = store.load_store(root_dir)
    if baseline is None:
        return {"exit_code": 2, "output": NO_BASELINE_MSG}
    cur = next((l for l in current["links"] if l["spec_id"] == spec_id), None)
    data = dict(baseline)
    data["links"] = replace_link(baseline["links"], spec_id, cur)
    path = store.save_store(root_dir, data)
    action = "removed" if cur is None else "updated"
    return {"exit_code": 0, "output": f"Cleared {spec_id}: {action}\nBaseline saved: {path}\n"}


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="zunftlink")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan")
    scan.add_argument("dir", nargs="?", default=".")
    check = sub.add_parser("check")
    check.add_argument("dir", nargs="?", default=".")
    check.add_argument("--json", action="store_true", dest="json")
    guide = sub.add_parser("guide")
    guide.add_argument("dir", nargs="?", default=".")
    guide.add_argument("--file", dest="file", default=None)
    guide.add_argument("--all", action="store_true", dest="all")
    guide.add_argument("--max", type=int, default=10, dest="max")
    clear = sub.add_parser("clear")
    clear.add_argument("dir", nargs="?", default=".")
    clear.add_argument("--id", dest="id", default=None)
    return vars(parser.parse_args(argv))


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    args = parse_args(argv)
    if args["command"] == "scan":
        res = cmd_scan(args["dir"])
    elif args["command"] == "check":
        res = cmd_check(args["dir"], as_json=args["json"])
    elif args["command"] == "guide":
        res = cmd_guide(args["dir"], file_filter=args["file"], include_all=args["all"], max_items=args["max"])
    else:
        res = cmd_clear(args["dir"], spec_id=args["id"])
    print(res["output"], end="")
    return int(res["exit_code"])


def guide_item(root_dir, spec_part, include_all, code_parts):
    text = store.read_enclosing_slice(root_dir, spec_part)
    reasons = core_guide.classify_rule(spec_part, text, include_all=include_all)
    if not reasons:
        return None
    physical = spec_part["physical"]
    rng = physical["range"]
    context = " > ".join(spec_part["logical"]["context_path"])
    flat_codes = list(map(lambda p: {"fqn": p["logical"]["fqn"], "uri": p["physical"]["uri"], "line": p["physical"]["range"]["start"], "literals": p["anchors"].get("literals", [])}, code_parts))
    candidates = core_guide.rank_candidates(text, context, physical["uri"], spec_part["anchors"].get("literals", []), flat_codes)
    return {"uri": physical["uri"], "start_line": rng["start"], "end_line": rng["end"], "context": context, "reasons": reasons, "text": text, "candidates": candidates}


def format_check_text(diff, packets):
    lines = [f"clean={len(diff['clean'])} added={len(diff['added'])} suspect={len(diff['suspects'])} orphan={len(diff['orphans'])}"]
    for packet in packets:
        lines.append(f"[suspect] {packet.get('spec_id', packet.get('id', ''))} reason={packet.get('reason', '')}")
        lines.append(json.dumps(packet, indent=2, ensure_ascii=False, sort_keys=True))
    for orphan in diff["orphans"]:
        lines.append(f"[orphan] {orphan['spec_id']} reason={orphan['reason']} missing={', '.join(orphan.get('missing_codes', []))}")
    return "\n".join(lines) + "\n"
