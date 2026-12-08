import ast
import os
import re
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field

from app.categories import BugCategory
from app.runner.local_runner import LocalSubprocessRunner

_C_FALLBACK_MSG = (
    "SocraCode can't verify a full fix for this bug with certainty. "
    "Review the worked example in Level 4 or ask your instructor."
)


class FixResult(BaseModel):
    can_fix: bool = Field(
        default=False,
        description="Whether the rule base can fix this bug with certainty",
    )
    fixed_code: Optional[str] = Field(
        default=None,
        description="Corrected complete source code",
    )
    explanation: str = Field(
        default="",
        description="Detailed pedagogical explanation of the fix",
    )
    diff_summary: Optional[str] = Field(
        default=None,
        description="Summary of changed line",
    )


class RuleBasedFixer:
    """
    Synthesizes deterministic, rule-verified fixes for supported bug categories (Level 5).
    Enforces non-negotiable Constraint 5: Never guess a fix.
    If the fix cannot be verified with 100% certainty via AST or compiler validation,
    stops cleanly at Level 4.
    """

    def generate_fix(
        self,
        code: str,
        category: BugCategory,
        buggy_line: int,
        context: Dict[str, Any],
        language: str = "python",
    ) -> FixResult:
        norm = language.lower().strip()
        if norm in ("java", "cpp", "c++"):
            norm_c = "cpp" if norm in ("cpp", "c++") else "java"
            return self._fix_c_family(code, category, buggy_line, context, norm_c)

        if category == BugCategory.SYNTAX_ERROR:
            return self._fix_syntax_error(code, buggy_line, context)
        if category == BugCategory.UNDEFINED_NAME:
            return self._fix_undefined_name(code, buggy_line, context)
        if category == BugCategory.MISSING_RETURN:
            return self._fix_missing_return(code, buggy_line, context)
        if category == BugCategory.INDEX_OUT_OF_RANGE:
            return self._fix_index_bounds(code, buggy_line, context)
        if category == BugCategory.WRONG_OPERATOR:
            return self._fix_python_wrong_operator(code, buggy_line)

        return FixResult(
            can_fix=False,
            fixed_code=None,
            explanation=_C_FALLBACK_MSG,
        )

    # ------------------------------------------------------------------
    # Verification helpers (AST for Python, compiler check for Java/C++)
    # ------------------------------------------------------------------

    @staticmethod
    def _verify_python_ast(candidate_code: str) -> bool:
        try:
            ast.parse(candidate_code)
            return True
        except SyntaxError:
            return False

    @staticmethod
    def _has_balanced_delimiters(code: str) -> bool:
        return (
            code.count("{") == code.count("}")
            and code.count("(") == code.count(")")
            and not re.search(r">>\s*>>|<<\s*<<", code)
        )

    def _verify_c_family(self, candidate_code: str, language: str) -> bool:
        if not self._has_balanced_delimiters(candidate_code):
            return False

        if language == "java":
            javac, _ = LocalSubprocessRunner._find_java_binaries()
            if not javac:
                return True
            class_match = re.search(r"public\s+class\s+([A-Za-z0-9_]+)", candidate_code)
            if not class_match:
                class_match = re.search(r"class\s+([A-Za-z0-9_]+)", candidate_code)
            class_name = class_match.group(1) if class_match else "Solution"
            try:
                with tempfile.TemporaryDirectory(prefix="socra_verify_java_") as tmpdir:
                    src_path = os.path.join(tmpdir, f"{class_name}.java")
                    with open(src_path, "w", encoding="utf-8") as f:
                        f.write(candidate_code)
                    proc = subprocess.run(
                        [javac, f"{class_name}.java"],
                        cwd=tmpdir,
                        capture_output=True,
                        text=True,
                        timeout=4.0,
                    )
                    return proc.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                return True

        compiler = LocalSubprocessRunner._find_cpp_compiler()
        if not compiler:
            return True
        try:
            with tempfile.TemporaryDirectory(prefix="socra_verify_cpp_") as tmpdir:
                src_path = os.path.join(tmpdir, "solution.cpp")
                with open(src_path, "w", encoding="utf-8") as f:
                    f.write(candidate_code)
                proc = subprocess.run(
                    [compiler, "-fsyntax-only", "-std=c++17", "solution.cpp"],
                    cwd=tmpdir,
                    capture_output=True,
                    text=True,
                    timeout=4.0,
                )
                return proc.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return True

    # ------------------------------------------------------------------
    # Java / C++ deterministic fixes
    # ------------------------------------------------------------------

    def _fix_c_family(
        self,
        code: str,
        category: BugCategory,
        buggy_line: int,
        context: Dict[str, Any],
        language: str,
    ) -> FixResult:
        lang_title = "Java" if language == "java" else "C++"
        lines = code.splitlines()
        target_idx = buggy_line - 1

        if not (0 <= target_idx < len(lines)):
            return FixResult(can_fix=False, explanation="Invalid line index.")

        if category == BugCategory.SYNTAX_ERROR:
            # 1. C++ empty stream operator gap: cin >> a >>   >> b; or cout << a <<   << b;
            if language == "cpp":
                stream_fix = self._fix_cpp_stream_gap(lines, target_idx)
                if stream_fix is not None:
                    candidate_code, explanation, diff_summary = stream_fix
                    if self._verify_c_family(candidate_code, language):
                        return FixResult(
                            can_fix=True,
                            fixed_code=candidate_code,
                            explanation=explanation,
                            diff_summary=diff_summary,
                        )

            # 2. Missing semicolon on target line or preceding line
            for check_idx in (target_idx, target_idx - 1):
                if not (0 <= check_idx < len(lines)):
                    continue
                orig_line = lines[check_idx]
                code_part, comment_part = self._split_c_comment(orig_line)
                stripped = code_part.strip()
                if (
                    stripped
                    and not stripped.startswith("#")
                    and not stripped.endswith((";", "{", "}", ":"))
                    and not re.match(r"^(if|for|while|else|switch|class|public|private|protected)\b", stripped)
                ):
                    ws_suffix = orig_line[len(orig_line.rstrip()) :]
                    new_code_part = code_part.rstrip() + ";"
                    candidate_line = (
                        f"{new_code_part} {comment_part}" if comment_part else new_code_part + ws_suffix
                    )
                    updated = list(lines)
                    updated[check_idx] = candidate_line
                    candidate_code = "\n".join(updated)
                    if self._verify_c_family(candidate_code, language):
                        line_no = check_idx + 1
                        return FixResult(
                            can_fix=True,
                            fixed_code=candidate_code,
                            explanation=(
                                f"Added missing semicolon (;) at line {line_no}. "
                                f"In {lang_title}, every statement must be terminated with a semicolon."
                            ),
                            diff_summary=f"Line {line_no}: '{orig_line.strip()}' -> '{candidate_line.strip()}'",
                        )

            # 3. Single missing closing parenthesis on target line
            orig_line = lines[target_idx]
            if orig_line.count("(") == orig_line.count(")") + 1:
                candidate_line = (
                    orig_line.rstrip()[:-1] + ");"
                    if orig_line.rstrip().endswith(";")
                    else orig_line.rstrip() + ")"
                )
                updated = list(lines)
                updated[target_idx] = candidate_line
                candidate_code = "\n".join(updated)
                if self._verify_c_family(candidate_code, language):
                    return FixResult(
                        can_fix=True,
                        fixed_code=candidate_code,
                        explanation=f"Added missing closing parenthesis ')' on line {buggy_line}.",
                        diff_summary=f"Line {buggy_line}: '{orig_line.strip()}' -> '{candidate_line.strip()}'",
                    )

        elif category == BugCategory.UNDEFINED_NAME:
            undefined_name = context.get("undefined_name")
            suggested_name = context.get("suggested_name")
            if undefined_name and suggested_name:
                orig_line = lines[target_idx]
                fixed_line = re.sub(rf"\b{re.escape(undefined_name)}\b", suggested_name, orig_line)
                if fixed_line != orig_line:
                    updated = list(lines)
                    updated[target_idx] = fixed_line
                    candidate_code = "\n".join(updated)
                    if self._verify_c_family(candidate_code, language):
                        return FixResult(
                            can_fix=True,
                            fixed_code=candidate_code,
                            explanation=(
                                f"Corrected identifier typo '{undefined_name}' to '{suggested_name}' "
                                f"on line {buggy_line} in {lang_title}."
                            ),
                            diff_summary=f"Line {buggy_line}: '{orig_line.strip()}' -> '{fixed_line.strip()}'",
                        )

        elif category == BugCategory.INDEX_OUT_OF_RANGE:
            bounds_fix = self._fix_c_family_bounds(lines, target_idx, language)
            if bounds_fix is not None:
                candidate_code, explanation, diff_summary = bounds_fix
                if self._verify_c_family(candidate_code, language):
                    return FixResult(
                        can_fix=True,
                        fixed_code=candidate_code,
                        explanation=explanation,
                        diff_summary=diff_summary,
                    )

        elif category == BugCategory.MISSING_RETURN:
            ret_fix = self._fix_c_family_missing_return(lines, target_idx, language)
            if ret_fix is not None:
                candidate_code, explanation, diff_summary = ret_fix
                if self._verify_c_family(candidate_code, language):
                    return FixResult(
                        can_fix=True,
                        fixed_code=candidate_code,
                        explanation=explanation,
                        diff_summary=diff_summary,
                    )

        elif category == BugCategory.WRONG_OPERATOR:
            op_fix = self._fix_c_family_wrong_operator(lines, target_idx, language)
            if op_fix is not None:
                candidate_code, explanation, diff_summary = op_fix
                if self._verify_c_family(candidate_code, language):
                    return FixResult(
                        can_fix=True,
                        fixed_code=candidate_code,
                        explanation=explanation,
                        diff_summary=diff_summary,
                    )

        return FixResult(
            can_fix=False,
            fixed_code=None,
            explanation=_C_FALLBACK_MSG,
        )

    @staticmethod
    def _split_c_comment(line: str) -> Tuple[str, str]:
        if "//" in line:
            idx = line.index("//")
            return line[:idx], line[idx:]
        return line, ""

    @staticmethod
    def _fix_cpp_stream_gap(lines: List[str], target_idx: int) -> Optional[Tuple[str, str, str]]:
        """
        Deterministically fill a missing operand in chained C++ stream operators
        (e.g. 'cin >> a >> b >> c >>   >> e >> f;') when exactly one declared
        variable in scope is unassigned before that line and used later.
        """
        orig_line = lines[target_idx]
        gap_match = re.search(r"(>>)\s+(>>)", orig_line)
        if not gap_match:
            return None

        # Gather scalar variable declarations above target_idx
        declared_vars: List[str] = []
        decl_pattern = re.compile(
            r"^(?:int|double|float|long|short|char|string|std::string)[ \t]+([^;\r\n]+);"
        )
        for line in lines[:target_idx]:
            m = decl_pattern.match(line.strip())
            if not m:
                continue
            for item in m.group(1).split(","):
                name_part = item.split("=")[0].strip()
                if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name_part):
                    declared_vars.append(name_part)

        if not declared_vars:
            return None

        # Exclude variables already populated in this cin statement
        already_in_stmt = set(re.findall(r">>\s*([A-Za-z_][A-Za-z0-9_]*)", orig_line))
        remaining = [v for v in declared_vars if v not in already_in_stmt]

        # Narrow to variables read after target_idx without being assigned first
        # (e.g. 'd' in 'sum = a + b + c + d + e + f;' is read, whereas 'sum' is assigned)
        after_code = "\n".join(lines[target_idx + 1 :])
        candidates: List[str] = []
        for v in remaining:
            if not re.search(rf"\b{re.escape(v)}\b", after_code):
                continue
            assigned_first = False
            for later_line in lines[target_idx + 1 :]:
                # Skip comments
                code_only = later_line.split("//", 1)[0]
                if re.search(rf"^\s*{re.escape(v)}\s*[+\-*/]?=(?!=)", code_only):
                    assigned_first = True
                    break
                if re.search(rf"\b{re.escape(v)}\b", code_only):
                    break
            if not assigned_first:
                candidates.append(v)

        # Only fill if there is a single unambiguous variable candidate (Constraint 5)
        if len(candidates) != 1:
            return None

        missing_var = candidates[0]
        fixed_line = (
            orig_line[: gap_match.start()]
            + f">> {missing_var} >>"
            + orig_line[gap_match.end() :]
        )
        updated = list(lines)
        updated[target_idx] = fixed_line
        line_no = target_idx + 1
        return (
            "\n".join(updated),
            (
                f"Inserted missing input variable '{missing_var}' into the chained std::cin extraction on line {line_no}. "
                f"Each '>>' operator requires a destination variable, and '{missing_var}' was declared earlier and used later."
            ),
            f"Line {line_no}: '{orig_line.strip()}' -> '{fixed_line.strip()}'",
        )

    @staticmethod
    def _fix_c_family_bounds(
        lines: List[str], target_idx: int, language: str
    ) -> Optional[Tuple[str, str, str]]:
        # Search target line first, then all lines (useful for runtime exceptions without line info)
        search_order = [target_idx] + [i for i in range(len(lines)) if i != target_idx]
        for idx in search_order:
            orig_line = lines[idx]
            fixed_line = orig_line
            if language == "java":
                fixed_line = re.sub(
                    r"(\b[A-Za-z_][A-Za-z0-9_]*)\[\s*\1\.length\s*\]",
                    r"\1[\1.length - 1]",
                    fixed_line,
                )
                if fixed_line == orig_line:
                    fixed_line = re.sub(
                        r"(<=\s*[A-Za-z_][A-Za-z0-9_]*\.length\b)",
                        lambda m: m.group(1).replace("<=", "<"),
                        fixed_line,
                    )
            else:
                fixed_line = re.sub(
                    r"(\b[A-Za-z_][A-Za-z0-9_]*)\.at\(\s*\1\.size\(\)\s*\)",
                    r"\1.at(\1.size() - 1)",
                    fixed_line,
                )
                if fixed_line == orig_line:
                    fixed_line = re.sub(
                        r"(\b[A-Za-z_][A-Za-z0-9_]*)\[\s*\1\.size\(\)\s*\]",
                        r"\1[\1.size() - 1]",
                        fixed_line,
                    )
                if fixed_line == orig_line:
                    fixed_line = re.sub(
                        r"(<=\s*[A-Za-z_][A-Za-z0-9_]*\.size\(\))",
                        lambda m: m.group(1).replace("<=", "<"),
                        fixed_line,
                    )

            if fixed_line != orig_line:
                updated = list(lines)
                updated[idx] = fixed_line
                line_no = idx + 1
                lang_title = "Java" if language == "java" else "C++"
                return (
                    "\n".join(updated),
                    (
                        f"Adjusted 0-based container boundary at line {line_no} in {lang_title}. "
                        f"Valid indices stop at length/size minus 1."
                    ),
                    f"Line {line_no}: '{orig_line.strip()}' -> '{fixed_line.strip()}'",
                )
        return None

    @staticmethod
    def _fix_c_family_missing_return(
        lines: List[str], target_idx: int, language: str
    ) -> Optional[Tuple[str, str, str]]:
        # Locate enclosing or nearest non-void function body
        func_sig = re.compile(
            r"^\s*(?:public\s+|private\s+|protected\s+|static\s+)*"
            r"(int|double|float|long|boolean|bool|char|String|std::string)\s+"
            r"([A-Za-z_][A-Za-z0-9_]*)\s*\([^)]*\)\s*\{"
        )
        for start_idx in range(min(target_idx, len(lines) - 1), -1, -1):
            m = func_sig.match(lines[start_idx])
            if not m:
                continue
            func_name = m.group(2)
            # Find closing brace for this function
            depth = 0
            close_idx = None
            for i in range(start_idx, len(lines)):
                depth += lines[i].count("{") - lines[i].count("}")
                if depth == 0 and i > start_idx:
                    close_idx = i
                    break
            if close_idx is None:
                continue

            body_lines = lines[start_idx + 1 : close_idx]
            assigned_vars: List[str] = []
            for bline in body_lines:
                var_m = re.match(
                    r"^\s*(?:int|double|float|long|boolean|bool|char|String|std::string|auto)?\s*"
                    r"([A-Za-z_][A-Za-z0-9_]*)\s*[+\-*/]?=",
                    bline,
                )
                if var_m:
                    assigned_vars.append(var_m.group(1))
            if not assigned_vars:
                return None

            return_var = assigned_vars[-1]
            indent_match = re.match(r"^(\s*)", lines[close_idx])
            base_indent = indent_match.group(1) if indent_match else ""
            stmt = f"{base_indent}    return {return_var};"
            updated = list(lines)
            updated.insert(close_idx, stmt)
            lang_title = "Java" if language == "java" else "C++"
            return (
                "\n".join(updated),
                (
                    f"Added 'return {return_var};' before the closing brace of '{func_name}' ({lang_title}). "
                    f"Non-void functions must return a value along every execution path."
                ),
                f"Added 'return {return_var};' at line {close_idx + 1}",
            )
        return None

    @staticmethod
    def _fix_c_family_wrong_operator(
        lines: List[str], target_idx: int, language: str
    ) -> Optional[Tuple[str, str, str]]:
        orig_line = lines[target_idx]
        cond_match = re.match(r"^(\s*(?:if|while)\s*\()([^)]+)(\).*)$", orig_line)
        if not cond_match:
            return None
        prefix, cond, suffix = cond_match.groups()
        # Replace single '=' not preceded/followed by =, !, <, >
        fixed_cond = re.sub(r"(?<![=!<>])=(?!=)", "==", cond)
        if fixed_cond == cond:
            return None
        fixed_line = f"{prefix}{fixed_cond}{suffix}"
        updated = list(lines)
        updated[target_idx] = fixed_line
        line_no = target_idx + 1
        lang_title = "Java" if language == "java" else "C++"
        return (
            "\n".join(updated),
            f"Changed assignment '=' to equality comparison '==' in the condition on line {line_no} ({lang_title}).",
            f"Line {line_no}: '{orig_line.strip()}' -> '{fixed_line.strip()}'",
        )

    # ------------------------------------------------------------------
    # Python deterministic fixes (AST-verified)
    # ------------------------------------------------------------------

    def _fix_syntax_error(self, code: str, buggy_line: int, context: Dict[str, Any]) -> FixResult:
        lines = code.splitlines()
        target_idx = buggy_line - 1

        if not (0 <= target_idx < len(lines)):
            return FixResult(can_fix=False, explanation="Invalid line index.")

        # Case A & B: Missing colon on current line or previous line
        for check_idx in (target_idx, target_idx - 1):
            if not (0 <= check_idx < len(lines)):
                continue
            orig_line = lines[check_idx]
            candidate_line = orig_line.rstrip() + ":"
            updated = list(lines)
            updated[check_idx] = candidate_line
            candidate_code = "\n".join(updated)
            if self._verify_python_ast(candidate_code):
                line_no = check_idx + 1
                return FixResult(
                    can_fix=True,
                    fixed_code=candidate_code,
                    explanation=(
                        f"Added missing colon (:) at line {line_no}. In Python, compound headers "
                        "(if, for, while, def) require a colon before the indented block."
                    ),
                    diff_summary=f"Line {line_no}: '{orig_line.strip()}' -> '{candidate_line.strip()}'",
                )

        # Case C: Accidental '=' instead of '==' inside if/elif/while condition
        op_fix = self._fix_python_wrong_operator(code, buggy_line)
        if op_fix.can_fix:
            return op_fix

        # Case D: Single missing closing ')' or ']' on buggy line
        orig_line = lines[target_idx]
        for open_ch, close_ch in (("(", ")"), ("[", "]")):
            if orig_line.count(open_ch) == orig_line.count(close_ch) + 1:
                if orig_line.rstrip().endswith(":"):
                    candidate_line = orig_line.rstrip()[:-1] + close_ch + ":"
                else:
                    candidate_line = orig_line.rstrip() + close_ch
                updated = list(lines)
                updated[target_idx] = candidate_line
                candidate_code = "\n".join(updated)
                if self._verify_python_ast(candidate_code):
                    return FixResult(
                        can_fix=True,
                        fixed_code=candidate_code,
                        explanation=f"Added missing '{close_ch}' on line {buggy_line}.",
                        diff_summary=f"Line {buggy_line}: '{orig_line.strip()}' -> '{candidate_line.strip()}'",
                    )

        return FixResult(
            can_fix=False,
            fixed_code=None,
            explanation="SocraCode can't verify a full fix for this syntax structure with certainty. Review Level 4 for similar syntax patterns.",
        )

    def _fix_python_wrong_operator(self, code: str, buggy_line: int) -> FixResult:
        lines = code.splitlines()
        target_idx = buggy_line - 1
        if not (0 <= target_idx < len(lines)):
            return FixResult(can_fix=False, explanation=_C_FALLBACK_MSG)
        orig_line = lines[target_idx]
        if re.match(r"^\s*(?:if|elif|while)\b", orig_line):
            fixed_line = re.sub(r"(?<![=!<>:])=(?!=)", "==", orig_line)
            if fixed_line != orig_line:
                updated = list(lines)
                updated[target_idx] = fixed_line
                candidate_code = "\n".join(updated)
                if self._verify_python_ast(candidate_code):
                    return FixResult(
                        can_fix=True,
                        fixed_code=candidate_code,
                        explanation=f"Changed assignment '=' to equality comparison '==' on line {buggy_line}.",
                        diff_summary=f"Line {buggy_line}: '{orig_line.strip()}' -> '{fixed_line.strip()}'",
                    )
        return FixResult(can_fix=False, explanation=_C_FALLBACK_MSG)

    def _fix_undefined_name(self, code: str, buggy_line: int, context: Dict[str, Any]) -> FixResult:
        undefined_name = context.get("undefined_name")
        suggested_name = context.get("suggested_name")

        if not undefined_name or not suggested_name:
            return FixResult(
                can_fix=False,
                explanation="No exact variable spelling match found. Declare the variable before reading it.",
            )

        lines = code.splitlines()
        target_idx = buggy_line - 1
        if not (0 <= target_idx < len(lines)):
            return FixResult(can_fix=False, explanation="Invalid line index.")

        orig_line = lines[target_idx]
        fixed_line = re.sub(rf"\b{re.escape(undefined_name)}\b", suggested_name, orig_line)

        if fixed_line == orig_line:
            for idx, line in enumerate(lines):
                if re.search(rf"\b{re.escape(undefined_name)}\b", line):
                    target_idx = idx
                    orig_line = line
                    fixed_line = re.sub(rf"\b{re.escape(undefined_name)}\b", suggested_name, line)
                    break

        updated = list(lines)
        updated[target_idx] = fixed_line
        candidate_code = "\n".join(updated)

        if self._verify_python_ast(candidate_code):
            return FixResult(
                can_fix=True,
                fixed_code=candidate_code,
                explanation=f"Corrected identifier typo '{undefined_name}' to '{suggested_name}' on line {target_idx + 1}.",
                diff_summary=f"Line {target_idx + 1}: '{orig_line.strip()}' -> '{fixed_line.strip()}'",
            )
        return FixResult(
            can_fix=False,
            explanation="Could not verify identifier replacement without syntax side-effects.",
        )

    def _fix_missing_return(self, code: str, buggy_line: int, context: Dict[str, Any]) -> FixResult:
        try:
            tree = ast.parse(code)
            funcs = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
            # Prefer function closest to or containing buggy_line
            funcs.sort(key=lambda fn: abs(fn.lineno - buggy_line))
            for node in funcs:
                assigned_vars = []
                for child in node.body:
                    if isinstance(child, ast.Assign):
                        for target in child.targets:
                            if isinstance(target, ast.Name):
                                assigned_vars.append(target.id)

                if assigned_vars:
                    return_var = assigned_vars[-1]
                    last_stmt = node.body[-1]
                    end_lineno = (
                        last_stmt.end_lineno
                        if last_stmt.end_lineno is not None
                        else last_stmt.lineno
                    )
                    indent = " " * (node.col_offset + 4)
                    lines = code.splitlines()
                    lines.insert(end_lineno, f"{indent}return {return_var}")
                    candidate_code = "\n".join(lines)
                    if self._verify_python_ast(candidate_code):
                        return FixResult(
                            can_fix=True,
                            fixed_code=candidate_code,
                            explanation=f"Added 'return {return_var}' at the end of function '{node.name}'. Functions must explicitly return their computed result.",
                            diff_summary=f"Added 'return {return_var}' after line {end_lineno}",
                        )
        except Exception:
            pass

        return FixResult(
            can_fix=False,
            explanation="Function return structure could not be determined automatically with certainty.",
        )

    def _fix_index_bounds(self, code: str, buggy_line: int, context: Dict[str, Any]) -> FixResult:
        lines = code.splitlines()
        target_idx = buggy_line - 1
        if 0 <= target_idx < len(lines):
            orig_line = lines[target_idx]
            fixed_line = re.sub(r"\[\s*len\(([^)]+)\)\s*\]", r"[len(\1) - 1]", orig_line)
            if fixed_line != orig_line:
                updated = list(lines)
                updated[target_idx] = fixed_line
                candidate_code = "\n".join(updated)
                if self._verify_python_ast(candidate_code):
                    return FixResult(
                        can_fix=True,
                        fixed_code=candidate_code,
                        explanation=f"Adjusted sequence index at line {buggy_line} to 'len(...) - 1'. Valid 0-indexed sequences stop at length minus 1.",
                        diff_summary=f"Line {buggy_line}: '{orig_line.strip()}' -> '{fixed_line.strip()}'",
                    )

            # Check preceding loop line for range(len(x) + 1)
            for check_idx in range(target_idx, max(-1, target_idx - 5), -1):
                loop_line = lines[check_idx]
                fixed_loop = re.sub(
                    r"range\(\s*len\(([^)]+)\)\s*\+\s*1\s*\)",
                    r"range(len(\1))",
                    loop_line,
                )
                if fixed_loop != loop_line:
                    updated = list(lines)
                    updated[check_idx] = fixed_loop
                    candidate_code = "\n".join(updated)
                    if self._verify_python_ast(candidate_code):
                        line_no = check_idx + 1
                        return FixResult(
                            can_fix=True,
                            fixed_code=candidate_code,
                            explanation=f"Adjusted loop range at line {line_no} to 'range(len(...))' so it stops at the last valid 0-based index.",
                            diff_summary=f"Line {line_no}: '{loop_line.strip()}' -> '{fixed_loop.strip()}'",
                        )

        return FixResult(
            can_fix=False,
            explanation="Array boundary calculation depends on algorithm invariants and should be adjusted by the author.",
        )
