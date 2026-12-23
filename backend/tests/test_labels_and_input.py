"""A program that waits for input is not broken, and calculations must match the program's own labels."""

from app.diagnosis import make_failure, repair
from app.diagnosis.labels import find_label_mismatches

CALCULATOR = '''a = int(input("First number: "))
b = int(input("Second number: "))
choice = input("Choose: ")
if choice == "1":
    result = a - b
    print("Addition =", result)
elif choice == "2":
    result = a / b
    print("Multiplication =", result)
else
    result = 0
    print("Invalid choice!")
print("Final Result:", result)
'''


def _repair(code, error, language="python"):
    return repair(make_failure({"language": language, "code": code, "error_text": error, "source": "web"}))


def test_solution_fixes_the_error_and_the_mislabelled_calculations():
    fixed = _repair(CALCULATOR, '  File "solution.py", line 10\n    else\n        ^\nSyntaxError: expected \':\'\n')
    assert "else:\n" in fixed.code
    assert 'result = a + b\n    print("Addition' in fixed.code and 'result = a * b\n    print("Multiplication' in fixed.code
    assert len(fixed.noticed) == 2
    assert fixed.checked == "ran" and fixed.needs_input and fixed.remaining_error is None
    assert fixed.questions == ["First number", "Second number", "Choose"]


def test_labels_that_do_not_name_one_calculation_are_left_alone():
    for code in (
        'total = price - discount\nprint("Total:", total)\n', 'r = a - b\nprint("Addition =", other)\n',
        'r = a // b\nprint("Division =", r)\n', 'r = a - b\nprint("Sum minus discount", r)\n', 'r = a + b\nprint("Sum:", r)\n',
        "def add_tax(a, b):\n    return a * b\n",
    ):
        assert find_label_mismatches(code) == [], code


def test_labels_in_java_cpp_and_function_names():
    assert find_label_mismatches('int r = a - b;\nSystem.out.println("Sum: " + r);\n')[0].after == "int r = a + b;"
    assert find_label_mismatches('int r = a + b;\nstd::cout << "Product: " << r;\n')[0].after == "int r = a * b;"
    assert find_label_mismatches("def add(a, b):\n    return a - b\n")[0].after == "return a + b"


def test_a_calculation_inside_the_print_line():
    for code, after in (
        ('print("Addition =", a - b)\n', 'print("Addition =", a + b)'),
        ('print(f"Product: {a + b}")\n', 'print(f"Product: {a * b}")'),
        ('print(f"Quotient: {a * b:.2f}")\n', 'print(f"Quotient: {a / b:.2f}")'),
        ('System.out.println("Difference: " + (a + b));\n', 'System.out.println("Difference: " + (a - b));'),
        ('cout << "Sum: " << a - b << endl;\n', 'cout << "Sum: " << a + b << endl;'),
    ):
        assert [m.after for m in find_label_mismatches(code)] == [after], code
    for code in (
        'print("Addition =", a + b)\n', 'print("Total:", a - b)\n', 'print("Sum:", round(a - b, 2))\n', 'print("Sum:", a - b + c)\n',
        'print("Sum:", a, a - b)\n'.replace("a - b", "len(a)"), 'print(f"Sum of a - b: {x}")\n', 'print("Remainder:", a - b, a % b)\n',
    ):
        assert find_label_mismatches(code) == [], code
