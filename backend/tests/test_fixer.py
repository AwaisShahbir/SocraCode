import ast
import pytest
from app.categories import BugCategory
from app.rules.fixer import RuleBasedFixer


def test_fix_missing_colon():
    fixer = RuleBasedFixer()
    code = "def is_valid(x)\n    return x > 0"
    res = fixer.generate_fix(code, BugCategory.SYNTAX_ERROR, buggy_line=1, context={})
    assert res.can_fix is True
    assert res.fixed_code is not None
    assert "def is_valid(x):" in res.fixed_code
    ast.parse(res.fixed_code)


def test_fix_undefined_name_typo():
    fixer = RuleBasedFixer()
    code = "counter = 1\nprint(contuer)"
    res = fixer.generate_fix(
        code,
        BugCategory.UNDEFINED_NAME,
        buggy_line=2,
        context={"undefined_name": "contuer", "suggested_name": "counter"},
    )
    assert res.can_fix is True
    assert res.fixed_code is not None
    assert "print(counter)" in res.fixed_code
    ast.parse(res.fixed_code)


def test_fix_python_index_bounds():
    fixer = RuleBasedFixer()
    code = "def get_last(scores):\n    return scores[len(scores)]"
    res = fixer.generate_fix(code, BugCategory.INDEX_OUT_OF_RANGE, buggy_line=2, context={})
    assert res.can_fix is True
    assert res.fixed_code is not None
    assert "scores[len(scores) - 1]" in res.fixed_code
    ast.parse(res.fixed_code)


def test_fix_python_wrong_operator_in_condition():
    fixer = RuleBasedFixer()
    code = "def check(x):\n    if x = 5:\n        return True"
    res = fixer.generate_fix(code, BugCategory.SYNTAX_ERROR, buggy_line=2, context={})
    assert res.can_fix is True
    assert res.fixed_code is not None
    assert "if x == 5:" in res.fixed_code
    ast.parse(res.fixed_code)


def test_fix_python_missing_return():
    fixer = RuleBasedFixer()
    code = "def add_two(a, b):\n    total = a + b"
    res = fixer.generate_fix(code, BugCategory.MISSING_RETURN, buggy_line=2, context={})
    assert res.can_fix is True
    assert res.fixed_code is not None
    assert "return total" in res.fixed_code
    ast.parse(res.fixed_code)


def test_fix_cpp_stream_gap_unambiguous_variable():
    fixer = RuleBasedFixer()
    code = """#include <iostream>
using namespace std;

int main()
{
    int a, b, c, d, e, f, sum;

    cout << "Enter 6 numbers: ";
    cin >> a >> b >> c >>   >> e >> f;

    sum = a + b + c + d + e + f;

    cout << "Sum = " << sum;

    return 0;
}"""
    res = fixer.generate_fix(
        code,
        BugCategory.SYNTAX_ERROR,
        buggy_line=9,
        context={},
        language="cpp",
    )
    assert res.can_fix is True
    assert res.fixed_code is not None
    assert "cin >> a >> b >> c >> d >> e >> f;" in res.fixed_code
    assert "'d'" in res.explanation


def test_fix_cpp_stream_gap_ambiguous_refuses_to_guess():
    fixer = RuleBasedFixer()
    code = """#include <iostream>
using namespace std;

int main() {
    int a, b, d, g, sum;
    cin >> a >>   >> b;
    sum = a + b + d + g;
    return 0;
}"""
    res = fixer.generate_fix(
        code,
        BugCategory.SYNTAX_ERROR,
        buggy_line=6,
        context={},
        language="cpp",
    )
    assert res.can_fix is False
    assert res.fixed_code is None


def test_fix_cpp_vector_bounds():
    fixer = RuleBasedFixer()
    code = """#include <vector>
int top(const std::vector<int>& scores) {
    return scores.at(scores.size());
}"""
    res = fixer.generate_fix(
        code,
        BugCategory.INDEX_OUT_OF_RANGE,
        buggy_line=1,
        context={},
        language="cpp",
    )
    assert res.can_fix is True
    assert res.fixed_code is not None
    assert "scores.at(scores.size() - 1)" in res.fixed_code


def test_fix_cpp_missing_return():
    fixer = RuleBasedFixer()
    code = """int square(int n) {
    int res = n * n;
}"""
    res = fixer.generate_fix(
        code,
        BugCategory.MISSING_RETURN,
        buggy_line=2,
        context={},
        language="cpp",
    )
    assert res.can_fix is True
    assert res.fixed_code is not None
    assert "return res;" in res.fixed_code


def test_fix_java_array_bounds_and_missing_return():
    fixer = RuleBasedFixer()
    bounds_code = """public class Solution {
    public static int getTop(int[] scores) {
        return scores[scores.length];
    }
}"""
    res1 = fixer.generate_fix(
        bounds_code,
        BugCategory.INDEX_OUT_OF_RANGE,
        buggy_line=3,
        context={},
        language="java",
    )
    assert res1.can_fix is True
    assert res1.fixed_code is not None
    assert "scores[scores.length - 1]" in res1.fixed_code

    ret_code = """public class Solution {
    public static int compute(int n) {
        int ans = n * 2;
    }
}"""
    res2 = fixer.generate_fix(
        ret_code,
        BugCategory.MISSING_RETURN,
        buggy_line=4,
        context={},
        language="java",
    )
    assert res2.can_fix is True
    assert res2.fixed_code is not None
    assert "return ans;" in res2.fixed_code


def test_unverified_fix_fallback():
    fixer = RuleBasedFixer()
    code = "def complex_algo():\n    pass"
    res = fixer.generate_fix(code, BugCategory.WRONG_OPERATOR, buggy_line=1, context={})
    assert res.can_fix is False
    assert "can't verify a full fix" in res.explanation
