"""
Trains SocraCode's own repair-ranking model from scratch (no pretrained weights, no API).

Task: a beginner's program runs but prints the wrong result. Many small edits are possible.
Which one is the right one?

1. Take a correct program and break it with one edit.
2. List every possible small edit of the broken program (the same list the backend uses).
3. The edit that restores the original is the right answer; all others are wrong answers.
4. Train a small network to give the right edit the highest score.

Whole programs are kept apart: the model is only measured on programs it has never seen.
Run from the repository root:  backend/.venv/Scripts/python.exe ml/scripts/train_ranker.py
"""

import json
import os
import random
import re
import sys

import numpy as np
import torch
import torch.nn as nn
from sklearn.linear_model import LogisticRegression

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(ROOT, "backend"), os.path.join(ROOT, "ml", "data", "programs")]

from app.diagnosis.candidates import list_candidates  # noqa: E402
from app.diagnosis.ranking import WEIGHTS_PATH, features  # noqa: E402
from app.diagnosis.c_family_candidates import list_c_family_candidates  # noqa: E402
import extra_programs as extra  # noqa: E402
from more_programs import CPP, JAVA, PYTHON  # noqa: E402
from python_programs import PROGRAMS as FIRST_PROGRAMS  # noqa: E402

SEED = 7
PROGRAMS = [("python", p) for p in FIRST_PROGRAMS + PYTHON] + [("java", p) for p in JAVA] + [("cpp", p) for p in CPP]
# At the end: training_errors.json knows the programs by their number.
PROGRAMS += [("python", p) for p in extra.PYTHON] + [("java", p) for p in extra.JAVA] + [("cpp", p) for p in extra.CPP]
METRICS_PATH = os.path.join(ROOT, "ml", "data", "generated", "ranker_metrics.json")
PER_KIND = 4  # at most this many broken versions per program and kind of mistake


def _same(one: str, two: str) -> bool:
    """Equal programs, apart from the name of an unused loop counter."""
    plain = lambda s: re.sub(r"\bfor \w+ in range\(len\((\w+)\)\):\n(\s+for )", r"for _ in range(len(\1)):\n\2", s.strip())
    return plain(one) == plain(two)


def structural_breaks(program: str):
    """Breaks that list_candidates() can repair but does not itself produce."""
    lines, found = program.rstrip("\n").split("\n"), []
    loops = [i for i, row in enumerate(lines) if row.strip().startswith(("for ", "while "))]
    pad = lambda row: len(row) - len(row.lstrip())
    for i, row in enumerate(lines):
        inside = any(j < i and pad(lines[j]) < pad(row) for j in loops)
        for op in (" += ", " *= "):
            if inside and op in row:
                found.append(("overwrites_total", "\n".join(lines[:i] + [row.replace(op, " = ", 1)] + lines[i + 1 :])))
        if i + 1 < len(lines) and i + 1 in loops and row.strip().split(" = ")[-1] in ("0", "1", '""', "[]"):
            moved = " " * (pad(row) + 4) + row.strip()
            found.append(("reset_in_loop", "\n".join(lines[:i] + [lines[i + 1], moved] + lines[i + 2 :])))
        if row.strip().startswith("return ") and any(j < i and pad(lines[j]) == pad(row) for j in loops) and pad(lines[i - 1]) > pad(row):
            outer = pad(row) + 4
            found.append(("return_in_loop", "\n".join(lines[:i] + [" " * outer + row.strip()] + lines[i + 1 :])))
    return found


def undo_breaks(program: str):
    """Breaks for the edits that work in one direction only: remove what the edit would add."""
    lines, found = program.rstrip("\n").split("\n"), []

    def put(kind, i, new, drop=0):
        found.append((kind, "\n".join(lines[:i] + new + lines[i + 1 + drop :])))

    for i, row in enumerate(lines):
        pad = row[: len(row) - len(row.lstrip())]
        pair = re.match(r"^\s*(\w+), (\w+) = (\w+), (.+)$", row)
        if pair:
            put("old_value_lost", i, [f"{pad}{pair[1]} = {pair[3]}", f"{pad}{pair[2]} = {pair[4]}"])
        kept = re.match(r"^\s*(\w+) = \1\.(strip|lower|upper|replace|capitalize|title)\(", row)
        if kept:
            put("result_ignored", i, [pad + row.strip().split(" = ", 1)[1]])
        if re.search(r"\breturn \w+$", row) and i and re.match(r"^\s*\w+ [+*]?= |^\s*(for|while|if|else)", lines[i - 1]) and pad == "    ":
            put("missing_return", i, [])
        if "[:]:" in row:
            put("changes_while_looping", i, [row.replace("[:]:", ":")])
        if re.search(r"\blen\(\w+\)", row):
            put("off_by_one", i, [re.sub(r"(\blen\(\w+\))", r"\1 - 1", row, count=1)])
        if re.match(r"^\s*for \w+ in range\(len\(\w+\)\):$", row) and i + 1 < len(lines) and lines[i + 1].strip().startswith("for "):
            end = next((j for j in range(i + 1, len(lines)) if lines[j].strip() and len(lines[j]) - len(lines[j].lstrip()) <= len(pad)), len(lines))
            found.append(("repeat_loop", "\n".join(lines[:i] + [x[4:] for x in lines[i + 1 : end]] + lines[end:])))
        if "(double) " in row:
            put("integer_division", i, [row.replace("(double) ", "", 1)])
    if re.search(r"= (int|float)\(input\(\)\)", program):
        found.append(("input_is_text", re.sub(r"= (int|float)\(input\(\)\)", "= input()", program)))
    return found


def edits_of(language: str, code: str):
    return list_candidates(code) if language == "python" else list_c_family_candidates(code, language)


def build_groups(language: str, program: str, rng: random.Random):
    """Broken versions of one program, each with all its possible edits and the index of the right one."""
    by_kind = {}
    for broken in edits_of(language, program):
        by_kind.setdefault(broken.mistake, []).append(broken.code)
    for kind, code in (structural_breaks(program) if language == "python" else []) + undo_breaks(program):
        by_kind.setdefault(kind, []).append(code)
    groups = []
    for kind, versions in by_kind.items():
        rng.shuffle(versions)
        for code in versions[:PER_KIND]:
            edits = edits_of(language, code)
            right = [i for i, e in enumerate(edits) if _same(e.code, program)]
            if right:
                groups.append((np.array([features(code, e) for e in edits], dtype=np.float32), right[0], edits[right[0]].mistake, code))
    return groups


def measure(groups, score):
    """Share of broken programs whose right edit is ranked first / in the first three / in the first five."""
    ranks = []
    for x, right, *_ in groups:
        s = score(x)
        ranks.append(int((s > s[right]).sum()))
    ranks = np.array(ranks)
    return {"top1": round(float((ranks == 0).mean()), 3), "top3": round(float((ranks < 3).mean()), 3), "top5": round(float((ranks < 5).mean()), 3)}


def train_network(groups, epochs=25):
    torch.manual_seed(SEED)
    net = nn.Sequential(nn.Linear(groups[0][0].shape[1], 32), nn.ReLU(), nn.Dropout(0.3), nn.Linear(32, 1))
    optimizer = torch.optim.Adam(net.parameters(), lr=0.004, weight_decay=1e-3)
    order, data = list(range(len(groups))), [(torch.tensor(x), torch.tensor([r])) for x, r, *_ in groups]
    rng = random.Random(SEED)
    for _ in range(epochs):
        net.train()
        rng.shuffle(order)
        for start in range(0, len(order), 16):
            optimizer.zero_grad()
            # Softmax over the edits of ONE program: they compete with each other.
            loss = sum(nn.functional.cross_entropy(net(data[i][0]).T, data[i][1]) for i in order[start : start + 16]) / 16
            loss.backward()
            optimizer.step()
    net.eval()
    return net


def network_score(net):
    def score(x):
        with torch.no_grad():
            return net(torch.tensor(x)).numpy()[:, 0]
    return score


def plain_layers(net):
    return [{"w": np.round(m.weight.detach().numpy(), 4).tolist(), "b": np.round(m.bias.detach().numpy(), 4).tolist()} for m in net if isinstance(m, nn.Linear)]


def main():
    torch.set_num_threads(4)
    rng = random.Random(SEED)
    per_program = [build_groups(language, p, rng) for language, p in PROGRAMS]
    order = list(range(len(PROGRAMS)))
    rng.shuffle(order)
    folds = [order[i::5] for i in range(5)]
    print(f"{len(PROGRAMS)} programs, {sum(map(len, per_program))} broken versions")

    # 5-fold cross-validation by program: every program is a test program exactly once
    results = {"network": [], "logistic_regression": [], "random_order": []}
    by_kind, sizes = {}, []
    for fold in folds:
        test = [g for i in fold for g in per_program[i]]
        train = [g for i in order if i not in fold for g in per_program[i]]
        score = network_score(train_network(train))
        results["network"].append(measure(test, score))
        x = np.vstack([g[0] for g in train])
        y = np.concatenate([[int(i == g[1]) for i in range(len(g[0]))] for g in train])
        base = LogisticRegression(max_iter=400, class_weight="balanced").fit(x, y)
        results["logistic_regression"].append(measure(test, base.decision_function))
        noise = np.random.RandomState(SEED)
        results["random_order"].append(measure(test, lambda z: noise.rand(len(z))))
        for g in test:
            by_kind.setdefault(g[2], []).append(g)
            sizes.append(len(g[0]))
            s = score(g[0])
            by_kind[g[2]][-1] = int((s > s[g[1]]).sum())

    summary = {name: {k: round(float(np.mean([r[k] for r in rows])), 3) for k in ("top1", "top3", "top5")} for name, rows in results.items()}
    summary["network_by_mistake_top3"] = {k: round(float(np.mean(np.array(v) < 3)), 3) for k, v in sorted(by_kind.items())}
    summary["method"] = "5-fold cross-validation grouped by program; test programs are never used for training"
    summary["programs"], summary["broken_versions"] = len(PROGRAMS), len(sizes)
    summary["average_number_of_possible_edits"] = round(float(np.mean(sizes)), 1)
    print(json.dumps(summary, indent=2))

    # Final model: trained on all programs, saved as plain numbers so the backend needs no ML library
    net = train_network([g for groups in per_program for g in groups])
    layers = plain_layers(net)
    with open(WEIGHTS_PATH, "w", encoding="utf-8") as fh:
        json.dump({"layers": layers}, fh)
    with open(METRICS_PATH, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
    print("Saved", WEIGHTS_PATH)


if __name__ == "__main__":
    main()
