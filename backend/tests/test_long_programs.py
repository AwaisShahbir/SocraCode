"""A long program with several mistakes: the answer comes soon, and every corrected mistake moves the hints on."""

import time

import pytest

from app.api import rate_limit
from app.diagnosis import WRONG_OUTPUT, Failure, diagnose, engine, repair
from app.diagnosis.writer import write_level
from app.main import app
from app.runner.local_runner import LocalSubprocessRunner
from helpers import signed_in_client

RUNNER = LocalSubprocessRunner(timeout_seconds=15)
client = signed_in_client(app)

PART = """def total_{n}(values):
    result = 0
    for v in values:
        result += v * {n}
    return result

def largest_{n}(values):
    best = values[0]
    for v in values:
        if v > best:
            best = v
    return best

print(total_{n}([4, 9, 2]), largest_{n}([{n}, 7, 3]))

"""
RIGHT = "".join(PART.format(n=n) for n in range(1, 12))
FIXES = [("result += v * 2\n", "result -= v * 2\n"), ("result += v * 5\n", "result = v * 5\n"), ("result += v * 9\n", "result += v - 9\n")]


@pytest.fixture(autouse=True)
def fresh_limits():
    for limiter in (rate_limit.attempt_rate_limiter, rate_limit.hint_rate_limiter):
        limiter.reset()


def versions():
    """All three mistakes, then one less every time."""
    code = RIGHT
    for right, wrong in FIXES:
        assert right in code
        code = code.replace(right, wrong)
    found = [code]
    for right, wrong in FIXES:
        found.append(found[-1].replace(wrong, right))
    assert found[-1] == RIGHT and len(RIGHT.splitlines()) > 150
    return found


def test_a_long_program_does_not_keep_the_student_waiting():
    # It took more than 100 seconds. The limit leaves room for slow computers.
    code, want = versions()[0], RUNNER.run_python(RIGHT).stdout
    failed = Failure("python", code, f"{WRONG_OUTPUT}\n{RUNNER.run_python(code).stdout}", False, None, want)
    started = time.perf_counter()
    assert diagnose(failed)
    assert time.perf_counter() - started < 40


def test_every_corrected_result_starts_new_hints():
    want, attempt, seen = RUNNER.run_python(RIGHT).stdout, None, []
    for code in versions()[:-1]:
        body = {"language": "python", "code": code, "error_text": RUNNER.run_python(code).stdout, "expected_output": want}
        response = client.post(f"/attempts/{attempt['id']}/code" if attempt else "/attempts", json=body)
        attempt = response.json()
        assert attempt["current_level"] == 0, "the old mistake is corrected, so its hints must not stay"
        hint = client.post(f"/attempts/{attempt['id']}/hint").json()
        assert hint["level"] == 1
        seen.append(hint["text"])
    assert len(set(seen)) == 3


def test_a_change_that_corrects_nothing_keeps_the_level():
    code, want = versions()[0], RUNNER.run_python(RIGHT).stdout
    body = {"language": "python", "code": code, "error_text": RUNNER.run_python(code).stdout, "expected_output": want}
    first = client.post("/attempts", json=body).json()
    client.post(f"/attempts/{first['id']}/hint")
    again = client.post(f"/attempts/{first['id']}/code", json={**body, "code": code + "# my program\n"}).json()
    assert again["id"] == first["id"] and again["current_level"] == 1


def test_the_hint_shows_the_part_of_the_output_that_differs():
    rows = [str(n) for n in range(10)]
    assert engine._short("\n".join(rows), 6) == "`... / 6 / 7 / 8 / ...`"
    assert engine._short("\n".join(rows)) == "`0 / 1 / 2 / ...`"


def test_removing_a_part_of_a_record_is_corrected_and_not_only_hidden():
    # Asking `if name in students` first stops the crash, but then nothing is ever removed.
    code = (
        "students = [{'name': 'Ali'}, {'name': 'Sara'}]\n\ndef delete(name):\n    for student in students:\n"
        "        if student['name'] == name:\n            students.remove(name)\n            return\n\ndelete('Ali')\nprint(len(students))\n"
    )
    failed = Failure("python", code, RUNNER.run_python(code).stderr)
    found, fixed = diagnose(failed), repair(failed)
    assert found.mistake == "removes_a_part" and found.line == 6
    assert "students.remove(student)" in fixed.code and RUNNER.run_python(fixed.code).stdout.strip() == "1"
    assert all("remove(student)" not in write_level(n, found, "python") and "`student`" not in write_level(n, found, "python") for n in (1, 2, 3))
