"""
SocraCode Multi-Language Bug Injection Generator.
Introduces controlled synthetic bugs across all 8 canonical bug categories
into clean Python, Java, and C++ reference programs.
"""

import json
import os
import random
import re
from typing import Dict, List, Optional, Tuple


ALL_CATEGORIES = [
    "syntax_error",
    "undefined_name",
    "type_error",
    "index_out_of_range",
    "wrong_operator",
    "missing_return",
    "loop_boundary",
    "wrong_variable",
]


class BugInjector:
    """Injects syntax and semantic bugs across all 8 categories for Python, Java, and C++."""

    def __init__(self, seed: Optional[int] = 42):
        self._rng = random.Random(seed)

    @staticmethod
    def _norm_lang(language: str) -> str:
        norm = language.lower().strip()
        if norm in ("c++", "cpp"):
            return "cpp"
        if norm == "java":
            return "java"
        return "python"

    def inject_syntax_error(self, code: str, language: str = "python") -> Tuple[str, str, int, str, str]:
        lang = self._norm_lang(language)
        lines = code.splitlines()
        if lang in ("java", "cpp"):
            candidates = [
                i for i, line in enumerate(lines)
                if line.rstrip().endswith(";") and not line.strip().startswith("//")
            ]
            if candidates:
                idx = self._rng.choice(candidates)
                lines[idx] = lines[idx].rstrip()[:-1]
                return "\n".join(lines), "syntax_error", idx + 1, "SyntaxError", "expected ';' before next token"
            return code + "\nint broken_stmt = 1", "syntax_error", len(lines) + 1, "SyntaxError", "expected ';'"

        candidates = [
            i for i, line in enumerate(lines)
            if line.rstrip().endswith(":")
            and any(line.strip().startswith(kw) for kw in ("if ", "elif ", "else:", "for ", "while ", "def ", "class "))
        ]
        if candidates:
            idx = self._rng.choice(candidates)
            lines[idx] = lines[idx].rstrip()[:-1]
            return "\n".join(lines), "syntax_error", idx + 1, "SyntaxError", "expected ':'"
        return code + "\nif True\n    pass", "syntax_error", len(lines) + 1, "SyntaxError", "expected ':'"

    def inject_undefined_name(self, code: str, language: str = "python") -> Tuple[str, str, int, str, str]:
        lang = self._norm_lang(language)
        lines = code.splitlines()
        comment_prefix = "//" if lang in ("java", "cpp") else "#"
        candidates = [
            i for i, line in enumerate(lines)
            if ("=" in line or "return " in line)
            and not line.strip().startswith(comment_prefix)
            and not line.strip().startswith("import ")
            and not line.strip().startswith("#include")
        ]
        if candidates:
            idx = self._rng.choice(candidates)
            line = lines[idx]
            tokens = re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\b", line)
            skip = {"def", "return", "if", "elif", "else", "for", "while", "int", "public", "static", "class", "const", "std", "vector", "in", "range", "len", "static_cast"}
            usable = [t for t in tokens if t not in skip and len(t) >= 2]
            if usable:
                chosen = self._rng.choice(usable)
                typo = chosen[:-1] + "x" if len(chosen) > 2 else chosen + "_typo"
                lines[idx] = re.sub(rf"\b{re.escape(chosen)}\b", typo, line, count=1)
                msg = (
                    f"cannot find symbol; symbol: variable {typo}"
                    if lang == "java"
                    else f"'{typo}' was not declared in this scope"
                    if lang == "cpp"
                    else f"name '{typo}' is not defined"
                )
                return "\n".join(lines), "undefined_name", idx + 1, "NameError", msg
        return code, "undefined_name", 1, "NameError", "name 'undefined_var' is not defined"

    def inject_type_error(self, code: str, language: str = "python") -> Tuple[str, str, int, str, str]:
        lang = self._norm_lang(language)
        lines = code.splitlines()
        if lang in ("java", "cpp"):
            candidates = [
                i for i, line in enumerate(lines)
                if re.search(r"\bint[ \t]+[A-Za-z_][A-Za-z0-9_]*[ \t]*=[ \t]*[^;\r\n]+;", line)
            ]
            if candidates:
                idx = self._rng.choice(candidates)
                lines[idx] = re.sub(r"=[ \t]*[^;\r\n]+;", '= "invalid_text";', lines[idx], count=1)
                msg = (
                    "incompatible types: String cannot be converted to int"
                    if lang == "java"
                    else "cannot convert 'const char*' to 'int' in initialization"
                )
                return "\n".join(lines), "type_error", idx + 1, "TypeError", msg
            return code + '\nint mismatch = "text";', "type_error", len(lines) + 1, "TypeError", "incompatible types"

        candidates = [
            i for i, line in enumerate(lines)
            if re.search(r"^\s*[A-Za-z_][A-Za-z0-9_]*\s*[+\-]?=\s*", line)
            and not line.strip().startswith("#")
        ]
        if candidates:
            idx = self._rng.choice(candidates)
            indent = lines[idx][: len(lines[idx]) - len(lines[idx].lstrip())]
            lines.insert(idx + 1, f'{indent}type_mismatch = "10" + 5')
            return (
                "\n".join(lines),
                "type_error",
                idx + 2,
                "TypeError",
                'can only concatenate str (not "int") to str',
            )
        return code + '\nresult = "10" + 5', "type_error", len(lines) + 1, "TypeError", "unsupported operand type(s)"

    def inject_off_by_one(self, code: str, language: str = "python") -> Tuple[str, str, int, str, str]:
        lang = self._norm_lang(language)
        lines = code.splitlines()
        if lang in ("java", "cpp"):
            candidates = [i for i, line in enumerate(lines) if " < " in line and ("for" in line or "while" in line)]
            if candidates:
                idx = self._rng.choice(candidates)
                lines[idx] = lines[idx].replace(" < ", " <= ", 1)
                err_type = "ArrayIndexOutOfBoundsException" if lang == "java" else "SegmentationFault"
                msg = "Index out of bounds for length" if lang == "java" else "std::out_of_range or invalid memory access"
                return "\n".join(lines), "index_out_of_range", idx + 1, err_type, msg
            candidates = [i for i, line in enumerate(lines) if "[" in line and "]" in line]
            if candidates:
                idx = self._rng.choice(candidates)
                lines[idx] = re.sub(r"\[([A-Za-z_][A-Za-z0-9_]*)\]", r"[\1 + 1]", lines[idx], count=1)
                return "\n".join(lines), "index_out_of_range", idx + 1, "IndexError", "index out of bounds"

        candidates = [i for i, line in enumerate(lines) if "range(len(" in line]
        if candidates:
            idx = self._rng.choice(candidates)
            lines[idx] = re.sub(r"range\(len\(([^)]+)\)\)", r"range(len(\1) + 1)", lines[idx], count=1)
            return "\n".join(lines), "index_out_of_range", idx + 1, "IndexError", "list index out of range"

        candidates = [i for i, line in enumerate(lines) if "len(" in line and "- 1" in line]
        if candidates:
            idx = self._rng.choice(candidates)
            lines[idx] = lines[idx].replace("- 1", "+ 1", 1)
            return "\n".join(lines), "index_out_of_range", idx + 1, "IndexError", "list index out of range"

        return code + "\nitem = nums[len(nums)]", "index_out_of_range", len(lines) + 1, "IndexError", "list index out of range"

    def inject_wrong_operator(self, code: str, language: str = "python") -> Tuple[str, str, int, str, str]:
        lang = self._norm_lang(language)
        lines = code.splitlines()
        candidates = [
            i for i, line in enumerate(lines)
            if any(op in line for op in (" > ", " < ", " == ", " != ", " <= "))
        ]
        if candidates:
            idx = self._rng.choice(candidates)
            line = lines[idx]
            if " > " in line:
                lines[idx] = line.replace(" > ", " < ", 1)
            elif " < " in line:
                lines[idx] = line.replace(" < ", " > ", 1)
            elif " == " in line:
                lines[idx] = line.replace(" == ", " != ", 1)
            elif " != " in line:
                lines[idx] = line.replace(" != ", " == ", 1)
            elif " <= " in line:
                lines[idx] = line.replace(" <= ", " >= ", 1)
            return (
                "\n".join(lines),
                "wrong_operator",
                idx + 1,
                "WrongOutput",
                f"Incorrect comparison operator in {lang} condition",
            )
        return code, "wrong_operator", 1, "WrongOutput", "Incorrect comparison operator"

    def inject_missing_return(self, code: str, language: str = "python") -> Tuple[str, str, int, str, str]:
        lang = self._norm_lang(language)
        lines = code.splitlines()
        comment_prefix = "//" if lang in ("java", "cpp") else "#"
        candidates = [i for i, line in enumerate(lines) if line.strip().startswith("return ")]
        if candidates:
            idx = self._rng.choice(candidates)
            lines[idx] = lines[idx].replace("return ", f"{comment_prefix} return ", 1)
            err_type = "ReturnError" if lang in ("java", "cpp") else "TypeError"
            msg = (
                "missing return statement"
                if lang == "java"
                else "control reaches end of non-void function"
                if lang == "cpp"
                else "'NoneType' object is not subscriptable or unsupported operand"
            )
            return "\n".join(lines), "missing_return", idx + 1, err_type, msg
        return code, "missing_return", 1, "ReturnError", "missing return statement"

    def inject_loop_boundary(self, code: str, language: str = "python") -> Tuple[str, str, int, str, str]:
        lang = self._norm_lang(language)
        lines = code.splitlines()
        candidates = [
            i for i, line in enumerate(lines)
            if line.strip().startswith("while ") or line.strip().startswith("while(")
        ]
        if candidates:
            idx = self._rng.choice(candidates)
            indent = lines[idx][: len(lines[idx]) - len(lines[idx].lstrip())]
            lines[idx] = f"{indent}while (true) {{" if lang in ("java", "cpp") else f"{indent}while True:"
            return "\n".join(lines), "loop_boundary", idx + 1, "TimeoutError", "Execution timed out (infinite loop)"

        for_candidates = [i for i, line in enumerate(lines) if line.strip().startswith("for ") or line.strip().startswith("for(")]
        if for_candidates:
            idx = self._rng.choice(for_candidates)
            indent = lines[idx][: len(lines[idx]) - len(lines[idx].lstrip())]
            if lang in ("java", "cpp"):
                lines.insert(idx + 1, f"{indent}    while (true) {{ break; }} // infinite loop boundary")
                lines[idx] = re.sub(r"[A-Za-z_][A-Za-z0-9_]*\+\+", "", lines[idx])
            else:
                lines[idx] = f"{indent}while True:"
            return "\n".join(lines), "loop_boundary", idx + 1, "TimeoutError", "Execution timed out (infinite loop)"

        return code + ("\nwhile (true) {}" if lang in ("java", "cpp") else "\nwhile True:\n    pass"), "loop_boundary", len(lines) + 1, "TimeoutError", "Execution timed out"

    def inject_wrong_variable(self, code: str, language: str = "python") -> Tuple[str, str, int, str, str]:
        lang = self._norm_lang(language)
        lines = code.splitlines()
        all_vars = list(dict.fromkeys(re.findall(r"\b([a-z][a-zA-Z0-9_]{1,})\b", code)))
        reserved = {"def", "return", "if", "elif", "else", "for", "while", "in", "range", "len", "int", "public", "static", "class", "const", "std", "vector", "true", "false", "static_cast", "include"}
        vars_clean = [v for v in all_vars if v not in reserved]

        if len(vars_clean) >= 2:
            candidates = [
                i for i, line in enumerate(lines)
                if ("return " in line or "+=" in line or "= " in line)
                and not line.strip().startswith("#")
                and not line.strip().startswith("//")
            ]
            if candidates:
                idx = self._rng.choice(candidates)
                line = lines[idx]
                present = [v for v in vars_clean if re.search(rf"\b{re.escape(v)}\b", line)]
                other = [v for v in vars_clean if v not in present]
                if present and other:
                    target_var = self._rng.choice(present)
                    replacement_var = self._rng.choice(other)
                    lines[idx] = re.sub(rf"\b{re.escape(target_var)}\b", replacement_var, line, count=1)
                    return (
                        "\n".join(lines),
                        "wrong_variable",
                        idx + 1,
                        "WrongOutput",
                        f"Wrong variable '{replacement_var}' used instead of '{target_var}' in {lang}",
                    )
        return code, "wrong_variable", 1, "WrongOutput", "Wrong variable used in calculation"

    def mutate_program(
        self,
        code: str,
        language: str = "python",
        target_category: Optional[str] = None,
    ) -> Dict[str, object]:
        """Applies a targeted or random bug mutation across all 8 categories."""
        mutator_map = {
            "syntax_error": self.inject_syntax_error,
            "undefined_name": self.inject_undefined_name,
            "type_error": self.inject_type_error,
            "index_out_of_range": self.inject_off_by_one,
            "wrong_operator": self.inject_wrong_operator,
            "missing_return": self.inject_missing_return,
            "loop_boundary": self.inject_loop_boundary,
            "wrong_variable": self.inject_wrong_variable,
        }
        chosen_key = target_category if target_category in mutator_map else self._rng.choice(ALL_CATEGORIES)
        mutated_code, category, line_no, error_type, message = mutator_map[chosen_key](code, language=language)

        return {
            "language": self._norm_lang(language),
            "original_code": code,
            "mutated_code": mutated_code,
            "bug_category": category,
            "buggy_line": line_no,
            "error_type": error_type,
            "message": message,
        }

    def generate_batch(self, items: List[Tuple[str, str]], samples_per_program: int = 16) -> List[Dict[str, object]]:
        """Generates a balanced dataset across all 8 categories for multiple languages."""
        dataset = []
        for code, lang in items:
            for i in range(samples_per_program):
                cat = ALL_CATEGORIES[i % len(ALL_CATEGORIES)]
                dataset.append(self.mutate_program(code, language=lang, target_category=cat))
        return dataset


def run_generation():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    raw_dir = os.path.join(base_dir, "data", "raw")
    gen_dir = os.path.join(base_dir, "data", "generated")
    os.makedirs(gen_dir, exist_ok=True)

    programs = []
    if os.path.exists(raw_dir):
        for fname in sorted(os.listdir(raw_dir)):
            ext = os.path.splitext(fname)[1].lower()
            lang = "python" if ext == ".py" else ("java" if ext == ".java" else ("cpp" if ext == ".cpp" else None))
            if lang:
                with open(os.path.join(raw_dir, fname), "r", encoding="utf-8") as f:
                    programs.append((f.read(), lang))

    if not programs:
        programs = [
            ("def sum_all(arr):\n    s = 0\n    for x in arr:\n        s = s + x\n    return s\n", "python")
        ]

    injector = BugInjector(seed=42)
    dataset = injector.generate_batch(programs, samples_per_program=32)

    out_file = os.path.join(gen_dir, "synthetic_dataset.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(dataset, f, indent=2)
    print(f"Generated {len(dataset)} balanced samples across {len(ALL_CATEGORIES)} categories -> {out_file}")


if __name__ == "__main__":
    run_generation()
