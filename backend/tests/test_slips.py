"""Slips that the program itself shows (app/diagnosis/slips.py): found, corrected, and never reported by mistake."""

import pytest

from app.diagnosis import WRONG_OUTPUT, Failure, diagnose, repair
from app.diagnosis.examples import EXAMPLES
from app.diagnosis.slips import SURE, find_slips
from app.diagnosis.writer import reveals_fix, write_level
from app.runner.local_runner import LocalSubprocessRunner

RUNNER = LocalSubprocessRunner(timeout_seconds=15)


def failure(code, expected=None, seconds=15):
    run = RUNNER.run_python(code, timeout_seconds=seconds)
    error = f"{WRONG_OUTPUT}\n{run.stdout}" if expected is not None else run.stderr
    return Failure("python", code, error, run.timed_out, None, expected)


WRONG = {  # name: (mistake, program, expected output)
    "compares instead of stores": ("value_not_stored", "t = 1\nfor n in [2, 3]:\n    t == t + n\nprint(t)\n", "6"),
    "sorted without keeping": ("value_not_stored", "names = ['b', 'a']\nsorted(names)  # in order\nprint(names[0])\n", "a"),
    "two texts not kept": ("result_ignored", "s = ' ab '\ns.strip()\ns.upper()\nprint(s)\n", "AB"),
    "answer not kept": ("unused_answer", "def twice(n):\n    return n * 2\nx = 4\ntwice(x)\nprint(x)\n", "8"),
    "list printed empty": ("never_filled", "def odd(ns):\n    out = []\n    for n in ns:\n        if n % 2:\n            n\n    return out\nprint(odd([1, 2, 3]))\n", "[1, 3]"),
    "smallest by position": ("extreme_start", "a = [6, 4, 9]\nlow = 0\nfor i in range(len(a)):\n    if a[i] < low:\n        low = a[i]\nprint(low)\n", "4"),
}


@pytest.mark.parametrize("name", WRONG)
def test_slip_is_found_and_corrected(name):
    mistake, code, expected = WRONG[name]
    f = failure(code, expected)
    found = diagnose(f)
    assert found.mistake == mistake
    fixed = repair(f)
    assert fixed.checked == "output" and RUNNER.run_python(fixed.code).stdout.strip() == expected
    assert not any(reveals_fix(write_level(n, found, "python"), found, code, "python") for n in (1, 2, 3))


def test_a_sure_slip_that_does_not_explain_everything_gets_hints_but_no_program():
    f = failure("t = 0\nfor n in [2, 3]:\n    t + n\nprint(t)\n", "1000")
    assert diagnose(f).mistake == "value_not_stored"
    assert repair(f).code is None


def test_code_from_the_extension_is_recognised_without_running_it(monkeypatch):
    monkeypatch.setattr("app.diagnosis.engine._run", lambda *a: pytest.fail("ran the student's code"))
    monkeypatch.setattr("app.diagnosis.engine._printing", lambda *a: pytest.fail("ran the student's code"))
    f = Failure("python", "t = 0\nfor n in [2, 3]:\n    t + n\nprint(t)\n", f"{WRONG_OUTPUT}\n0", expected_output="5", may_run=False)
    assert diagnose(f).mistake == "value_not_stored" and repair(f).code is None


def test_unfilled_list_behind_a_crash_is_explained_without_guessing():
    f = failure("good = []\nfor m in [40, 80]:\n    if m > 50:\n        print(m)\nprint(sum(good) / len(good))\n")
    assert (diagnose(f).mistake, diagnose(f).line) == ("never_filled", 5)
    assert repair(f).code is None  # a check for zero would only hide the mistake


def test_step_inside_an_if_is_moved():
    f = failure("i = 0\nwhile i < 3:\n    if i != 1:\n        print(i)\n        i += 1\n", seconds=3)
    assert diagnose(f).mistake == "step_in_condition"
    fixed = repair(f)
    assert fixed.checked == "ran" and fixed.output.split() == ["0", "2"]


def test_java_counter_unknown_because_the_loop_ended_too_early():
    code = "public class Main {\n    public static void main(String[] args) {\n        for (int i = 0; i < 3; i++);\n        {\n            System.out.println(i);\n        }\n    }\n}\n"
    error = "Main.java:5: error: cannot find symbol\n            System.out.println(i);\n                               ^\n  symbol:   variable i\n  location: class Main\n1 error"
    found = diagnose(Failure("java", code, error, may_run=False))
    assert (found.mistake, found.line) == ("stray_semicolon", 3)
    assert "`i`" in write_level(1, found, "java")


FINE = [
    ("python", "out = []\nfor n in [1, 2]:\n    out.append(n)\nprint(out[0])\n"),
    ("python", "def fill(xs):\n    xs.append(1)\nout = []\nfor n in [1]:\n    fill(out)\nprint(out)\n"),
    ("python", "out = []\nfor n in [1]:\n    out += [n]\nprint(out)\n"),
    ("python", "'''About this program'''\nx = 3\nprint(x)\n"),
    ("java", "class A { static void f() {\n    int i = 0;\n    do {\n        i++;\n    }\n    while (i < 3);\n} }\n"),
    ("java", "class A { static void f(int d) {\n    switch (d) {\n        case 1:\n        case 2:\n            System.out.println(1);\n            break;\n        default: System.out.println(2);\n    }\n} }\n"),
    ("cpp", "int f() {\n    std::vector<int> v;\n    for (int i = 0; i < 3; i++) {\n        std::cin >> v;\n    }\n    return v[0];\n}\n"),
    ("cpp", "int f() {\n    int a = 1;\n    Node * p;\n    std::cout << a;\n    return a;\n}\n"),
]


@pytest.mark.parametrize("language,code", FINE)
def test_correct_programs_have_no_slips(language, code):
    assert [d.mistake for d in find_slips(language, code)] == []


def test_no_corrected_example_has_a_sure_slip():
    wrong = [(e.language, e.title, d.mistake) for e in EXAMPLES for d in find_slips(e.language, e.right) if d.mistake in SURE]
    assert wrong == []
