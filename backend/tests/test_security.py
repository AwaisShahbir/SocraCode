"""Tries what an outsider would try."""

import uuid

import pytest
from fastapi.testclient import TestClient

import app.runner as runner_module
from app.api import rate_limit
from app.auth import security
from app.config import settings
from app.main import app
from app.runner import DockerRunner, LocalSubprocessRunner, get_runner
from helpers import signed_in_client

BROKEN = {"language": "python", "source": "web", "code": "def add(a, b)\n    return a + b\n", "error_text": "SyntaxError: expected ':'"}


def account(**extra):
    return {"name": "Someone", "email": f"{uuid.uuid4().hex}@example.com", "password": uuid.uuid4().hex, **extra}


@pytest.fixture(autouse=True)
def fresh_limits():
    limiters = (rate_limit.sign_in_failures, rate_limit.address_failures, rate_limit.class_code_failures, rate_limit.registration_limiter)
    for limiter in limiters:
        limiter.reset()
    yield
    for limiter in limiters:
        limiter.reset()


@pytest.fixture
def teacher():
    client = TestClient(app)
    assert client.post("/auth/register", json=account(role="instructor")).status_code == 201
    return client


# ---------------------------------------------------------------- assignments

def test_only_members_of_the_class_get_hints_for_its_assignment(teacher):
    cls = teacher.post("/classes", json={"name": "Private class"}).json()
    task = teacher.post("/assignments", json={
        "class_id": cls["id"], "title": "T", "description": "D", "reference_solution": "SECRET = 1\n", "max_level_allowed": 5,
    }).json()
    outsider = signed_in_client(app)
    assert outsider.post("/attempts", json={**BROKEN, "assignment_id": task["id"]}).status_code == 403

    # Nor by starting without the assignment and adding it with an edit
    own = outsider.post("/attempts", json=BROKEN).json()
    assert outsider.post(f"/attempts/{own['id']}/code", json={**BROKEN, "assignment_id": task["id"]}).status_code == 403

    assert outsider.post("/classes/join", json={"join_code": cls["join_code"]}).status_code == 200
    assert outsider.post("/attempts", json={**BROKEN, "assignment_id": task["id"]}).status_code == 201


# ---------------------------------------------------------------- accounts

def test_instructor_accounts_need_a_code_only_when_the_server_has_one(monkeypatch):
    client = TestClient(app)
    monkeypatch.setattr(settings, "instructor_code", "")
    assert client.post("/auth/register", json=account(role="instructor")).status_code == 201
    assert client.get("/auth/options").json() == {"instructor_code_required": False}
    monkeypatch.setattr(settings, "instructor_code", "right-code")
    assert client.get("/auth/options").json() == {"instructor_code_required": True}
    assert client.post("/auth/register", json=account(role="instructor")).status_code == 403
    assert client.post("/auth/register", json=account(role="instructor", instructor_code="wrong")).status_code == 403
    assert client.post("/auth/register", json=account(role="instructor", instructor_code="right-code")).status_code == 201


def test_guessing_a_password_is_stopped_but_others_can_still_sign_in():
    client = TestClient(app)
    victim, classmate = account(), account()
    for person in (victim, classmate):
        assert client.post("/auth/register", json=person).status_code == 201

    def sign_in(person, password, **headers):
        return client.post("/auth/login", json={"email": person["email"], "password": password}, headers=headers).status_code

    guesses = rate_limit.sign_in_failures.max_requests
    assert [sign_in(victim, f"guess{i}") for i in range(guesses)] == [401] * guesses
    # Blocked now, also with the right password, another spelling or an invented address
    assert sign_in(victim, victim["password"]) == 429
    assert sign_in({"email": victim["email"].upper()}, "guess") == 429
    assert sign_in(victim, "guess", **{"X-Forwarded-For": "203.0.113.9"}) == 429
    assert sign_in(classmate, classmate["password"]) == 200


def test_web_pages_get_a_cookie_and_only_the_extension_gets_a_token():
    client = TestClient(app)
    person = account()
    res = client.post("/auth/register", json=person)
    assert res.json()["access_token"] is None
    assert "httponly" in res.headers["set-cookie"].lower() and "samesite=lax" in res.headers["set-cookie"].lower()
    assert client.get("/me").status_code == 200

    other = TestClient(app)
    login = other.post("/auth/login", json=person, headers={"X-SocraCode-Client": "extension"})
    assert "set-cookie" not in login.headers
    token = login.json()["access_token"]
    assert other.get("/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200


# ---------------------------------------------------------------- signing key

@pytest.fixture
def fresh_key(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "db_path", str(tmp_path / "x.db"))
    security.signing_key.cache_clear()
    yield
    security.signing_key.cache_clear()


@pytest.mark.parametrize("public", ["", *security._PUBLIC_KEYS])
def test_a_session_signed_with_a_published_key_is_refused(monkeypatch, fresh_key, public):
    monkeypatch.setattr(settings, "auth_secret_key", public)
    forged = security.create_session_token("someone", "instructor", secret_key="socracode-local-dev-secret-change-in-production")
    assert security.verify_session_token(forged) is None
    first = security.signing_key()
    security.signing_key.cache_clear()
    assert len(first) >= 32 and security.signing_key() == first  # sessions survive a restart


def test_production_refuses_unsafe_settings(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "runner_type", "docker")
    for bad in ("", "short", *security._PUBLIC_KEYS):
        monkeypatch.setattr(settings, "auth_secret_key", bad)
        with pytest.raises(RuntimeError):
            security.check_production_settings()
    monkeypatch.setattr(settings, "auth_secret_key", "x" * 40)
    security.check_production_settings()
    monkeypatch.setattr(settings, "runner_type", "local")
    with pytest.raises(RuntimeError):
        security.check_production_settings()


# ---------------------------------------------------------------- sandbox

def test_only_an_exact_local_switches_the_sandbox_off(monkeypatch):
    for value in ("docker", "", "dokcer", "locall"):
        monkeypatch.setattr(settings, "runner_type", value)
        assert isinstance(get_runner(), DockerRunner)
    monkeypatch.setattr(settings, "runner_type", "local")
    assert isinstance(get_runner(), LocalSubprocessRunner)


def test_without_docker_nothing_runs_instead_of_running_unprotected(monkeypatch):
    monkeypatch.setattr(settings, "runner_type", "docker")
    monkeypatch.setattr(runner_module, "_ready_until", 0.0)
    monkeypatch.setattr(DockerRunner, "is_ready", lambda self: False)
    client = TestClient(app)
    for path in ("/runs", "/runs/live"):
        res = client.post(path, json={"language": "python", "code": "print(1)"})
        assert res.status_code == 503 and "sandbox" in res.json()["detail"]


# ---------------------------------------------------------------- joining and leaving a class

def test_a_new_instructor_sees_nobody_until_a_student_joins_and_less_after_leaving(teacher):
    student = signed_in_client(app)
    free = student.post("/attempts", json=BROKEN).json()["id"]
    cls = teacher.post("/classes", json={"name": "Course"}).json()
    task = teacher.post("/assignments", json={"class_id": cls["id"], "title": "T", "description": "D"}).json()

    def visible():
        return {a["id"] for a in teacher.get(f"/classes/{cls['id']}/dashboard").json()["attempts"]}

    assert visible() == set()

    # Whose class it is can be read before joining, also without an account
    preview = TestClient(app).post("/classes/lookup", json={"join_code": cls["join_code"].lower()})
    me = teacher.get("/me").json()
    assert preview.json() == {"name": "Course", "instructor_name": me["name"], "instructor_email": me["email"]}
    assert visible() == set(), "looking is not joining"

    student.post("/classes/join", json={"join_code": cls["join_code"]})
    work = student.post("/attempts", json={**BROKEN, "assignment_id": task["id"]}).json()["id"]
    assert visible() == {free, work}

    path = f"/classes/{cls['id']}/membership"
    assert student.delete(path).status_code == 204
    assert visible() == {work}
    assert teacher.get(f"/classes/{cls['id']}/attempts/{free}").status_code == 404
    assert student.post("/attempts", json={**BROKEN, "assignment_id": task["id"]}).status_code == 403
    assert student.delete(path).status_code == 404


def test_trying_class_codes_is_stopped():
    client = TestClient(app)
    answers = [client.post("/classes/lookup", json={"join_code": f"NO{n:04d}"}).status_code for n in range(61)]
    assert answers[:60] == [404] * 60 and answers[60] == 429
