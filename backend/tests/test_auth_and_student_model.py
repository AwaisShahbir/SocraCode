import os
import tempfile

from app.auth.security import (
    create_session_token,
    hash_password,
    verify_password,
    verify_session_token,
)
from app.db.repository import AttemptRepository, UserRepository
from app.student_model.tracker import StudentModelTracker


def test_scrypt_password_hashing_and_verification():
    pw = "CorrectHorseBattery99!"
    hashed = hash_password(pw)
    assert hashed.startswith("scrypt$")
    assert verify_password(pw, hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_session_token_roundtrip_and_tamper_rejection():
    token = create_session_token("user-123", "instructor", secret_key="unit-secret", expire_minutes=15)
    payload = verify_session_token(token, secret_key="unit-secret")
    assert payload is not None
    assert payload["sub"] == "user-123"
    assert payload["role"] == "instructor"

    # Tampered token must be rejected
    tampered = token[:-4] + "AAAA"
    assert verify_session_token(tampered, secret_key="unit-secret") is None
    assert verify_session_token(token, secret_key="wrong-secret") is None


def test_student_model_tracker_ranks_concepts_and_computes_summary():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "student_model.db")
        users = UserRepository(db_path=db_path)
        attempts = AttemptRepository(db_path=db_path)
        tracker = StudentModelTracker(db_path=db_path)

        student = users.create_user("Alice", "alice@example.com", hash_password("secret123"), "student")

        # Attempt 1: syntax_rules resolved with 1 hint
        a1 = attempts.create_attempt(
            language="python",
            source="web",
            code="if True\n    pass",
            error_text="SyntaxError",
            category="syntax_error",
            concept="syntax_rules",
            buggy_line=1,
            confidence=1.0,
            user_id=student["id"],
            max_level_allowed=5,
        )
        tracker.record_attempt_started(student["id"], "syntax_rules")
        attempts.update_attempt_level(a1["id"], 1)
        tracker.record_hint_shown(student["id"], "syntax_rules")
        attempts.resolve_attempt(a1["id"], reflection="Added colon")
        tracker.record_attempt_resolved(student["id"], "syntax_rules")

        # Attempt 2: indexing_and_bounds unresolved with 4 hints -> needs practice
        a2 = attempts.create_attempt(
            language="python",
            source="web",
            code="arr[len(arr)]",
            error_text="IndexError",
            category="index_out_of_range",
            concept="indexing_and_bounds",
            buggy_line=1,
            confidence=1.0,
            user_id=student["id"],
            max_level_allowed=5,
        )
        tracker.record_attempt_started(student["id"], "indexing_and_bounds")
        attempts.update_attempt_level(a2["id"], 4)
        for _ in range(4):
            tracker.record_hint_shown(student["id"], "indexing_and_bounds")

        progress = tracker.get_student_progress(student["id"])
        summary = progress["summary"]
        assert summary["bugs_fixed_this_week"] == 1
        assert summary["total_attempts"] == 2
        assert summary["total_resolved"] == 1
        assert summary["avg_hints_per_bug"] == 2.5

        concepts = progress["concepts_to_practise"]
        assert len(concepts) == 2
        assert concepts[0]["concept"] == "indexing_and_bounds"
        assert concepts[0]["status_label"] == "Needs practice"
        assert len(progress["recent_attempts"]) == 2
