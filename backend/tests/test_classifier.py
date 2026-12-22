from app.categories import BugCategory
from app.ml.classifier import classify_bug, MLClassifierService


def test_classifier_loaded():
    service = MLClassifierService()
    assert service.is_loaded is True
    assert service.model is not None


def test_classifier_prediction():
    code = "for i in range(10)\n    print(i)"
    category, confidence, is_low_conf = classify_bug(code, "SyntaxError", "expected ':'")
    assert isinstance(category, BugCategory)
    assert 0.0 <= confidence <= 1.0


def test_classifier_confidence_threshold_fallback():
    service = MLClassifierService(confidence_threshold=0.9999)
    category, confidence, is_low_conf = service.predict("x = 1", "", "")
    # High threshold triggers low confidence fallback
    assert is_low_conf is True


def test_classifier_all_eight_categories_and_heldout_metrics():
    import json
    import os

    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    metrics_path = os.path.join(repo_root, "ml", "data", "generated", "model_metrics.json")
    assert os.path.exists(metrics_path)

    with open(metrics_path, "r", encoding="utf-8") as f:
        metrics = json.load(f)

    cm = metrics["pytorch_nn"]["confusion_matrix"]
    assert len(cm) == 8
    # Every canonical category must have non-zero test support
    assert all(sum(row) > 0 for row in cm)
    assert "heldout" in metrics
    assert metrics["heldout"]["sample_count"] >= 24
    # Real scores on programs the model never saw. Not 1.0: that would mean the test leaks its answers.
    assert "grouped by program" in metrics["method"]
    assert 0.80 <= metrics["pytorch_nn"]["accuracy"] < 1.0
    assert metrics["pytorch_nn"]["accuracy"] > 3 * metrics["most_common_category_only"]
    assert metrics["heldout"]["pytorch_nn"]["accuracy"] >= 0.65
