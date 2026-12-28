"""Hints must come from the student's own code: specific, leak-free, verified and up to date."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.api import rate_limit
from app.db.database import init_db
from app.diagnosis import WRONG_OUTPUT, Failure, diagnose, engine, repair, tracing
from app.diagnosis.certainty import Certainty
from app.diagnosis.examples import EXAMPLES
from app.diagnosis.writer import reveals_fix, write_example, write_level
from app.main import app
from helpers import signed_in_client
from app.runner.local_runner import LocalSubprocessRunner

client = signed_in_client(app)
RUNNER = LocalSubprocessRunner(timeout_seconds=10)

OFF_BY_ONE = "def average(marks):\n    total = 0\n    for i in range(len(marks) + 1):\n        total += marks[i]\n    return total / len(marks)\n\nprint(average([70, 80, 90]))\n"
NEIGHBOUR = "def bubble(a):\n    for i in range(len(a)):\n        for j in range(len(a)):\n            if a[j] > a[j + 1]:\n                a[j], a[j + 1] = a[j + 1], a[j]\n    return a\n\nprint(bubble([3, 1, 2]))\n"
EMPTY = "def largest(nums):\n    best = nums[0]\n    for n in nums:\n        if n > best:\n            best = n\n    return best\n\nprint(largest([]))\n"


@pytest.fixture(autouse=True)
def _fresh_limits():
    for limiter in (rate_limit.attempt_rate_limiter, rate_limit.hint_rate_limiter):
        limiter.reset()


def failure(code, expected=None, stdin=None, **extra):
    run = RUNNER.run_python(code, stdin=stdin, timeout_seconds=2)
    error = f"{WRONG_OUTPUT}\n{run.stdout}" if expected is not None else run.stderr
    return Failure("python", code, error, run.timed_out, stdin, expected, **extra)


def post_attempt(code, **extra):
    f = failure(code)
    body = {"language": "python", "source": "web", "code": code, "error_text": f.error_text, "timed_out": f.timed_out, **extra}
    res = client.post("/attempts", json=body)
    assert res.status_code == 201, res.text
    return res.json(), body


def test_same_error_type_gives_different_hints_with_real_values():
    texts = {}
    for name, code in {"off": OFF_BY_ONE, "neighbour": NEIGHBOUR, "empty": EMPTY}.items():
        attempt, _ = post_attempt(code)
        assert attempt["category"] == "index_out_of_range"
        hints = [client.post(f"/attempts/{attempt['id']}/hint").json() for _ in range(5)]
        assert [h["level"] for h in hints] == [1, 2, 3, 4, 5]
        assert hints[4]["solution_code"], name
        assert RUNNER.run_python(hints[4]["solution_code"]).exit_code == 0
        texts[name] = hints
    for level in range(4):
        assert len({h[level]["text"] for h in texts.values()}) == 3
    assert len({h[3]["example_code"] for h in texts.values()}) == 3
    assert "`marks`" in texts["off"][0]["text"] and "3 items" in texts["off"][1]["text"]
    assert "line 4" in texts["off"][2]["text"] and "`i` was 3" in texts["off"][2]["text"]
    assert "`j + 1`" in texts["neighbour"][2]["text"]


def test_levels_1_to_3_never_contain_the_correction():
    def check(e):
        run = {"python": RUNNER.run_python, "java": RUNNER.run_java}[e.language](e.wrong, stdin="2001\n", timeout_seconds=6)
        error = f"{WRONG_OUTPUT}\n{run.stdout}" if e.expected is not None else run.stderr
        d = diagnose(Failure(e.language, e.wrong, error, run.timed_out, "2001\n", e.expected))
        return [f"{e.language}/{e.mistake} level {n}" for n in (1, 2, 3) if d and reveals_fix(write_level(n, d, e.language), d, e.wrong, e.language)]

    with ThreadPoolExecutor(max_workers=4) as pool:
        leaks = [x for found in pool.map(check, [e for e in EXAMPLES if e.language != "cpp"]) for x in found]
    assert leaks == []


UNSEEN = {
    "missing_colon": "def triangle(base, h)\n    return base * h / 2\nprint(triangle(3, 4))\n",
    "loop_past_end": "names = ['Ali', 'Sara']\nk = 0\nwhile k <= len(names):\n    print(names[k].upper())\n    k += 1\n",
    "text_plus_number": "year = 2026\nmessage = 'Class of ' + year + '!'\nprint(message)\n",
    "loop_never_ends": "x = 0\nwhile x != 7:\n    x += 2\nprint(x)\n",
    "not_a_function": "sum = 0\nfor n in [1, 2]:\n    sum = sum + n\nprint(sum([4, 5]), sum)\n",
    "never_defined": "print(hello)\n",
    "missing_return": "def cube(x):\n    y = x ** 3\n\ntotal = cube(2) + cube(3)\nprint(total)\n",
    "moves_away": "bottles = 5\nwhile bottles >= 1:\n    print(bottles)\n    bottles = bottles + 1\n",
    "counter_never_changes": "i = 0\ntotal = 0\nwhile i < 5:\n    total = total + i\nprint(total)\n",
    "misspelled_name": "temperature = 20\nif temprature > 10:\n    print('ok')\n",
    "missing_import": "r = 3\nprint(math.pi * r ** 2)\n",
    "no_starting_value": "for w in ['a', 'b']:\n    counter += 1\nprint(counter)\n",
    "divide_by_zero": "def ratio(a, b):\n    return a / b\nprint(ratio(4, 0))\n",
    "counter_stays_zero": "def mean(xs):\n    s, n = 0, 0\n    for x in xs:\n        s = s + x\n    return s / n\nprint(mean([2, 4]))\n",
    "missing_key": "text = 'hello'\ncounts = {}\nfor ch in text:\n    counts[ch] += 1\nprint(counts['l'])\n",
    "unknown_method": "s = 'abc'\nprint(s.toUpperCase())\n",
    "number_not_iterable": "limit = 4\nsquares = []\nfor q in limit:\n    squares.append(q * q)\nprint(squares)\n",
    "index_equals_length": "queue = [4, 5]\nlast = queue[len(queue)]\nprint(last)\n",
    "method_gives_none": "bag = [2]\nbag = bag.append(3)\nprint(bag[0])\n",
    "local_before_value": "score = 5\ndef win():\n    score += 10\n    return score\nprint(win())\n",
}


@pytest.mark.parametrize("mistake", sorted(UNSEEN))
def test_unseen_programs_get_the_exact_mistake_and_a_fix_that_runs(mistake):
    f = failure(UNSEEN[mistake])
    found = diagnose(f)
    assert found and found.mistake == mistake
    fixed = repair(f)
    assert fixed.checked == "ran", (fixed, found)
    assert RUNNER.run_python(fixed.code).exit_code == 0


def test_several_mistakes_are_all_repaired():
    f = failure("def show(x)\n    print('Value: ' + x)\nfor i in range(3)\n    show(i)\n")
    fixed = repair(f)
    assert fixed.checked == "ran" and len(fixed.summaries) == 3
    assert fixed.output.split("\n")[0].strip() == "Value: 0"


def test_a_value_only_the_student_can_choose_is_marked_as_a_choice():
    attempt, _ = post_attempt("def area(w, h):\n    return w * h\n\nprint(area(5))\n")
    hints = [client.post(f"/attempts/{attempt['id']}/hint").json() for _ in range(5)]
    assert RUNNER.run_python(hints[4]["solution_code"]).exit_code == 0
    assert "Please check this choice" in hints[4]["explanation"] and "`h`" in hints[4]["explanation"]


def test_typed_input_is_used_for_values_and_for_checking_the_fix():
    f = failure("age = input()\nprint(age + 1)\n", stdin="41\n")
    found = diagnose(f)
    assert found.mistake == "input_is_text" and found.facts["value"] == "'41'"
    assert repair(f).output.strip() == "42"


def test_wrong_output_is_diagnosed_and_repaired():
    code = "def largest(nums):\n    best = nums[0]\n    for n in nums:\n        if n < best:\n            best = n\n    return best\n\nprint(largest([3, 9, 2]))\n"
    body = {"language": "python", "source": "web", "code": code, "error_text": "2\n", "expected_output": "9"}
    attempt = client.post("/attempts", json=body).json()
    assert attempt["buggy_line"] == 4 and attempt["category"] == "wrong_operator"
    hints = [client.post(f"/attempts/{attempt['id']}/hint").json() for _ in range(5)]
    assert "`2`" in hints[0]["text"] and "`9`" in hints[0]["text"]
    assert RUNNER.run_python(hints[4]["solution_code"]).stdout.strip() == "9"
    assert client.post("/attempts", json={**body, "expected_output": "2"}).status_code == 400


LARGEST = "def second_largest(xs):\n    best = xs[0]\n    for x in xs:\n        if x > best:\n            best = x\n    return best\n\nprint(second_largest([4, 9, 7]))\n"


def test_a_change_that_is_only_lucky_is_never_shown():
    # `return x` gives the last number, which happens to be the expected 7.
    f = failure(LARGEST, "7")
    assert engine._matching_edits("python", LARGEST, "7", None), "a small change does print the expected result"
    assert diagnose(f).mistake == "wrong_output" and repair(f).code is None
    body = {"language": "python", "source": "web", "code": LARGEST, "error_text": "9\n", "expected_output": "7"}
    attempt = client.post("/attempts", json=body).json()
    hints = [client.post(f"/attempts/{attempt['id']}/hint").json() for _ in range(5)]
    assert hints[4]["solution_code"] is None and "only by luck" in hints[4]["explanation"]
    assert all("return x" not in h["text"] for h in hints)


def test_without_the_trained_model_no_match_counts_as_proven():
    assert not Certainty("missing.json").is_certain([1.0] * 16, True)


def test_wrong_results_get_hints_with_the_values_of_this_program():
    code = "def average(marks):\n    total = 0\n    for m in marks:\n        total += m\n    return total * len(marks)\n\nprint(average([{}]))\n"
    texts = []
    for numbers, expected in (("60, 70, 80", "70.0"), ("5, 9", "7.0")):
        d = diagnose(failure(code.format(numbers), expected))
        texts.append([write_level(n, d, "python") for n in (1, 2, 3)])
    assert "9 times as much" in texts[0][0] and "`total` was 210" in texts[0][2]
    assert "4 times as much" in texts[1][0] and "`total` was 14" in texts[1][2]


def test_wrong_output_in_java_is_diagnosed_and_repaired():
    if not LocalSubprocessRunner._find_java_binaries()[0]:
        pytest.skip("javac not installed")
    code = "public class Main {\n    public static void main(String[] args) {\n        int s = 0;\n        for (int i = 1; i < 5; i++) {\n            s += i;\n        }\n        System.out.println(s);\n    }\n}\n"
    body = {"language": "java", "source": "web", "code": code, "error_text": "10\n", "expected_output": "15"}
    attempt = client.post("/attempts", json=body).json()
    hints = [client.post(f"/attempts/{attempt['id']}/hint").json() for _ in range(5)]
    assert attempt["buggy_line"] == 4 and "i <= 5" in hints[4]["solution_code"]
    assert all("i <= 5" not in hint["text"] for hint in hints[:3])


def test_editing_keeps_the_level_for_the_same_mistake_and_restarts_for_a_new_one():
    attempt, body = post_attempt(OFF_BY_ONE)
    for _ in range(2):
        client.post(f"/attempts/{attempt['id']}/hint")

    edited = "# my program\n\n" + OFF_BY_ONE.replace("marks", "points")
    same = client.post(f"/attempts/{attempt['id']}/code", json={**body, "code": edited, "error_text": failure(edited).error_text}).json()
    assert same["id"] == attempt["id"] and same["current_level"] == 2
    hint = client.post(f"/attempts/{attempt['id']}/hint").json()
    assert hint["level"] == 3 and "line 6" in hint["text"] and "line 5" in hint["text"]

    other = "print(totl)\ntotal = 3\n"
    new = client.post(f"/attempts/{attempt['id']}/code", json={**body, "code": other, "error_text": failure(other).error_text}).json()
    assert new["id"] != attempt["id"] and new["current_level"] == 0


def test_code_from_the_extension_is_never_run_on_the_server(monkeypatch):
    def forbidden():
        raise AssertionError("extension code must only run on the student's computer")

    f = failure(OFF_BY_ONE + "# extension\n")
    monkeypatch.setattr(tracing, "get_runner", forbidden)
    monkeypatch.setattr(engine, "get_runner", forbidden)
    body = {"language": "python", "source": "extension", "code": f.code, "error_text": f.error_text}
    attempt = client.post("/attempts", json=body).json()
    hints = [client.post(f"/attempts/{attempt['id']}/hint").json() for _ in range(5)]
    assert "`marks`" in hints[0]["text"]
    assert "range(len(marks)):" in hints[4]["solution_code"]
    assert "not run here" in hints[4]["explanation"]


def test_level_4_example_is_a_different_program_with_both_versions():
    d = diagnose(failure(OFF_BY_ONE))
    example = write_example(d, OFF_BY_ONE, "python")
    assert "WITH THE MISTAKE" in example["code"] and "CORRECTED" in example["code"]
    assert "marks" not in example["code"]


def test_old_database_gets_the_new_columns(tmp_path):
    path = str(tmp_path / "old.db")
    init_db(path)
    with sqlite3.connect(path) as conn:
        conn.execute("ALTER TABLE attempts DROP COLUMN stdin")
        conn.execute("ALTER TABLE attempts DROP COLUMN expected_output")
    conn.close()
    init_db(path)
    conn = sqlite3.connect(path)
    columns = {row[1] for row in conn.execute("PRAGMA table_info(attempts)")}
    conn.close()
    assert {"stdin", "expected_output"} <= columns


def test_counting_down_from_the_size_starts_one_too_late():
    code = "names = ['Al', 'Bo', 'Cy']\ni = len(names)\nwhile i >= 0:\n    print(names[i])\n    i -= 1\n"
    f = failure(code)
    found = diagnose(f)
    assert (found.mistake, found.line) == ("starts_past_end", 2)
    assert repair(f).output.split() == ["Cy", "Bo", "Al"]


@pytest.mark.parametrize("code, error, mistake, line, corrected", [
    ('#include <iostream>\nint main() {\n    std::cout << "Sum: << 4 << std::endl;\n}\n', "solution.cpp:3:18: error: missing terminating \" character", "unclosed_text", 3, 'std::cout << "Sum:" << 4 << std::endl;'),
    ("#include <iostream>\nusing namespace std;\nint main() {\n    cout << 4 << edl;\n}\n", "solution.cpp:4:18: error: \u2018edl\u2019 was not declared in this scope", "misspelled_name", 4, "cout << 4 << endl;"),
    ("int twice(int n) {\n    int r = n * 2;\n}\nint main() {\n    return twice(2);\n}\n", "solution.cpp:3:1: warning: no return statement in function returning non-void [-Wreturn-type]\nSegmentation fault", "missing_return", 1, "return r;"),
])
def test_common_cpp_slips(code, error, mistake, line, corrected):
    found = diagnose(Failure("cpp", code, error))
    assert (found.mistake, found.line) == (mistake, line)
    assert corrected in engine.propose(found, code, "cpp").code
