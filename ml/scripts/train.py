"""
Trains and measures the mistake classifier: from an error (or a wrong result) to one of the 8 categories.

A small PyTorch network, trained from scratch, next to a random forest on the same numbers.
Measured with 5-fold cross-validation BY PROGRAM: a program used for testing, and every damaged
version of it, is never seen during training. Run train_ranker.py first.

--reuse-errors   use the error messages collected earlier
--measure-only   only measure; the model that the server uses is not changed
"""

import json
import os
import random
import sys

import joblib
import numpy as np
import torch
import torch.nn as nn

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(os.path.dirname(BASE_DIR), "backend")
sys.path[:0] = [BACKEND_DIR, os.path.dirname(os.path.abspath(__file__))]

from app.categories import BugCategory  # noqa: E402
from app.diagnosis.ranking import RepairRanker  # noqa: E402
from app.ml.baseline import CATEGORY_INDEX_MAP, ScikitLearnBaseline, evaluate_model_performance  # noqa: E402
from app.ml.features import CodeFeatureExtractor  # noqa: E402
from app.ml.model import BugClassifierNN  # noqa: E402
from error_data import error_examples, wrong_result_examples  # noqa: E402
from train_ranker import PROGRAMS, build_groups, plain_layers, train_network as train_ranker_network  # noqa: E402

SEED = 11
DATA_PATH = os.path.join(BASE_DIR, "data", "generated", "training_errors.json")
METRICS_PATH = os.path.join(BASE_DIR, "data", "generated", "model_metrics.json")
HELDOUT_PATH = os.path.join(BASE_DIR, "data", "heldout", "heldout_cases.json")
MODEL_DIR = os.path.join(BACKEND_DIR, "app", "ml")


def train_classifier(x: np.ndarray, y: np.ndarray, epochs: int = 40) -> BugClassifierNN:
    torch.manual_seed(SEED)
    net = BugClassifierNN(input_dim=x.shape[1], num_classes=len(BugCategory))
    # Rare categories count as much as common ones
    counts = np.bincount(y, minlength=len(BugCategory))
    weights = torch.tensor(np.sqrt(counts.mean() / np.maximum(counts, 1)), dtype=torch.float32)
    loss_of = nn.CrossEntropyLoss(weight=weights, label_smoothing=0.05)
    optimizer = torch.optim.Adam(net.parameters(), lr=0.003, weight_decay=1e-3)
    inputs, labels = torch.tensor(x), torch.tensor(y)
    net.train()
    for _ in range(epochs):
        order = torch.randperm(len(y))
        for start in range(0, len(y) - 1, 32):
            batch = order[start : start + 32]
            if len(batch) < 2:
                continue
            optimizer.zero_grad()
            loss_of(net(inputs[batch]), labels[batch]).backward()
            optimizer.step()
    return net.eval()


def classify(net: BugClassifierNN, x: np.ndarray) -> tuple:
    with torch.no_grad():
        chances = torch.softmax(net(torch.tensor(x)), dim=-1).numpy()
    return chances.argmax(axis=1), chances.max(axis=1)


def columns(examples: list) -> tuple:
    # The type and message of the error, and nothing that would give the answer away
    return [e["code"] for e in examples], [e["error_type"] for e in examples], [e["message"] for e in examples]


def main() -> None:
    torch.set_num_threads(4)
    rng = random.Random(SEED)
    groups = [build_groups(language, p, rng) for language, p in PROGRAMS]
    if "--reuse-errors" in sys.argv and os.path.exists(DATA_PATH):  # running every damaged program takes a few minutes
        with open(DATA_PATH, encoding="utf-8") as fh:
            errors = [e for e in json.load(fh) if e["error_type"] != "WrongOutput"]
    else:
        errors = error_examples(PROGRAMS, SEED)
    examples = errors + wrong_result_examples(PROGRAMS, [[(g[2], g[3]) for g in rows] for rows in groups])
    measure_only = "--measure-only" in sys.argv
    if not measure_only:
        with open(DATA_PATH, "w", encoding="utf-8") as fh:
            json.dump(examples, fh, indent=1)
    y = np.array([CATEGORY_INDEX_MAP[BugCategory(e["category"])] for e in examples], dtype=np.int64)
    owner = np.array([e["program"] for e in examples])
    is_error = np.array([e["error_type"] != "WrongOutput" for e in examples])
    print(f"{len(PROGRAMS)} programs, {int(is_error.sum())} errors, {int((~is_error).sum())} wrong results")

    order = list(range(len(PROGRAMS)))
    rng.shuffle(order)
    folds = [order[i::5] for i in range(5)]

    # What the ranker suspects is also a feature. For each program it comes from a ranker that never saw that program.
    rankers = {}
    for fold in folds:
        ranker = RepairRanker("")
        ranker.layers = plain_layers(train_ranker_network([g for i in order if i not in fold for g in groups[i]]))
        rankers.update(dict.fromkeys(fold, ranker))

    # Only the words of the message depend on the training programs; everything else is worked out once.
    plain = CodeFeatureExtractor()
    fixed = np.vstack([plain.extract_single(e["code"], e["error_type"], e["message"], rankers[e["program"]]) for e in examples])
    fixed = fixed[:, : -plain.max_token_features]

    def matrix(extractor: CodeFeatureExtractor) -> np.ndarray:
        return np.hstack([fixed, extractor.words([e["message"] for e in examples])]).astype(np.float32)

    predicted, sure, forest = np.zeros_like(y), np.zeros(len(y)), np.zeros_like(y)
    for fold in folds:
        test = np.isin(owner, fold)
        extractor = CodeFeatureExtractor().fit([e["message"] for e, t in zip(examples, test) if not t])
        x = matrix(extractor)
        predicted[test], sure[test] = classify(train_classifier(x[~test], y[~test]), x[test])
        forest[test] = ScikitLearnBaseline().fit(x[~test], y[~test]).predict(x[test])

    share = lambda right, where: round(float(right[where].mean()), 4)
    languages = np.array([e["language"] for e in examples])
    report = {
        "method": "5-fold cross-validation grouped by program; test programs are never used for training",
        "programs": len(PROGRAMS), "examples": len(examples),
        "pytorch_nn": evaluate_model_performance(y, predicted, "PyTorch network"),
        "baseline_rf": evaluate_model_performance(y, forest, "Random forest"),
        "accuracy_on_errors": share(predicted == y, is_error),
        "accuracy_on_wrong_results": share(predicted == y, ~is_error),
        "most_common_category_only": round(float(np.bincount(y).max() / len(y)), 4),
        "accuracy_by_language": {name: share(predicted == y, languages == name) for name in ("python", "java", "cpp")},
        "by_language": {name: evaluate_model_performance(y[languages == name], predicted[languages == name], name) for name in ("python", "java", "cpp")},
        "when_confident": {"share_of_cases": round(float((sure >= 0.65).mean()), 4), "accuracy": share(predicted == y, sure >= 0.65)},
    }

    if measure_only:  # the model that the server uses now
        extractor = joblib.load(os.path.join(MODEL_DIR, "vectorizer.joblib"))
        final = BugClassifierNN(input_dim=len(extractor.extract_single("x = 1", "", "")), num_classes=len(BugCategory))
        final.load_state_dict(torch.load(os.path.join(MODEL_DIR, "model.pt"), weights_only=True))
        final.eval()
    else:  # a new model from all programs
        extractor = CodeFeatureExtractor().fit([e["message"] for e in examples])
        final = train_classifier(matrix(extractor), y)
    with open(HELDOUT_PATH, encoding="utf-8") as fh:
        cases = json.load(fh)
    for case in cases:
        if case["error_type"] == "WrongOutput":
            case["message"] = ""  # these messages describe the mistake itself; no real program prints them
    truth = np.array([CATEGORY_INDEX_MAP[BugCategory(c["category"])] for c in cases])
    guess, _ = classify(final, extractor.extract_batch(*columns(cases)))
    report["heldout"] = {"sample_count": len(cases), "pytorch_nn": evaluate_model_performance(truth, guess, "PyTorch network (held-out)")}

    if not measure_only:
        torch.save(final.state_dict(), os.path.join(MODEL_DIR, "model.pt"))
        joblib.dump(extractor, os.path.join(MODEL_DIR, "vectorizer.joblib"))
    with open(METRICS_PATH, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps({k: ({m: v[m] for m in ("accuracy", "macro_f1")} if "accuracy" in v and "macro_f1" in v else v) if isinstance(v, dict) else v for k, v in report.items() if k != "heldout"}, indent=2))
    print("held-out", report["heldout"]["pytorch_nn"]["accuracy"])


if __name__ == "__main__":
    main()
