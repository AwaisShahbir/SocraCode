"""A counter that starts at 0 and never goes up needs counting, not a check for zero."""

import pytest

from app.diagnosis import WRONG_OUTPUT, Failure, diagnose, repair
from app.diagnosis.models import Diagnosis
from app.diagnosis.writer import reveals_fix, write_level
from app.runner.local_runner import LocalSubprocessRunner

RUNNER = LocalSubprocessRunner(timeout_seconds=15)
JAVA_ERROR = 'Exception in thread "main" java.lang.ArithmeticException: / by zero\n\tat Average.main(Average.java:{line})\n'


def java(body):
    return "public class Average {\n    public static void main(String[] args) {\n        int[] marks = {70, 85, 90};\n" + body + "    }\n}\n"


def java_failure(code):
    line = next(n for n, row in enumerate(code.splitlines(), 1) if "/ count" in row)
    return Failure("java", code, JAVA_ERROR.format(line=line))


PYTHON = {
    "loop": ("t = 0\nc = 0\nfor m in [70, 85, 90]:\n    t += m\nprint(t // c)\n", "81"),
    "only some values": ("t = 0\nc = 0\nfor m in [10, 80, 90]:\n    if m > 50:\n        t += m\nprint(t / c)\n", "85.0"),
    "one line": ("t = c = 0\nfor m in [2, 4]: t += m  # add\nprint(t / c)\n", "3.0"),
    "while": ("m = [2, 4]\ni = 0\nt = 0\nc = 0\nwhile i < 2:\n    t = t + m[i]\n    i += 1\nprint(t / c)\n", "3.0"),
    "statement over two lines": ("t = 0\nc = 0\nfor m in [2, 4]:\n    t += (m +\n          1)\nprint(t / c)\n", "4.0"),
    "running average": ("t = 0\nc = 0\nfor m in [2, 4]:\n    t += m\n    a = t / c\nprint(a)\n", "3.0"),
}


@pytest.mark.parametrize("name", PYTHON)
def test_python_counter_is_counted(name):
    code, printed = PYTHON[name]
    f = Failure("python", code, RUNNER.run_python(code).stderr)
    found = diagnose(f)
    assert found.mistake == "counter_stays_zero"
    fixed = repair(f)
    assert fixed.checked == "ran" and fixed.output.strip() == printed, fixed
    assert not any(reveals_fix(write_level(n, found, "python"), found, code, "python") for n in (1, 2, 3))


JAVA = {
    "braces": "        int total = 0;\n        int count = 0;\n        for (int mark : marks) {\n            total += mark;\n        }\n",
    "no braces": "        int total = 0, count = 0;\n        for (int mark : marks)\n            total += mark;\n",
    "one line": "        int total = 0;\n        int count = 0;\n        for (int i = 0; i < marks.length; i++) total = total + marks[i];\n",
    "condition": "        int total = 0;\n        int count = 0;\n        for (int mark : marks)\n            if (mark > 0)\n                total += mark; // add\n",
}


@pytest.mark.parametrize("name", JAVA)
def test_java_counter_is_counted(name):
    if not RUNNER._find_java_binaries()[0]:
        pytest.skip("javac not installed")
    code = java(JAVA[name] + '        System.out.println("Average: " + total / count);\n')
    f = java_failure(code)
    found = diagnose(f)
    assert found.mistake == "counter_stays_zero"
    fixed = repair(f)
    assert fixed.checked == "ran" and fixed.output.strip() == "Average: 81", fixed
    assert not any(reveals_fix(write_level(n, found, "java"), found, code, "java") for n in (1, 2, 3))


def test_cpp_crash_without_a_message_is_recognised():
    code = "#include <iostream>\nint main() {\n    int total = 0;\n    int count = 0;\n    for (int i = 1; i < 4; i++) {\n        total += i;\n    }\n    std::cout << total / count;\n}\n"
    found = diagnose(Failure("cpp", code, "Execution failed", may_run=False))
    assert (found.mistake, found.line, found.facts["loop_line"]) == ("counter_stays_zero", 8, 5)
    decimals = code.replace("int total", "double total")  # gives inf, it does not crash
    other = diagnose(Failure("cpp", decimals, "Execution failed", may_run=False))
    assert other is None or other.mistake != "counter_stays_zero"


@pytest.mark.parametrize("code", [
    "t = 0\nc = 0\nfor m in []:\n    t += m\n    c += 1\nprint(t / c)\n",  # it counts, but there was nothing to count
    "t = 5\nc = 0\nprint(t / c)\n",  # no loop
    "t = 0\nc = 0\nfor m in [1]:\n    print(m)\nprint(t / c)\n",  # nothing is added up
    "def f(t, c):\n    for m in [1]:\n        t += m\n    return t / c\nprint(f(1, 0))\n",  # the caller chose 0
])
def test_other_zeros_still_get_a_check_for_zero(code):
    f = Failure("python", code, RUNNER.run_python(code).stderr)
    assert isinstance(diagnose(f), Diagnosis) and diagnose(f).mistake == "divide_by_zero"
    assert repair(f).checked == "ran"


@pytest.mark.parametrize("expected,checked", [("Average: 81.5", "output"), ("Average: 81.50", "ran")])
def test_java_decimals_print_infinity_instead_of_crashing(expected, checked):
    if not RUNNER._find_java_binaries()[0]:
        pytest.skip("javac not installed")
    code = java("        double total = 0;\n        int count = 0;\n        for (int mark : new int[]{70, 93}) {\n            total += mark;\n        }\n        System.out.println(\"Average: \" + total / count);\n")
    f = Failure("java", code, f"{WRONG_OUTPUT}\n{RUNNER.run_java(code).stdout}", expected_output=expected)
    assert "Infinity" in f.error_text and diagnose(f).mistake == "counter_stays_zero"
    fixed = repair(f)
    assert "count++;" in fixed.code and (fixed.checked, fixed.output.strip()) == (checked, "Average: 81.5")
