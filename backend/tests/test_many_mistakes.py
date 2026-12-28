"""Programs with several mistakes: one ladder per mistake, and level 5 gives away only its own."""

import pytest

from app.api import rate_limit
from app.main import app
from app.runner.local_runner import LocalSubprocessRunner
from helpers import signed_in_client

RUNNER = LocalSubprocessRunner(timeout_seconds=15)
client = signed_in_client(app)


@pytest.fixture(autouse=True)
def fresh_limits():
    """Opening whole ladders reaches the limit per minute, here and in the tests that follow."""
    limiters = (rate_limit.attempt_rate_limiter, rate_limit.hint_rate_limiter)
    for limiter in limiters:
        limiter.reset()
    yield
    for limiter in limiters:
        limiter.reset()


PYTHON = """marks = [70, 85, 90]

def average(values)
    total = 0
    for v in values:
        total += v
    return total / len(values)

def largest(values)
    top = values[0]
    for v in values:
        if v > top:
            top = v
    return top

for i in range(len(marks) + 1):
    print(marks[i])
print("Average: " + average(marks))
print(larges(marks))
"""

JAVA = """public class Main {
    public static void main(String[] args) {
        int[] marks = {70, 85};
        int total = 0
        for (int i = 0; i <= marks.length; i++) {
            total += marks[i];
        }
        System.out.println(totl);
    }
}
"""


def run(language, code):
    return {"python": RUNNER.run_python, "java": RUNNER.run_java}[language](code)


def ladder(language, code, previous=None, source="web", error=None):
    """Send a failing program like a client does, and open all levels that are left."""
    result = run(language, code) if error is None else None
    body = {"language": language, "source": source, "code": code, "error_text": error or result.stderr}
    res = client.post(f"/attempts/{previous}/code" if previous else "/attempts", json=body)
    assert res.status_code in (200, 201), res.text
    attempt = res.json()
    assert attempt["current_level"] == 0, "every mistake starts at level 1"
    return attempt, [client.post(f"/attempts/{attempt['id']}/hint").json() for _ in range(5)]


@pytest.mark.parametrize("language,code,mistakes", [("python", PYTHON, 5), ("java", JAVA, 3)])
def test_mistakes_are_solved_one_ladder_at_a_time(language, code, mistakes):
    previous = None
    for number in range(1, mistakes + 1):
        attempt, hints = ladder(language, code, previous)
        fixed = hints[4]["solution_code"]
        changed = [pair for pair in zip(code.splitlines(), fixed.splitlines()) if pair[0] != pair[1]]
        assert len(changed) == 1 and "Problem 2" not in hints[4]["explanation"]
        assert hints[4]["more_problems"] is (number < mistakes)
        code, previous = fixed, attempt["id"]
    assert run(language, code).exit_code == 0


def test_whole_program_only_after_level_5():
    body = {"language": "python", "code": PYTHON, "error_text": run("python", PYTHON).stderr}
    attempt = client.post("/attempts", json=body).json()
    path = f"/attempts/{attempt['id']}/whole-program"
    for _ in range(4):
        client.post(f"/attempts/{attempt['id']}/hint")
        assert client.post(path).status_code == 400
    client.post(f"/attempts/{attempt['id']}/hint")
    whole = client.post(path).json()
    assert run("python", whole["solution_code"]).exit_code == 0 and "Problem 5" in whole["explanation"]
    assert signed_in_client(app).post(path).status_code == 404


def test_same_mistake_keeps_its_level_when_the_try_did_not_help():
    body = {"language": "python", "code": PYTHON, "error_text": run("python", PYTHON).stderr}
    attempt = client.post("/attempts", json=body).json()
    client.post(f"/attempts/{attempt['id']}/hint")
    tried = "# my program\n" + PYTHON.replace("def average(values)", "def average(numbers)")
    body = {**body, "code": tried, "error_text": run("python", tried).stderr}
    same = client.post(f"/attempts/{attempt['id']}/code", json=body).json()
    assert same["id"] == attempt["id"] and same["current_level"] == 1


def test_two_syntax_errors_from_the_extension_are_solved_without_running():
    error = '  File "solution.py", line 3\n    def average(values)\n                       ^\nSyntaxError: expected \':\'\n'
    _, hints = ladder("python", PYTHON, source="extension", error=error)
    assert "def average(values):" in hints[4]["solution_code"] and "def largest(values)\n" in hints[4]["solution_code"]
    assert hints[4]["more_problems"] is True


def test_program_that_asks_for_input_says_how_it_was_checked():
    code = "name = input('Name? ')\nage = int(input('Age? '))\nif age < 5\n    print(nme)\n"
    _, hints = ladder("python", code)
    assert "print(nme)" in hints[4]["solution_code"]
    assert "With 1 as the answer" in hints[4]["explanation"] and "Before you click Run" in hints[4]["explanation"]
