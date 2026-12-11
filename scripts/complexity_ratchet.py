"""Complexity ratchet, the same one Zunft runs on itself.

Every function in the product modules that ruff C901 counts over 10 is listed in `scripts/complexity_baseline.json`
with its current complexity. CI runs this script and fails when:
- a function not in the baseline goes over 10 (new or moved code must stay at 10 or below);
- a listed function gets more complex than its baseline;
- the baseline is stale: a listed function got simpler or dropped to 10 or below, and the baseline was
  not lowered. Lowering it keeps the improvement from quietly coming back.

Usage:
    python scripts/complexity_ratchet.py            # check (what CI runs)
    python scripts/complexity_ratchet.py --update   # rewrite the baseline from the current code

The key is "<file>::<function name>"; ruff gives no class name, so two functions with the same name in one
file share a key and are compared as a sorted list.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "scripts" / "complexity_baseline.json"
# The product modules sit at the repository root; pyproject.toml lists them.
TARGET = ["model.py", "linker.py", "core_diff.py", "core_guide.py", "readers_spec.py",
          "reader_python.py", "reader_rust.py", "reader_toml.py", "store.py", "cli.py"]
MESSAGE_RE = re.compile(r"^`(?P<name>[^`]+)` is too complex \((?P<cc>\d+) > \d+\)$")


def measure() -> dict[str, list[int]]:
    """Run ruff C901 on the harness and return {"<file>::<name>": [cc, ...]} (sorted, highest first)."""
    done = subprocess.run(
        ["ruff", "check", "--select", "C901", "--output-format", "json", "--exit-zero", *TARGET],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    found: dict[str, list[int]] = {}
    for item in json.loads(done.stdout):
        match = MESSAGE_RE.match(item["message"])
        if match is None:
            raise ValueError(f"unexpected ruff C901 message: {item['message']!r}")
        path = Path(item["filename"]).resolve().relative_to(ROOT).as_posix()
        found.setdefault(f"{path}::{match['name']}", []).append(int(match["cc"]))
    return {key: sorted(ccs, reverse=True) for key, ccs in sorted(found.items())}


def compare(baseline: dict[str, list[int]], current: dict[str, list[int]]) -> tuple[list[str], list[str]]:
    """Return (worse, stale): lines for code that got more complex, and for baseline entries that are too high."""
    worse, stale = [], []
    for key in sorted(set(baseline) | set(current)):
        allowed, now = baseline.get(key, []), current.get(key, [])
        for i, cc in enumerate(now):
            limit = allowed[i] if i < len(allowed) else 10
            if cc > limit:
                worse.append(f"{key}: complexity {cc}, allowed {limit}")
            elif cc < limit:
                stale.append(f"{key}: complexity {cc}, baseline {limit}")
        for limit in allowed[len(now):]:
            stale.append(f"{key}: now 10 or below (or gone), baseline {limit}")
    return worse, stale


def main(argv: list[str]) -> int:
    current = measure()
    if argv[1:] == ["--update"]:
        rows = [f"  {json.dumps(key)}: {json.dumps(ccs)}" for key, ccs in current.items()]
        BASELINE.write_text("{\n" + ",\n".join(rows) + "\n}\n", encoding="utf-8")
        print(f"baseline written: {sum(map(len, current.values()))} functions over 10")
        return 0
    worse, stale = compare(json.loads(BASELINE.read_text(encoding="utf-8")), current)
    for line in worse:
        print(f"MORE COMPLEX: {line}")
    for line in stale:
        print(f"SIMPLER (lower the baseline): {line}")
    if worse:
        print("Split the function so it stays at or below its limit (10 for new code). See #30.")
    if stale:
        print("Good: run `python scripts/complexity_ratchet.py --update` and commit the baseline to lock this in.")
    if worse or stale:
        return 1
    print(f"complexity ratchet OK: {sum(map(len, current.values()))} functions over 10, none worse than the baseline")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
