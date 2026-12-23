"""Programs that ask for input run like in a terminal: ask, answer, continue."""

import time

import pytest
from fastapi.testclient import TestClient

from app.api import rate_limit
from app.main import app
from app.runner import live
from app.runner.local_runner import LocalSubprocessRunner
from helpers import signed_in_client

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_limits():
    rate_limit.run_rate_limiter.reset()


class Talk:
    """Plays the part of the page."""

    def __init__(self, code, language="python"):
        answer = client.post("/runs/live", json={"language": language, "code": code})
        assert answer.status_code == 201, answer.text
        self.state, self.events = answer.json(), answer.json()["events"]
        self.path = f"/runs/live/{self.state['id']}"

    def follow(self, until, seconds=25):
        end = time.monotonic() + seconds
        while not until(self) and time.monotonic() < end:
            self.state = client.get(self.path, params={"after": self.state["next"], "waiting": self.state["waiting"]}).json()
            self.events += self.state["events"]
        assert until(self), (self.state, self.events)
        return self

    def answer(self, prompt, text):
        self.follow(lambda t: t.screen.endswith(prompt) and t.state["waiting"])
        assert client.post(f"{self.path}/input", json={"text": text + "\n"}).status_code == 204

    def end(self):
        return self.follow(lambda t: t.state["result"]).state["result"]

    @property
    def screen(self):
        return "".join(e["text"] for e in self.events)


def test_a_python_program_asks_and_continues():
    talk = Talk("a = int(input('First: '))\nb = int(input('Second: '))\nprint('Sum:', a + b)\n")
    talk.answer("First: ", "8")
    talk.answer("Second: ", "2")
    result = talk.end()
    assert result["exit_code"] == 0 and result["stdout"] == "First: Second: Sum: 10\n"
    assert talk.screen == "First: 8\nSecond: 2\nSum: 10\n"
    assert result["contradicts_label"] is False


def test_a_random_number_stays_the_same_during_the_game():
    talk = Talk("import random\nn = random.random()\ninput('Guess: ')\nprint(n)\nx = input('Again: ')\nprint(n)\n")
    talk.answer("Guess: ", "1")
    talk.answer("Again: ", "2")
    rows = [row for row in talk.end()["stdout"].replace("Guess: ", "").replace("Again: ", "").splitlines()]
    assert rows[0] == rows[1]


def test_java_shows_its_question_before_the_answer():
    if not LocalSubprocessRunner._find_java_binaries()[0]:
        pytest.skip("javac not installed")
    talk = Talk(
        "import java.util.Scanner;\npublic class Main {\n    public static void main(String[] args) {\n        Scanner in = new Scanner(System.in);\n"
        '        System.out.print("Age: ");\n        int age = in.nextInt();\n        System.out.println(age + 1);\n    }\n}\n', "java",
    )
    talk.answer("Age: ", "20")
    assert talk.end()["stdout"] == "Age: 21\n"


def test_an_error_after_an_answer_is_reported():
    talk = Talk("n = int(input('N: '))\nprint(10 / n)\n")
    talk.answer("N: ", "0")
    result = talk.end()
    assert result["exit_code"] == 1 and "line 2" in result["stderr"] and "ZeroDivisionError" in result["stderr"]


def test_an_endless_loop_is_stopped_but_waiting_is_not(monkeypatch):
    monkeypatch.setattr(live, "CPU_SECONDS", 0.6)
    talk = Talk("name = input('Name: ')\nwhile True:\n    pass\n")
    talk.follow(lambda t: t.state["waiting"])
    time.sleep(1.5)
    assert client.get(talk.path).json()["result"] is None
    talk.answer("Name: ", "Ali")
    result = talk.end()
    assert result["timed_out"] is True and "timed out" in result["stderr"]


def test_no_more_input_and_stop():
    talk = Talk("import sys\nprint(len(sys.stdin.read().split()))\n")
    client.post(f"{talk.path}/input", json={"text": "a b\n"}) if talk.follow(lambda t: t.state["waiting"]) else None
    client.post(f"{talk.path}/end-input")
    assert talk.end()["stdout"] == "2\n"

    talk = Talk("input('Go? ')\n")
    talk.follow(lambda t: t.state["waiting"])
    client.delete(talk.path)
    assert talk.end()["stopped"] is True


def test_too_much_output_is_cut_and_unknown_programs_are_not_found():
    result = Talk("while True:\n    print('x' * 500)\n").end()
    assert result["timed_out"] is True and len(result["stdout"]) < 90000
    assert client.get("/runs/live/unknown").status_code == 404


def test_a_clean_run_with_wrong_labels_gets_hints_without_giving_the_fix_away():
    code = "a = 8\nb = 2\nresult = a - b\nprint('Addition =', result)\nresult = a + b\nprint('Subtraction =', result)\n"
    run = client.post("/runs", json={"language": "python", "code": code}).json()
    assert run["exit_code"] == 0 and run["contradicts_label"] is True
    student = signed_in_client(app)
    body = {"language": "python", "code": code, "error_text": run["stdout"], "contradicts_label": True}
    attempt = student.post("/attempts", json=body).json()
    assert attempt["buggy_line"] == 3 and attempt["category"] == "wrong_operator"
    hints = [student.post(f"/attempts/{attempt['id']}/hint").json() for _ in range(5)]
    assert all("a + b" not in h["text"] and "+" not in h["text"] for h in hints[:3])
    assert "result = a + b\nprint('Addition" in hints[4]["solution_code"] and "result = a - b\nprint('Subtraction" in hints[4]["solution_code"]
    fixed = client.post("/runs", json={"language": "python", "code": hints[4]["solution_code"]}).json()
    assert fixed["contradicts_label"] is False
    assert student.post("/attempts", json={**body, "code": hints[4]["solution_code"]}).status_code == 400


def test_answers_given_beforehand_are_typed_in_turn():
    started = client.post("/runs/live", json={"language": "python", "code": "a = input('A: ')\nb = input('B: ')\nprint(a + b)\n", "stdin": "x\n"}).json()
    talk = Talk.__new__(Talk)
    talk.state, talk.events, talk.path = started, started["events"], f"/runs/live/{started['id']}"
    talk.answer("B: ", "y")
    talk.end()
    assert talk.screen == "A: x\nB: y\nxy\n"


def test_cpp_shows_its_question_before_the_answer():
    code = '#include <cstdio>\nint main() {\n    int n;\n    printf("N: ");\n    scanf("%d", &n);\n    printf("%d\\n", n * 2);\n    return 0;\n}\n'
    probe = LocalSubprocessRunner(timeout_seconds=15).run_cpp("int main() { return 0; }")
    if probe.exit_code != 0:
        pytest.skip("C++ programs cannot run here (no compiler, or blocked, and no Docker)")
    talk = Talk(code, "cpp")
    talk.answer("N: ", "21")
    assert talk.end()["stdout"] == "N: 42\n"
