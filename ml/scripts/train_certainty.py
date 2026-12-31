"""
Trains the model that tells a real correction from a lucky one (backend/app/diagnosis/certainty.py).

1. Damage a correct Python program: small edits, but also removed statements and two edits at once, so that
   often NO small change is right. Or ask a correct program for the result of another task, such as the
   largest number when the second largest is wanted.
2. Let the tutor search for a change that prints the expected output, exactly as it does for students.
3. Run its answer and the correct program with other values. Same results: real. Different: lucky.
4. Train a logistic regression on what the tutor knew at step 2.

Measured by program: neither this model nor the ranker behind it has seen the test programs in training.
Run train_ranker.py first:  backend/.venv/Scripts/python.exe ml/scripts/train_certainty.py
"""

import ast
import json
import os
import random
import re
import tempfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import partial

os.environ["RUNNER_TYPE"] = "local"  # only our own programs run here

import numpy as np  # noqa: E402
import torch  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402

from train_ranker import PROGRAMS, ROOT, build_groups, plain_layers, structural_breaks, train_network, undo_breaks  # noqa: E402
from app.diagnosis import engine, normalise, tracing  # noqa: E402
from app.diagnosis.candidates import list_candidates  # noqa: E402
from app.diagnosis.certainty import WEIGHTS_PATH, other_inputs, with_input  # noqa: E402
from app.diagnosis.ranking import RepairRanker  # noqa: E402

SEED, FOLDS = 13, 5
WANTED_PRECISION = 0.95  # of the solutions that are shown, at least this share must be real
METRICS_PATH = os.path.join(ROOT, "ml", "data", "generated", "certainty_metrics.json")


def removed_statements(program: str) -> list:
    """The program without one of its statements, or with a block that always runs."""
    lines, found = program.splitlines(), []
    for node in ast.walk(ast.parse(program)):
        for field in ("body", "orelse"):
            block = getattr(node, field, None)
            for s in block if isinstance(block, list) and not isinstance(node, ast.Module) else ():
                cut = lines[: s.lineno - 1] + (["%spass" % (" " * s.col_offset)] if len(block) == 1 else []) + lines[s.end_lineno :]
                found.append("\n".join(cut) + "\n")
                if isinstance(s, ast.If) and not s.orelse:
                    inner = [row[4:] for row in lines[s.lineno : s.end_lineno]]
                    found.append("\n".join(lines[: s.lineno - 1] + inner + lines[s.end_lineno :]) + "\n")
    return found


def damaged(program: str, rng: random.Random) -> list:
    small = [c.code for c in list_candidates(program)] + [code for _, code in structural_breaks(program) + undo_breaks(program)]
    deep = removed_statements(program)
    for code in rng.sample(small, min(6, len(small))):
        again = list_candidates(code)
        if again:
            deep.append(rng.choice(again).code)
    return rng.sample(small, min(7, len(small))) + rng.sample(deep, min(9, len(deep)))


def one_call(program: str):
    """(functions, name, last line) of a program that ends with one print(function(...))."""
    rows = program.rstrip("\n").split("\n")
    call = re.match(r"^print\((\w+)\((.*)\)\)$", rows[-1])
    ok = call and f"def {call[1]}(" in program and sum(row.startswith("print") for row in rows) == 1
    return ("\n".join(rows[:-1]) + "\n", call[1], rows[-1]) if ok else None


TASKS = [(i, one_call(p)) for i, (language, p) in enumerate(PROGRAMS) if language == "python" and "input(" not in p and one_call(p)]


def other_tasks(number: int, program: str) -> list:
    """The program is right, but the student wanted the result of another task with the same values."""
    mine = one_call(program)
    if not mine:
        return []
    row, ways, rows = mine[2], other_inputs(program, 5), []
    others = [t for i, t in TASKS if i != number]
    asked = lambda task, last: task[0] + last.replace(f"print({mine[1]}(", f"print({task[1]}(", 1) + "\n"
    wanted = tracing.outputs_of([program] + [asked(t, row) for t in others])
    fitting = [(t, w) for t, w in zip(others, wanted[1:]) if w not in (None, "", "None") and normalise(w) != normalise(wanted[0] or "")]
    random.Random(SEED + number).shuffle(fitting)
    for task, want in fitting[:12]:
        hits = engine._matching_edits("python", program, want, None)
        if not hits:
            continue
        fair = [way for way in ways if all(r in hits[0].code.splitlines() for r in way)]
        out = tracing.outputs_of([asked(task, way.get(row, row)) for way in fair] + [with_input(hits[0].code, way) for way in fair]) if fair else []
        pairs = [(t, a) for t, a in zip(out[: len(fair)], out[len(fair) :]) if t is not None]
        if pairs:
            rows.append((engine.match_evidence("python", program, want, None), int(all(t == a for t, a in pairs)), number))
    return rows


def examples_of(number: int, program: str) -> list:
    """(evidence, is it real?) for the damaged versions of one program that print a wrong result."""
    rng, rows = random.Random(SEED + number), []
    versions = list(dict.fromkeys(damaged(program, rng)))
    printed = tracing.outputs_of([program] + versions)
    ways = other_inputs(program, 5)
    truth = tracing.outputs_of([with_input(program, way) for way in ways]) if ways else []
    ways = [way for way, out in zip(ways, truth) if out is not None]
    truth = [out for out in truth if out is not None]
    if not truth or not printed[0]:
        return []
    for code, out in zip(versions, printed[1:]):
        if out is None or normalise(out) == normalise(printed[0]):
            continue
        hits = engine._matching_edits("python", code, printed[0], None)
        if not hits:
            continue
        # A change inside a replaced line would get lost, so such lines keep the values they have.
        fixed_rows = set(hits[0].code.splitlines())
        fair = [(way, t) for way, t in zip(ways, truth) if all(row in fixed_rows for row in way)]
        if not fair:
            continue
        answers = tracing.outputs_of([with_input(hits[0].code, way) for way, _ in fair])
        rows.append((engine.match_evidence("python", code, printed[0], None), int(answers == [t for _, t in fair]), number))
    return rows


def fit(x, y):
    return LogisticRegression(C=1.0, max_iter=2000, class_weight="balanced").fit(x, y)


def fold_examples(fold: list) -> list:
    """All examples of one fold. The ranker's opinion must come from a ranker that never saw these programs."""
    torch.set_num_threads(2)
    # Windows sometimes still holds a file of a finished program. That must not end a long training.
    tempfile.TemporaryDirectory = partial(tempfile.TemporaryDirectory, ignore_cleanup_errors=True)  # type: ignore[misc]
    rng = random.Random(SEED)
    engine._ranked.cache_clear()
    engine.ranker = RepairRanker("")
    engine.ranker.layers = plain_layers(train_network([g for i, (language, p) in enumerate(PROGRAMS) if i not in fold for g in build_groups(language, p, rng)]))
    mine = [i for i in fold if PROGRAMS[i][0] == "python" and "input(" not in PROGRAMS[i][1]]
    with ThreadPoolExecutor(3) as pool:
        return [row for rows in pool.map(lambda i: examples_of(i, PROGRAMS[i][1]) + other_tasks(i, PROGRAMS[i][1]), mine) for row in rows]


def main() -> None:
    order = list(range(len(PROGRAMS)))
    random.Random(SEED).shuffle(order)
    folds = [order[i::FOLDS] for i in range(FOLDS)]
    with ProcessPoolExecutor(3) as pool:
        data = [row for rows in pool.map(fold_examples, folds) for row in rows]
    x, y, owner = np.array([d[0] for d in data]), np.array([d[1] for d in data]), np.array([d[2] for d in data])
    if "CERTAINTY_CACHE" in os.environ:  # to try other settings without collecting the examples again
        np.savez(os.path.join(os.environ["CERTAINTY_CACHE"], "certainty.npz"), x=x, y=y, owner=owner)
    finish(x, y, owner, folds)


def finish(x, y, owner, folds) -> None:
    models, metrics = {}, {"examples": len(y), "programs": len(set(owner.tolist())), "real_without_model": round(float(y.mean()), 3)}
    for name, width in (("python", x.shape[1]), ("other", x.shape[1] - 1)):
        chance = np.zeros(len(y))
        for fold in folds:
            test = np.isin(owner, fold)
            if test.any():
                chance[test] = fit(x[~test][:, :width], y[~test]).predict_proba(x[test][:, :width])[:, 1]
        # The lowest threshold from which on enough of the shown solutions are real
        threshold = next((t for t in np.arange(0.5, 0.99, 0.01) if y[chance >= t].mean() >= WANTED_PRECISION), 0.98)
        shown = chance >= threshold
        metrics[name] = {"threshold": round(float(threshold), 2), "real_when_shown": round(float(y[shown].mean()), 3),
                         "real_ones_shown": round(float(shown[y == 1].mean()), 3), "lucky_ones_stopped": round(float((~shown)[y == 0].mean()), 3)}
        model = fit(x[:, :width], y)
        models[name] = {"weights": np.round(model.coef_[0], 4).tolist(), "bias": round(float(model.intercept_[0]), 4), "threshold": round(float(threshold), 2)}
    metrics["method"] = "5-fold cross-validation grouped by program; the ranker is also trained without the test programs"
    print(json.dumps(metrics, indent=2))
    with open(WEIGHTS_PATH, "w", encoding="utf-8") as fh:
        json.dump(models, fh)
    with open(METRICS_PATH, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, indent=2)


if __name__ == "__main__":
    main()
