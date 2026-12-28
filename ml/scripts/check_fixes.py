"""
Tests whether the corrections for wrong results are really right, not only lucky.

Each program in ml/data/heldout/wrong_results.json prints a wrong result. Its correction is run a second
time with other values that the tutor never saw. Only then a lucky change can be told from a real one.
In half of the programs no small change is right: there the tutor must not show a solution.

    backend\\.venv\\Scripts\\python.exe ml\\scripts\\check_fixes.py

The programs are our own, so they run without the sandbox. Never use them for training.
"""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["RUNNER_TYPE"] = "local"
sys.path.insert(0, os.path.join(ROOT, "backend"))

from app.diagnosis import WRONG_OUTPUT, Failure, diagnose, normalise, repair  # noqa: E402
from app.runner import get_runner  # noqa: E402


def output(language: str, code: str) -> str:
    runner = get_runner()
    result = {"java": runner.run_java, "cpp": runner.run_cpp}.get(language, runner.run_python)(code, timeout_seconds=15)
    return normalise(result.stdout) if result.exit_code == 0 else f"failed: {result.stderr[:200]}"


def check(p: dict) -> dict:
    right, wrong = output(p["language"], p["right"]), output(p["language"], p["wrong"])
    if "blocked the compiled program" in right + wrong:
        return {"title": p["title"], "language": p["language"], "small": p["small"], "answer": "blocked", "mistake": "-", "change": "Windows blocked it: not tested"}
    if right == wrong or right.startswith("failed"):
        raise SystemExit(f"'{p['title']}' does not show a wrong result: {right} / {wrong}")
    f = Failure(p["language"], p["wrong"], f"{WRONG_OUTPUT}\n{wrong}\n", expected_output=right)
    found, fixed = diagnose(f), repair(f)
    other = lambda code: output(p["language"], code.replace(p["call"], p["other_call"]))
    answer = "none" if not fixed.code else "right" if other(fixed.code) == other(p["right"]) else "LUCKY"
    return {"title": p["title"], "language": p["language"], "small": p["small"], "answer": answer,
            "mistake": found.mistake if found else "-", "change": "; ".join(fixed.summaries)}


def main() -> None:
    with open(os.path.join(ROOT, "ml", "data", "heldout", "wrong_results.json"), encoding="utf-8") as fh:
        programs = json.load(fh)
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(check, programs))
    for r in rows:
        print(f"{r['language']:7}{'small ' if r['small'] else 'deeper'} {r['answer']:6} {r['title']:20} {r['mistake']:20} {r['change']}")
    for small, name in ((True, "A small change is right"), (False, "No small change is right")):
        group = [r["answer"] for r in rows if r["small"] is small]
        print(f"{name}: {len(group)} programs, solution right {group.count('right')}, lucky {group.count('LUCKY')}, none shown {group.count('none')}")


if __name__ == "__main__":
    main()
