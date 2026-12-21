from app.parser.cpp_parser import CppErrorParser
from app.parser.java_parser import JavaErrorParser
from app.parser.treesitter_helper import find_syntax_error


def test_treesitter_java_detects_missing_semicolon_and_valid_code():
    valid_java = (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        "        int x = 5;\n"
        "    }\n"
        "}\n"
    )
    assert find_syntax_error("java", valid_java) is None

    broken_java = (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        "        int x = 5\n"
        "    }\n"
        "}\n"
    )
    err = find_syntax_error("java", broken_java)
    assert err is not None
    assert err[0] == 3
    assert err[1] >= 1


def test_treesitter_cpp_detects_syntax_error_and_valid_code():
    valid_cpp = (
        "#include <iostream>\n"
        "int main() {\n"
        "    int total = 10;\n"
        "    return 0;\n"
        "}\n"
    )
    assert find_syntax_error("cpp", valid_cpp) is None

    broken_cpp = (
        "#include <iostream>\n"
        "int main() {\n"
        "    int total = 10\n"
        "    return 0;\n"
        "}\n"
    )
    err = find_syntax_error("cpp", broken_cpp)
    assert err is not None
    assert err[0] == 3


def test_parsers_use_treesitter_fallback_when_stderr_is_generic():
    java_parser = JavaErrorParser()
    java_res = java_parser.parse(
        "public class Main {\n    public static void main(String[] args) {\n        int x = 1\n    }\n}\n",
        "Compilation failed",
    )
    assert java_res.has_error is True
    assert java_res.error_type == "SyntaxError"
    assert java_res.line_number == 3
    assert java_res.column_number is not None

    cpp_parser = CppErrorParser()
    cpp_res = cpp_parser.parse(
        "int main() {\n    int y = 2\n    return 0;\n}\n",
        "Compilation failed",
    )
    assert cpp_res.has_error is True
    assert cpp_res.error_type == "SyntaxError"
    assert cpp_res.line_number == 2
    assert cpp_res.column_number is not None
