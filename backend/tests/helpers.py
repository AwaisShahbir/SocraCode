"""Shared test helpers."""

import uuid

from fastapi.testclient import TestClient


def signed_in_client(app, name: str = "Test Student") -> TestClient:
    """A client for a new student account. Hints need an account."""
    client = TestClient(app)
    res = client.post(
        "/auth/register",
        json={"name": name, "email": f"{uuid.uuid4().hex}@example.com", "password": uuid.uuid4().hex},
    )
    assert res.status_code == 201, res.text
    return client
