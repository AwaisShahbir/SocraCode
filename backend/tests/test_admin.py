import sqlite3
import uuid
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app import admin
from app.api import rate_limit
from app.config import settings
from app.db.database import init_db
from app.main import app
from app.runner import SandboxBusy, docker_runner


def test_a_forgotten_password_can_be_replaced():
    client = TestClient(app)
    person = {"name": "Sam", "email": f"{uuid.uuid4().hex}@example.com", "password": uuid.uuid4().hex}
    client.post("/auth/register", json=person)
    new = admin.reset_password(person["email"].upper())
    assert client.post("/auth/login", json={**person, "password": new}).status_code == 200
    assert client.post("/auth/login", json=person).status_code == 401
    rate_limit.sign_in_failures.reset()
    with pytest.raises(SystemExit):
        admin.reset_password("nobody@example.com")


def test_backups_are_complete_and_old_ones_are_removed(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "db_path", str(tmp_path / "live.db"))
    init_db(settings.db_path)
    (tmp_path / "backups").mkdir()
    for day in range(9):
        (tmp_path / "backups" / f"socracode-2020010{day}-000000.db").touch()
    path = admin.backup()
    with closing(sqlite3.connect(path)) as copy:
        assert copy.execute("SELECT count(*) FROM users").fetchone() == (0,)
    assert len(list((tmp_path / "backups").iterdir())) == admin.KEEP_BACKUPS


def test_a_full_server_says_so_instead_of_blaming_the_program(monkeypatch):
    monkeypatch.setattr(docker_runner, "WAIT_FOR_PLACE_SECONDS", 0.01)
    monkeypatch.setattr(docker_runner, "find_docker_executable", lambda: "docker")
    taken = 0
    try:
        while docker_runner._free_places.acquire(blocking=False):
            taken += 1
        with pytest.raises(SandboxBusy):
            docker_runner.DockerRunner().run_python("print(1)")
    finally:
        for _ in range(taken):
            docker_runner._free_places.release()


def test_health_tells_whether_the_trained_model_is_in_use():
    assert TestClient(app).get("/health").json()["model_loaded"] is True
