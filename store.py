import json
import os
import tomllib
from pathlib import Path

from model import is_nonempty_str, make_packet

# Shared constants (data only, no functions). Tuples so callers must copy into fresh lists.
CONFIG_FILENAME = "zunftlink.toml"
STORE_FILENAME = ".zunftlink.json"

DEFAULT_SPEC_GLOBS = ("*.md", "docs/**/*.md", "*.toml.example", "docs/**/*.toml.example")
DEFAULT_EXCLUDE_DIRS = (
    ".git", "node_modules", "target", "dist", "build", "__pycache__", ".venv", "venv",
    "tests", "test", "archive", "research", "examples", "benches",
)
DEFAULT_EXCLUDE_FILES = (
    "LICENSE", "LICENSE.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md",
)
DEFAULT_MAX_DEPTH = 6


def config_str_list(table, key):
    if key not in table:
        return None
    value = table[key]
    if not isinstance(value, list) or not all(is_nonempty_str(v) for v in value):
        raise ValueError(f"{key} must be a list of non-empty str")
    return list(value)


def merge_config(table):
    cfg = {
        "spec_globs": list(DEFAULT_SPEC_GLOBS),
        "exclude_dirs": list(DEFAULT_EXCLUDE_DIRS),
        "exclude_files": list(DEFAULT_EXCLUDE_FILES),
        "max_depth": DEFAULT_MAX_DEPTH,
    }
    globs = config_str_list(table, "spec_globs")
    if globs is not None:
        cfg["spec_globs"] = globs
    for key in ("exclude_dirs", "exclude_files"):
        extra = config_str_list(table, key)
        if extra is not None:
            cfg[key] = sorted(set(cfg[key]) | set(extra))
    md = table.get("max_depth", cfg["max_depth"])
    if type(md) is not int or md < 1:
        raise ValueError("max_depth must be an int >= 1")
    cfg["max_depth"] = md
    return cfg


def load_config(root_dir):
    if not is_nonempty_str(root_dir):
        raise ValueError("root_dir must be a non-empty str")
    path = Path(root_dir) / CONFIG_FILENAME
    if not path.is_file():
        return merge_config({})
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        raise ValueError("invalid zunftlink.toml")
    table = raw["zunftlink"] if isinstance(raw.get("zunftlink"), dict) else raw
    return merge_config(table)


def save_store(root_dir, data):
    if not is_nonempty_str(root_dir):
        raise ValueError("root_dir must be a non-empty str")
    check_store_data(data)
    path = os.path.join(root_dir, STORE_FILENAME)
    text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def load_store(root_dir):
    if not is_nonempty_str(root_dir):
        raise ValueError("root_dir must be a non-empty str")
    path = os.path.join(root_dir, STORE_FILENAME)
    if not os.path.isfile(path):
        return None
    try:
        obj = json.loads(Path(path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError("invalid store JSON")
    if not isinstance(obj, dict) or not isinstance(obj.get("links"), list):
        raise ValueError("store must be a dict with a links list")
    return obj


def check_slice_part(part):
    phys = part.get("physical") if isinstance(part, dict) else None
    if not isinstance(phys, dict):
        raise ValueError("part.physical must be a dict")
    uri = phys.get("uri")
    if not is_nonempty_str(uri):
        raise ValueError("physical.uri must be a non-empty str")
    start, end = slice_range(phys.get("enclosing_range"))
    return (uri, start, end)


def read_enclosing_slice(root_dir, part):
    if not is_nonempty_str(root_dir):
        raise ValueError("root_dir must be a non-empty str")
    uri, start, end = check_slice_part(part)
    root = Path(root_dir).resolve()
    target = (root / uri).resolve()
    if not target.is_relative_to(root):
        raise ValueError("path escapes root_dir")
    if not target.is_file():
        return ""
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[start - 1:end])


def check_store_data(data):
    if not isinstance(data, dict):
        raise ValueError("data must be a dict")
    if type(data.get("version")) is not int:
        raise ValueError("data.version must be an int")
    links = data.get("links")
    if not isinstance(links, list) or not all(map(lambda x: isinstance(x, dict), links)):
        raise ValueError("data.links must be a list of dicts")
    if not isinstance(data.get("meta"), dict):
        raise ValueError("data.meta must be a dict")
    return None


def slice_range(rng):
    if not isinstance(rng, dict):
        raise ValueError("invalid enclosing_range")
    start = rng.get("start", rng.get("startLine"))
    end = rng.get("end", rng.get("endLine"))
    if type(start) is not int or type(end) is not int or start < 1 or start > end:
        raise ValueError("invalid enclosing_range")
    return (start, end)


def build_suspect_packets(root_dir, suspects, spec_parts, code_parts):
    if not is_nonempty_str(root_dir):
        raise ValueError("root_dir must be a non-empty str")
    if not all(map(lambda x: isinstance(x, list), (suspects, spec_parts, code_parts))):
        raise ValueError("suspects, spec_parts, code_parts must be lists")
    spec_by_id = dict(map(lambda p: (p["id"], p), spec_parts))
    code_by_id = dict(map(lambda p: (p["id"], p), code_parts))
    packets = []
    for suspect in suspects:
        spec_part = spec_by_id.get(suspect["spec_id"])
        if spec_part is None:
            continue
        spec_snippet = read_enclosing_slice(root_dir, spec_part)
        cparts = list(filter(None, map(code_by_id.get, suspect["link"]["code_ids"])))
        code_entries = list(map(lambda cp: (cp, read_enclosing_slice(root_dir, cp)), cparts))
        packets.append(make_packet(spec_part, spec_snippet, code_entries, suspect["link"]["match_by"], suspect["reason"]))
    return sorted(packets, key=lambda p: p["spec_id"])
