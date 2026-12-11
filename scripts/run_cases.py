"""Run every unit's cases (units/<unit>/cases_*.json) against the product module of the same name.

These are the cases Zunft's Architect wrote and Zunft's exam checked when each unit was built. This script
reads them the same way, but runs on any OS without Zunft or its sandbox, so CI can check them on every PR:
- "參數" are the arguments; "預期" is the expected return value, compared after a JSON round trip
  (a tuple counts as a list);
- "預期": {"丟出": "KeyError"} means the call must raise that exception type, and "訊息" (if given)
  must equal str(exception);
- every case runs in its own empty temporary folder; "先有的檔" files are written first and
  "跑完的檔" files must exist with that text afterwards.

Usage: python scripts/run_cases.py [unit ...]      (default: every unit)
Exit code 0 when every case passes, 1 otherwise.
"""
from __future__ import annotations

import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def plain(value):
    """The return value in the shape JSON can write, so it compares with the case file's "預期"."""
    try:
        return json.loads(json.dumps(value, ensure_ascii=False))
    except (TypeError, ValueError):
        return repr(value)


def write_files(files: dict | None) -> None:
    for path, text in (files or {}).items():
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        Path(path).write_text(text, encoding="utf-8")


def files_match(files: dict | None) -> bool:
    return all(Path(path).is_file() and Path(path).read_text(encoding="utf-8") == text
               for path, text in (files or {}).items())


def run_case(func, case: dict) -> str | None:
    """Run one case in the current folder. None when it passes, else what the function did."""
    want = case.get("預期")
    raises = isinstance(want, dict) and "丟出" in want
    write_files(case.get("先有的檔"))
    try:
        got = func(*case["參數"])
    except Exception as exc:  # the case decides whether this exception was expected
        if raises and type(exc).__name__ == want["丟出"] and ("訊息" not in want or str(exc) == want["訊息"]):
            return None
        return f"raised {type(exc).__name__}: {exc}"
    if not raises and plain(got) == want and files_match(case.get("跑完的檔")):
        return None
    return repr(got)


def run_file(module, cases_path: Path) -> list[str]:
    """Run every case in one cases file, each in its own empty folder. Returns one line per failed case."""
    data = json.loads(cases_path.read_text(encoding="utf-8"))
    func = getattr(module, data["函式"])
    failures = []
    home = os.getcwd()
    for case in data["題"]:
        with tempfile.TemporaryDirectory() as place:
            os.chdir(place)
            try:
                gave = run_case(func, case)
            finally:
                os.chdir(home)
        if gave is not None:
            failures.append(f"{cases_path.relative_to(ROOT).as_posix()}: {case['名字']}\n"
                            f"    expected {json.dumps(case.get('預期'), ensure_ascii=False)[:300]}\n"
                            f"    got      {gave[:300]}")
    return failures


def main(argv: list[str]) -> int:
    sys.path.insert(0, str(ROOT))
    units = argv or sorted(p.name for p in (ROOT / "units").iterdir() if p.is_dir())
    total, failures = 0, []
    for unit in units:
        module = importlib.import_module(unit)
        for cases_path in sorted((ROOT / "units" / unit).glob("cases_*.json")):
            total += len(json.loads(cases_path.read_text(encoding="utf-8"))["題"])
            failures += run_file(module, cases_path)
    for line in failures:
        print("FAIL " + line)
    print(f"{total - len(failures)}/{total} cases passed in {len(units)} units")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
