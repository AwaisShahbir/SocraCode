from app.categories import BugCategory
from app.hints.context_analyzer import analyze_code_context, format_code_aware_addon


def test_cpp_missing_semicolon_points_to_previous_statement_role():
    code = (
        "#include <iostream>\n"
        "int main() {\n"
        '    cout << "Modulus = " << num1 % num2\n'
        '    cout << "Done";\n'
        "    return 0;\n"
        "}\n"
    )
    ctx = analyze_code_context(
        language="cpp",
        code=code,
        category=BugCategory.SYNTAX_ERROR,
        buggy_line=4,
        error_type="SyntaxError",
        error_message="expected ';' before 'cout'",
    )
    assert ctx.sub_bug == "missing_semicolon"
    assert ctx.focus_line == 3
    assert ctx.statement_role == "output statement"
    assert ctx.previous_line_note is not None

    l1 = format_code_aware_addon(1, ctx, "cpp", "SyntaxError")
    assert "output statement" in l1
    l3 = format_code_aware_addon(3, ctx, "cpp", "SyntaxError")
    assert "line 3" in l3


def test_cpp_stream_gap_produces_distinct_code_specific_hint():
    code = "int main() {\n    int a, b, c;\n    cin >> a >>   >> c;\n    return 0;\n}\n"
    ctx = analyze_code_context(
        language="cpp",
        code=code,
        category=BugCategory.SYNTAX_ERROR,
        buggy_line=3,
        error_type="SyntaxError",
        error_message="expected primary-expression before '>>' token",
    )
    assert ctx.sub_bug == "stream_gap"
    assert ctx.statement_role == "input stream statement"
    l1 = format_code_aware_addon(1, ctx, "cpp", "SyntaxError")
    assert "chained stream operator" in l1
