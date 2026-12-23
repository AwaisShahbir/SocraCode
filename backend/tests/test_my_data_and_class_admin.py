"""Deleting personal data, changing assignments and the results an instructor sees."""

import sqlite3
import uuid

import pytest
from fastapi.testclient import TestClient

from app.api import rate_limit
from app.config import settings
from app.main import app
from helpers import signed_in_client

BROKEN = {"language": "python", "source": "web", "code": "def add(a, b)\n    return a + b\n", "error_text": "SyntaxError: expected ':'"}


def new_person(role="student", **extra):
    client = TestClient(app)
    password = uuid.uuid4().hex
    res = client.post("/auth/register", json={
        "name": f"{role} person", "email": f"{uuid.uuid4().hex}@example.com", "password": password, "role": role, "instructor_code": "code", **extra,
    })
    assert res.status_code == 201, res.text
    return client, res.json()["user"], password


def rows(sql, *values):
    conn = sqlite3.connect(settings.db_path)
    try:
        return conn.execute(sql, values).fetchall()
    finally:
        conn.close()


@pytest.fixture
def course(monkeypatch):
    monkeypatch.setattr(settings, "instructor_code", "code")
    teacher, user, password = new_person("instructor")
    cls = teacher.post("/classes", json={"name": "Course"}).json()
    form = {"title": "Lab", "description": "Fix it", "reference_solution": "SECRET = 1\n", "max_level_allowed": 5}
    task = teacher.post("/assignments", json={**form, "class_id": cls["id"]}).json()
    student, student_user, _ = new_person(join_code=cls["join_code"], name="=HYPERLINK(1)")
    attempt = student.post("/attempts", json={**BROKEN, "assignment_id": task["id"]}).json()
    return {"teacher": teacher, "teacher_user": user, "password": password, "cls": cls, "form": form, "task": task,
            "student": student, "student_user": student_user, "attempt": attempt}


def test_deleting_the_history_removes_programs_and_hints_but_not_the_account(course):
    student, uid, attempt = course["student"], course["student_user"]["id"], course["attempt"]
    other = signed_in_client(app)
    kept = other.post("/attempts", json=BROKEN).json()
    student.post(f"/attempts/{attempt['id']}/hint")
    assert rows("SELECT 1 FROM hint_events WHERE attempt_id = ?", attempt["id"])

    assert student.delete("/me/history").status_code == 204
    assert not rows("SELECT 1 FROM attempts WHERE user_id = ?", uid)
    assert not rows("SELECT 1 FROM hint_events WHERE attempt_id = ?", attempt["id"])
    assert not rows("SELECT 1 FROM concept_stats WHERE user_id = ?", uid)
    assert student.get("/me").status_code == 200
    assert rows("SELECT 1 FROM attempts WHERE id = ?", kept["id"]), "another student's work must stay"


def test_deleting_an_account_needs_the_password_and_leaves_nothing():
    client, user, password = new_person()
    client.post("/attempts", json=BROKEN)
    wrong = client.post("/me/delete", json={"password": "wrong"})
    assert wrong.status_code == 403 and client.get("/me").status_code == 200
    assert client.post("/me/delete", json={"password": password}).status_code == 204
    assert client.get("/me").status_code == 401
    assert not rows("SELECT 1 FROM users WHERE id = ?", user["id"])
    assert not rows("SELECT 1 FROM attempts WHERE user_id = ?", user["id"])
    rate_limit.sign_in_failures.reset()


def test_deleting_an_instructor_keeps_the_students_work(course):
    assert course["teacher"].post("/me/delete", json={"password": course["password"]}).status_code == 204
    assert not rows("SELECT 1 FROM classes WHERE id = ?", course["cls"]["id"])
    assert not rows("SELECT 1 FROM assignments WHERE id = ?", course["task"]["id"])
    assert rows("SELECT assignment_id FROM attempts WHERE id = ?", course["attempt"]["id"]) == [(None,)]
    assert course["student"].get("/classes").json() == []


def test_editing_an_assignment_keeps_or_removes_the_solution_and_lowers_the_limit_at_once(course):
    teacher, student, path = course["teacher"], course["student"], f"/assignments/{course['task']['id']}"
    new = {"title": "Lab 2", "description": "New text", "max_level_allowed": 1}
    changed = teacher.put(path, json=new)
    assert changed.status_code == 200 and "SECRET" not in changed.text
    assert changed.json()["title"] == "Lab 2" and changed.json()["has_reference_solution"] is True

    hint = f"/attempts/{course['attempt']['id']}/hint"
    assert student.post(hint).status_code == 200
    assert student.post(hint).status_code == 400  # the new limit counts for work already started

    assert teacher.put(path, json={**new, "remove_solution": True}).json()["has_reference_solution"] is False
    assert teacher.put(path, json={**new, "language": "cobol"}).status_code == 400


def test_only_the_own_instructor_changes_or_deletes_an_assignment(course):
    path = f"/assignments/{course['task']['id']}"
    stranger, _, _ = new_person("instructor")
    for client in (stranger, course["student"]):
        assert client.put(path, json=course["form"]).status_code == 403
        assert client.delete(path).status_code == 403
    assert course["teacher"].delete(path).status_code == 204
    assert course["teacher"].delete(path).status_code == 404
    assert rows("SELECT assignment_id FROM attempts WHERE id = ?", course["attempt"]["id"]) == [(None,)]


def test_the_instructor_sees_time_to_fix_per_student_and_assignment(course):
    teacher, student, cls = course["teacher"], course["student"], course["cls"]["id"]
    dash = teacher.get(f"/classes/{cls}/dashboard").json()
    assert dash["students"][0]["median_seconds_to_fix"] is None and dash["attempts"][0]["seconds_to_fix"] is None

    student.post(f"/attempts/{course['attempt']['id']}/resolve", json={})
    conn = sqlite3.connect(settings.db_path)
    conn.execute("UPDATE attempts SET started_at = '2026-01-01T10:00:00+00:00', resolved_at = '2026-01-01T10:02:05+00:00' WHERE id = ?", (course["attempt"]["id"],))
    conn.commit()
    conn.close()
    dash = teacher.get(f"/classes/{cls}/dashboard").json()
    assert dash["students"][0]["median_seconds_to_fix"] == dash["attempts"][0]["seconds_to_fix"] == 125
    result = dash["assignment_results"][0]
    assert (result["assignment_id"], result["students_started"], result["resolved_count"], result["median_seconds_to_fix"]) == (course["task"]["id"], 1, 1, 125)

    exported = teacher.get(f"/classes/{cls}/export").text
    assert "seconds_to_fix" in exported and ",125" in exported
    assert "'=HYPERLINK(1)" in exported  # a name cannot become a spreadsheet formula
