import uuid
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

# The extension header: this test needs several sessions at once, so it uses tokens instead of the cookie.
client = TestClient(app, headers={"X-SocraCode-Client": "extension"})


def _register_user(name: str, role: str, join_code: str | None = None):
    email = f"{name.lower().replace(' ', '_')}_{uuid.uuid4().hex[:6]}@example.com"
    payload = {
        "name": name,
        "email": email,
        "password": "Password123!",
        "role": role,
        "instructor_code": "test-code",
    }
    if join_code:
        payload["join_code"] = join_code
    resp = client.post("/auth/register", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_instructor_assignment_reference_solution_never_leaves_server_and_drilldown_works(monkeypatch):
    monkeypatch.setattr(settings, "instructor_code", "test-code")
    # 1. Register instructor and create class
    inst = _register_user("Prof Ada", "instructor")
    inst_headers = {"Authorization": f"Bearer {inst['access_token']}"}

    cls_resp = client.post("/classes", json={"name": "CS101 Intro"}, headers=inst_headers)
    assert cls_resp.status_code == 201
    cls = cls_resp.json()
    join_code = cls["join_code"]

    # 2. Instructor creates assignment with a hidden reference solution & max_level_allowed=4
    secret_solution = "def add(a, b):\n    return a + b\n"
    asg_resp = client.post(
        "/assignments",
        json={
            "class_id": cls["id"],
            "title": "Lab 1: Sum",
            "language": "python",
            "description": "Fix the syntax error in add()",
            "starter_code": "def add(a, b)\n    return a + b\n",
            "reference_solution": secret_solution,
            "constraints": "No external libraries",
            "max_level_allowed": 4,
        },
        headers=inst_headers,
    )
    assert asg_resp.status_code == 201
    asg = asg_resp.json()
    assert "reference_solution" not in asg
    assert asg["has_reference_solution"] is True
    assert asg["max_level_allowed"] == 4

    # 3. Register student with join code
    stu = _register_user("Student Bob", "student", join_code=join_code)
    stu_headers = {"Authorization": f"Bearer {stu['access_token']}"}
    assert stu["joined_class_id"] == cls["id"]

    # Student lists assignments -> reference_solution NEVER leaves server (Constraint 6)
    list_resp = client.get("/assignments", headers=stu_headers)
    assert list_resp.status_code == 200
    assignments = list_resp.json()
    assert any(a["id"] == asg["id"] for a in assignments)
    for item in assignments:
        assert "reference_solution" not in item

    detail_resp = client.get(f"/assignments/{asg['id']}", headers=stu_headers)
    assert detail_resp.status_code == 200
    assert "reference_solution" not in detail_resp.json()

    # Student cannot access instructor-only endpoints
    forbidden_dash = client.get(f"/classes/{cls['id']}/dashboard", headers=stu_headers)
    assert forbidden_dash.status_code == 403

    # 4. Student submits an attempt linked to assignment -> capped at max_level_allowed=4
    att_resp = client.post(
        "/attempts",
        json={
            "language": "python",
            "source": "web",
            "code": "def add(a, b)\n    return a + b\n",
            "error_text": "SyntaxError: expected ':'",
            "assignment_id": asg["id"],
        },
        headers=stu_headers,
    )
    assert att_resp.status_code == 201
    attempt = att_resp.json()
    assert attempt["max_level_allowed"] == 4

    # Unlock 1..4 then level 5 blocked by assignment limit
    for expected_lvl in (1, 2, 3, 4):
        h = client.post(f"/attempts/{attempt['id']}/hint", headers=stu_headers)
        assert h.status_code == 200
        assert h.json()["level"] == expected_lvl
    blocked = client.post(f"/attempts/{attempt['id']}/hint", headers=stu_headers)
    assert blocked.status_code == 400

    # 5. Instructor views class dashboard -> code is NOT included by default
    dash_resp = client.get(f"/classes/{cls['id']}/dashboard", headers=inst_headers)
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["class_info"]["student_count"] == 1
    assert len(dash["students"]) == 1
    assert dash["students"][0]["name"] == "Student Bob"
    assert len(dash["concept_heat"]) >= 1
    assert len(dash["attempts"]) >= 1
    for summary_row in dash["attempts"]:
        assert "code" not in summary_row

    # 6. Explicit drill-down returns source code
    drill_resp = client.get(
        f"/classes/{cls['id']}/attempts/{attempt['id']}",
        headers=inst_headers,
    )
    assert drill_resp.status_code == 200
    assert "def add(a, b)" in drill_resp.json()["code"]

    # 7. CSV Export returns valid CSV
    csv_resp = client.get(f"/classes/{cls['id']}/export", headers=inst_headers)
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "Student Bob" in csv_resp.text
    assert "Lab 1: Sum" in csv_resp.text

    # 8. Student personal progress reflects the attempt and hints
    prog_resp = client.get("/me/progress", headers=stu_headers)
    assert prog_resp.status_code == 200
    prog = prog_resp.json()
    assert prog["summary"]["total_attempts"] >= 1
    assert len(prog["concepts_to_practise"]) >= 1
