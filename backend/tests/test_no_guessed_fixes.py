"""Level 5 must not show a program that merely runs: the fix has to follow from the student's own code."""

import pytest

from app.diagnosis import Failure, diagnose, repair
from app.diagnosis.writer import write_no_solution

ENDLESS = "Execution timed out after 5 seconds. Check for an infinite loop or heavy recursion."


def java(body):
    rows = "".join(f"        {row}\n" for row in body.split("\n"))
    return "public class Main {\n    public static void main(String[] args) {\n" + rows + "    }\n}\n"


def cpp(body):
    rows = "".join(f"    {row}\n" for row in body.split("\n"))
    return "#include <iostream>\nusing namespace std;\nint main() {\n" + rows + "}\n"


UNKNOWN_STEP = {  # stepping by 1 would end each loop, but nothing in the program says that it is right
    "halving": ("java", java("int sheet = 32;\nint folds = 0;\nwhile (sheet > 1) {\n    folds++;\n}\nSystem.out.println(folds);")),
    "digits": ("python", "n = 507\ntotal = 0\nwhile n > 0:\n    total += n % 10\nprint(total)\n"),
    "doubling": ("python", "rice = 1\ndays = 0\nwhile rice < 1000:\n    days += 1\nprint(days)\n"),
    "name only in text": ("cpp", cpp('int water = 90;\nint cups = 0;\nwhile (water > 5) {\n    cout << "water";\n    cups++;\n}')),
}


@pytest.mark.parametrize("name", UNKNOWN_STEP)
def test_unknown_step_is_left_to_the_student(name):
    language, code = UNKNOWN_STEP[name]
    f = Failure(language, code, ENDLESS, True)
    assert diagnose(f).mistake == "counter_never_changes"
    assert repair(f).code is None
    advice = write_no_solution(diagnose(f), language)
    assert "inside the loop" in advice and "{" not in advice  # every blank in the template is filled in


CLEAR_STEP = {
    "each value printed": ("i = 1\nwhile i <= 3:\n    print(i)\n", "1 2 3"),
    "even numbers": ("i = 0\neven = 0\nwhile i < 6:\n    if i % 2 == 0:\n        even += 1\nprint(even)\n", "3"),
    "counts the rounds": ("i = 0\nwhile i < 2:\n    print('*')\n", "* *"),
    "countdown": ("t = 2\nwhile t > 0:\n    print(t)\n", "2 1"),
    "position in a list": ("a = [4, 8]\nk = 0\nn = 0\nwhile k < 2:\n    n += 1\n    print(a[k])\n", "4 8"),
}


@pytest.mark.parametrize("name", CLEAR_STEP)
def test_counter_is_still_moved_when_the_code_shows_the_step(name):
    code, printed = CLEAR_STEP[name]
    fixed = repair(Failure("python", code, ENDLESS, True))
    assert fixed.checked == "ran" and fixed.output.split() == printed.split()
    assert "changes by 1" in fixed.assumptions[0]


JAVA_ERROR = "Main.java:4: error: unclosed string literal"
CPP_ERROR = 'solution.cpp:5:13: error: missing terminating " character'
PYTHON_ERROR = '  File "solution.py", line 2\n    x\n    ^\nSyntaxError: unterminated string literal (detected at line 2)\n'
OPEN_TEXT = {
    "value after <<": ("cpp", cpp('int age = 9;\ncout << "Age << age << endl;'), CPP_ERROR, 'cout << "Age " << age << endl;', True),
    "line end after <<": ("cpp", cpp('int age = 9;\ncout << "Done << endl;'), CPP_ERROR, 'cout << "Done" << endl;', False),
    "Java value after +": ("java", java('String pet = "Rex";\nSystem.out.println("Pet: + pet);'), JAVA_ERROR, 'println("Pet: " + pet);', True),
    "Python value after +": ("python", "pet = 'Rex'\nprint(\"Pet: + pet)\n", PYTHON_ERROR, 'print("Pet: " + pet)', True),
    "Python value after a comma": ("python", "pet = 'Rex'\nprint(\"Pet:, pet)\n", PYTHON_ERROR, 'print("Pet:", pet)', True),
    "a plus that is text": ("python", "pet = 'Rex'\nprint(\"salt + pepper)\n", PYTHON_ERROR, 'print("salt + pepper")', False),
}


@pytest.mark.parametrize("name", OPEN_TEXT)
def test_text_is_closed_before_the_value_that_follows_it(name):
    language, code, error, expected, is_choice = OPEN_TEXT[name]
    f = Failure(language, code, error)
    assert diagnose(f).mistake == "unclosed_text"
    fixed = repair(f)
    assert expected in fixed.code and bool(fixed.assumptions) is is_choice
