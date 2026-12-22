"""Programs typed or pasted on Windows must keep their line numbers."""

import pytest

from app.main import app
from app.runner.local_runner import LocalSubprocessRunner
from helpers import signed_in_client

BROKEN = "choice = '9'\nif choice == '1':\n    print('one')\n\nelse\n    print('other')\n"


@pytest.mark.parametrize("ending", ["\n", "\r\n", "\r"])
def test_the_error_names_the_students_own_line(ending):
    result = LocalSubprocessRunner(timeout_seconds=10).run_python(BROKEN.replace("\n", ending))
    assert "line 5" in result.stderr


def test_hint_and_solution_use_the_students_own_lines():
    client = signed_in_client(app)
    code = BROKEN.replace("\n", "\r\n")
    run = client.post("/runs", json={"language": "python", "code": code}).json()
    attempt = client.post("/attempts", json={"language": "python", "code": code, "error_text": run["stderr"]}).json()
    assert attempt["buggy_line"] == 5
    hints = [client.post(f"/attempts/{attempt['id']}/hint").json() for _ in range(5)]
    assert "line 5" in hints[2]["text"]
    assert hints[4]["solution_code"] == BROKEN.replace("else\n", "else:\n")
