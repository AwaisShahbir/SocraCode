"""Signed-out visitors can run code but not use hints, and students only reach their own attempts."""

import pytest
from fastapi.testclient import TestClient

from app.api import rate_limit
from app.main import app
from helpers import signed_in_client

BODY = {"language": "python", "source": "web", "code": "print(totl)\n", "error_text": "NameError: name 'totl' is not defined"}


@pytest.fixture(autouse=True)
def _fresh_limits():
    for limiter in (rate_limit.run_rate_limiter, rate_limit.attempt_rate_limiter, rate_limit.hint_rate_limiter):
        limiter.reset()


def test_signed_out_visitor_can_run_code_but_gets_no_hints():
    owner = signed_in_client(app)
    attempt = owner.post("/attempts", json=BODY).json()
    hint = owner.post(f"/attempts/{attempt['id']}/hint").json()

    visitor = TestClient(app)
    assert visitor.post("/runs", json={"language": "python", "code": "print(1)"}).status_code == 200
    calls = {
        "/attempts": {**BODY, "user_id": "guest-abc"},
        f"/attempts/{attempt['id']}/code": BODY,
        f"/attempts/{attempt['id']}/hint": None,
        f"/attempts/{attempt['id']}/resolve": None,
        f"/hints/{hint['hint_id']}/feedback": {"helpful": True},
    }
    for path, body in calls.items():
        assert visitor.post(path, json=body).status_code == 401, path
    assert visitor.get("/me/progress?guest_id=guest-abc").status_code == 401


def test_extension_needs_an_account_too():
    assert TestClient(app).post("/attempts", json={**BODY, "source": "extension"}).status_code == 401


def test_students_cannot_open_each_others_attempts():
    owner, other = signed_in_client(app), signed_in_client(app)
    attempt = owner.post("/attempts", json=BODY).json()
    hint = owner.post(f"/attempts/{attempt['id']}/hint").json()

    assert other.post(f"/attempts/{attempt['id']}/hint").status_code == 404
    assert other.post(f"/attempts/{attempt['id']}/code", json=BODY).status_code == 404
    assert other.post(f"/attempts/{attempt['id']}/resolve").status_code == 404
    assert other.post(f"/hints/{hint['hint_id']}/feedback", json={"helpful": False}).status_code == 404
    assert owner.post(f"/attempts/{attempt['id']}/hint").json()["level"] == 2
