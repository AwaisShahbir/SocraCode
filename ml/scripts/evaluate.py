"""
Tests the complete tutor the way a student meets it, and writes docs/evaluation.md.

For each hand-written program in ml/data/heldout/student_programs.json (none is used for training):
run the wrong version in the sandbox, send it to the server, open all five hints, and check
  1. the category and the line,
  2. levels 1 to 3 never contain the correction (leak rate),
  3. level 5: the corrected program is run and must print what the right version prints.

    backend\\.venv\\Scripts\\python.exe ml\\scripts\\evaluate.py      (needs Docker)
"""

import json
import os
import re
import sys
import tempfile
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FOLDER = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
# One thread for the maths libraries: each thread would reserve memory.
os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
os.environ.update(SOCRA_DB_PATH=os.path.join(FOLDER.name, "evaluation.db"), RUNNER_TYPE="docker", SOCRA_RATE_LIMIT_ATTEMPTS="9999", SOCRA_RATE_LIMIT_HINTS="9999")
sys.path.insert(0, os.path.join(ROOT, "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app.db.database import init_db  # noqa: E402
from app.diagnosis import normalise  # noqa: E402
from app.main import app  # noqa: E402
from app.runner import get_runner  # noqa: E402


def run(program: dict, code: str):
    runner = get_runner()
    start = {"java": runner.run_java, "cpp": runner.run_cpp}.get(program["language"], runner.run_python)
    return start(code, stdin=program["stdin"])


def squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def leaks(hint: str, program: dict) -> bool:
    """Does the hint contain a line that is only in the right version?"""
    wrong = {squash(row) for row in program["wrong"].splitlines()}
    return any(len(squash(row)) > 3 and squash(row) not in wrong and squash(row) in squash(hint) for row in program["right"].splitlines())


def test_program(client: TestClient, program: dict) -> dict:
    right, wrong = run(program, program["right"]), run(program, program["wrong"])
    if right.exit_code != 0:
        raise SystemExit(f"The right version of '{program['title']}' does not work: {right.stderr[:300]}")
    clean = wrong.exit_code == 0 and not wrong.timed_out
    if clean and normalise(wrong.stdout) == normalise(right.stdout):
        raise SystemExit(f"The wrong version of '{program['title']}' shows no mistake.")
    answer = client.post("/attempts", json={
        "language": program["language"], "code": program["wrong"], "stdin": program["stdin"], "timed_out": wrong.timed_out,
        "error_text": wrong.stdout if clean else wrong.stderr or "Execution failed",
        "expected_output": right.stdout if clean else None,
    })
    answer.raise_for_status()
    attempt = answer.json()
    hints = [client.post(f"/attempts/{attempt['id']}/hint").json() for _ in range(5)]
    solution = hints[4].get("solution_code")
    fixed = run(program, solution) if solution else None
    return {
        **program, "clean": clean, "found": attempt["category"], "found_line": attempt["buggy_line"],
        "leaks": [h["level"] for h in hints[:3] if leaks(h["text"], program)],
        "example": bool(hints[3].get("example_code")),
        # Level 4 may show a similar program, but not the student's own corrected line.
        "example_leaks": leaks(hints[3].get("example_code") or "", program),
        "offered": bool(solution), "fixed": bool(fixed and fixed.exit_code == 0 and normalise(fixed.stdout) == normalise(right.stdout)),
    }


# The only result on programs that nobody had tuned the tutor for. Keep it when the programs stay the same.
FIRST_RUN = """**First run (2026-12-23), before anything was changed because of these programs: right category 35 of 36 (97%), right line 26 of 36 (72%), level 5 works 28 of 36 (78%), leaks 0 of 108.** Quote these numbers. Afterwards four general weaknesses were repaired (missing `return` in C++, misspelled standard names, a missing quote before `<<`, counting down from `len(list)`) and two guesses at level 5 were corrected (a loop step of 1 without a reason, a missing space when text is closed), so the table above is no longer a test with unknown programs. The next honest number needs new ones."""


def percent(part: int, whole: int) -> str:
    return f"{part} of {whole} ({100 * part / whole:.0f}%)" if whole else "-"


def table(head: list, rows: list) -> str:
    return "\n".join("| " + " | ".join(map(str, row)) + " |" for row in [head, ["---"] * len(head), *rows])


def precision_recall(m: dict) -> list:
    matrix, rows = m["confusion_matrix"], []
    for i, name in enumerate(m["categories"]):
        there, said = sum(matrix[i]), sum(row[i] for row in matrix)
        rows.append([name, there, f"{matrix[i][i] / said:.0%}" if said else "-", f"{matrix[i][i] / there:.0%}" if there else "-"])
    return rows


def report(results: list, model: dict, ranker: dict) -> str:
    count = lambda rows, key: percent(sum(bool(key(r)) for r in rows), len(rows))
    category, line = (lambda r: r["found"] == r["category"]), (lambda r: r["found_line"] == r["line"])
    groups = defaultdict(list)
    for r in results:
        groups[{"python": "Python", "java": "Java", "cpp": "C++"}[r["language"]]].append(r)
        groups["With an error message" if not r["clean"] else "Wrong result, no error"].append(r)
    groups["All"] = results
    rows = [[name, count(g, category), count(g, line), count(g, lambda r: r["fixed"])] for name, g in groups.items()]
    missed = [[r["language"], r["title"], r["category"], r["found"], f"{r['line']} / {r['found_line']}", "yes" if r["fixed"] else "wrong fix shown" if r["offered"] else "no fix shown"]
              for r in results if not (category(r) and line(r) and r["fixed"])]
    names = model["pytorch_nn"]["categories"]
    matrix = lambda m: table(["Really / answered", *names], [[names[i], *row] for i, row in enumerate(m["confusion_matrix"])])
    languages = "\n\n".join(f"### {title}\n\nAccuracy {model['by_language'][key]['accuracy']:.0%}\n\n{table(['Category', 'Examples', 'Precision', 'Recall'], precision_recall(model['by_language'][key]))}\n\n{matrix(model['by_language'][key])}"
                             for key, title in (("python", "Python"), ("java", "Java"), ("cpp", "C++")))
    leak_count = sum(len(r["leaks"]) for r in results)
    return f"""# Evaluation

Written by `ml/scripts/evaluate.py` on {date.today().isoformat()}. Do not edit by hand; run the script again.

## 1. The complete tutor

{len(results)} small programs, written by hand for this test and never used for training. Each has one mistake. The wrong version is run in the sandbox and sent to the server, and all five hints are opened.

{table(["Programs", "Right category", "Right line", "Level 5 program works"], rows)}

"Works" means: the corrected program was run and prints exactly what the right version prints. "Right line" is strict: only the line that was damaged counts, also when the hint points to the line where the mistake shows.

{FIRST_RUN}

**Leak rate of levels 1 to 3: {percent(leak_count, 3 * len(results))}.** A leak is a hint that contains the corrected line. The target is zero.
Level 4 showed an example for {count(results, lambda r: r["example"])} programs. It contained the student's own corrected line in {percent(sum(r["example_leaks"] for r in results), len(results))}.

### What went wrong

{table(["Language", "Program", "Real category", "Answered", "Line real / answered", "Level 5 works"], missed) if missed else "Nothing."}

## 2. The trained classifier alone

5-fold cross-validation on {model["examples"]} examples made from {model["programs"]} programs. A program used for testing, and every damaged version of it, is never seen in training.

{table(["", "Accuracy", "Macro precision", "Macro recall", "Macro F1"], [[t, *(f"{model[k][m]:.0%}" for m in ("accuracy", "macro_precision", "macro_recall", "macro_f1"))] for t, k in (("Our network", "pytorch_nn"), ("Random forest (baseline)", "baseline_rf"))])}

Always answering the most common category would give {model["most_common_category_only"]:.0%}. On errors the network reaches {model["accuracy_on_errors"]:.0%}, on wrong results {model["accuracy_on_wrong_results"]:.0%}. It is confident enough to be used in {model["when_confident"]["share_of_cases"]:.0%} of the cases, and then right in {model["when_confident"]["accuracy"]:.0%}. On the {model["heldout"]["sample_count"]} hand-written code pieces in `heldout_cases.json` it reaches {model["heldout"]["pytorch_nn"]["accuracy"]:.0%}.

{languages}

## 3. The repair ranker

It orders the possible small changes for a program with a wrong result. Right change in the first 3: {ranker["network"]["top3"]:.0%} (logistic regression {ranker["logistic_regression"]["top3"]:.0%}, random order {ranker["random_order"]["top3"]:.0%}).

## Limits

- The test programs are short, have one mistake each, and were written by the developers. Real student programs are longer and messier, so expect lower numbers.
- The training mistakes are made by a script. The classifier's score on errors is therefore too good to expect in practice.
- {len(results)} programs are few: one program more or less changes a result by {100 / len(results):.0f} percentage points, and more within one language.
- Whether the hints help people learn is not measured here. That needs a study with real students.
"""


def main() -> None:
    def load(*parts: str):
        with open(os.path.join(ROOT, "ml", "data", *parts), encoding="utf-8") as fh:
            return json.load(fh)

    init_db()
    client = TestClient(app)
    client.post("/auth/register", json={"name": "Evaluation", "email": "evaluation@example.com", "password": uuid.uuid4().hex}).raise_for_status()
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda p: test_program(client, p), load("heldout", "student_programs.json")))
    text = report(results, load("generated", "model_metrics.json"), load("generated", "ranker_metrics.json"))
    with open(os.path.join(ROOT, "docs", "evaluation.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(text[: text.index("## 2.")])


if __name__ == "__main__":
    main()
