"""
Code-Aware Hint Context Analyzer.
Inspects the student's actual source code and compiler/AST diagnostic to derive
fine-grained bug sub-types, statement roles, and exact focus lines so Levels 1-5
adapt directly to the code running in the editor (without external APIs or code leaks).
"""

import re
from dataclasses import dataclass
from typing import Dict, Optional

from app.categories import BugCategory


@dataclass(frozen=True)
class CodeContext:
    sub_bug: str
    statement_role: str
    focus_line: int
    column_number: Optional[int]
    previous_line_note: Optional[str]


def _classify_statement_role(line: str, language: str) -> str:
    stripped = line.strip()
    if not stripped:
        return "statement"

    lang = language.lower().strip()
    if lang == "cpp":
        if "cin" in stripped and ">>" in stripped:
            return "input stream statement"
        if "cout" in stripped and "<<" in stripped:
            return "output statement"
        if re.match(r"^(?:int|double|float|long|short|char|bool|string|std::string|auto)\b", stripped):
            return "variable declaration"
    elif lang == "java":
        if "System.out.print" in stripped:
            return "output statement"
        if re.match(r"^(?:public|private|protected|static|final|\s)*(?:int|double|float|long|boolean|char|String)\b", stripped):
            return "variable or method declaration"

    if stripped.startswith(("if ", "if(", "elif ", "else")):
        return "conditional header"
    if stripped.startswith(("for ", "for(", "while ", "while(")):
        return "loop header"
    if stripped.startswith("def "):
        return "function definition"
    if stripped.startswith("class "):
        return "class definition"
    if stripped.startswith("return "):
        return "return statement"
    if "[" in stripped and "]" in stripped:
        return "array or sequence access"
    if "=" in stripped and not stripped.startswith(("==", "!=")):
        return "assignment statement"
    if "(" in stripped and ")" in stripped:
        return "function or method call"
    return "statement"


def _find_prev_nonempty_line(lines: list[str], current_line_1based: int) -> Optional[int]:
    idx = current_line_1based - 2
    while idx >= 0:
        if lines[idx].strip() and not lines[idx].strip().startswith(("#", "//")):
            return idx + 1
        idx -= 1
    return None


def analyze_code_context(
    language: str,
    code: str,
    category: BugCategory,
    buggy_line: int,
    error_type: str,
    error_message: str,
    column_number: Optional[int] = None,
    rule_context: Optional[Dict[str, object]] = None,
) -> CodeContext:
    """Analyze the student's actual code line and diagnostic to produce a CodeContext."""
    lines = code.splitlines()
    lang = language.lower().strip()
    msg_lower = error_message.lower()
    err_lower = error_type.lower()

    safe_line = max(1, min(buggy_line, len(lines))) if lines else max(1, buggy_line)
    current_text = lines[safe_line - 1] if lines and 0 < safe_line <= len(lines) else ""
    stripped = current_text.strip()
    prev_line_no = _find_prev_nonempty_line(lines, safe_line)
    prev_text = lines[prev_line_no - 1].strip() if prev_line_no else ""

    focus_line = safe_line
    previous_line_note: Optional[str] = None
    sub_bug = category.value

    if category == BugCategory.SYNTAX_ERROR:
        if re.search(r">>\s*>>|<<\s*<<", stripped):
            sub_bug = "stream_gap"
        elif "expected ';'" in msg_lower or "';' expected" in msg_lower or "; expected" in msg_lower:
            sub_bug = "missing_semicolon"
            # Compilers frequently report missing ';' on the following line
            if (
                prev_line_no
                and prev_text
                and not prev_text.endswith((";", "{", "}", ":"))
                and not prev_text.startswith(("#include", "for", "while", "if", "else"))
            ):
                focus_line = prev_line_no
                previous_line_note = (
                    f"The compiler flagged line {safe_line}, which often happens because line {prev_line_no} ended without its terminator."
                )
        elif "expected ':'" in msg_lower or (lang == "python" and stripped.startswith(("if ", "elif ", "else", "for ", "while ", "def ", "class ")) and not stripped.endswith(":")):
            sub_bug = "missing_colon"
        elif "expected '}'" in msg_lower or "'}' expected" in msg_lower or code.count("{") != code.count("}"):
            sub_bug = "unmatched_brace"
        elif "expected ')'" in msg_lower or "')' expected" in msg_lower or code.count("(") != code.count(")"):
            sub_bug = "unmatched_paren"
        elif "indentation" in err_lower or "indent" in msg_lower:
            sub_bug = "indentation_error"
    elif category == BugCategory.UNDEFINED_NAME:
        if rule_context and rule_context.get("suggested_name"):
            sub_bug = "typo_variable"
        else:
            sub_bug = "undefined_symbol"
    elif category == BugCategory.INDEX_OUT_OF_RANGE:
        if re.search(r"\b(?:for|while)\b.*(?:<=|len\([^)]*\)\s*\+\s*1)", stripped):
            sub_bug = "off_by_one_loop"
        else:
            sub_bug = "index_bounds"
    elif category == BugCategory.WRONG_OPERATOR:
        if re.search(r"\b(?:if|elif|while)\b[^=]*=[^=]", stripped):
            sub_bug = "assignment_in_condition"
        elif "zerodivision" in err_lower or "division by zero" in msg_lower:
            sub_bug = "zero_division"
        else:
            sub_bug = "comparison_operator"
    elif category == BugCategory.MISSING_RETURN:
        sub_bug = "missing_return"
    elif category == BugCategory.LOOP_BOUNDARY:
        sub_bug = "infinite_loop"
    elif category == BugCategory.TYPE_ERROR:
        sub_bug = "type_mismatch"
    elif category == BugCategory.WRONG_VARIABLE:
        sub_bug = "wrong_variable"

    target_text = lines[focus_line - 1] if lines and 0 < focus_line <= len(lines) else current_text
    statement_role = _classify_statement_role(target_text, lang)

    return CodeContext(
        sub_bug=sub_bug,
        statement_role=statement_role,
        focus_line=focus_line,
        column_number=column_number,
        previous_line_note=previous_line_note,
    )


def format_code_aware_addon(
    level: int,
    ctx: CodeContext,
    language: str,
    error_type: str,
    undefined_name: Optional[str] = None,
) -> str:
    """Build a concise, non-leaking code-specific note for Levels 1-3."""
    lang_label = "C++" if language.lower() == "cpp" else language.capitalize()
    role = ctx.statement_role

    if level == 1:
        sub_prompts = {
            "stream_gap": f"On your {role}, check whether every chained stream operator actually has a variable or value between the operators.",
            "missing_semicolon": f"Check the end of your {role}—does {lang_label} know clearly where that instruction finishes before the next line starts?",
            "missing_colon": f"Check the end of your {role}—does Python have the marker it expects before the indented block begins?",
            "unmatched_brace": f"Count each opening and closing block brace in your {lang_label} file around your {role}.",
            "unmatched_paren": f"Pair up each opening and closing parenthesis inside your {role} from left to right.",
            "indentation_error": f"Check the leading spaces on your {role} compared to the surrounding block lines.",
            "typo_variable": f"In your {role}, compare every identifier letter-by-letter against the names you declared earlier.",
            "off_by_one_loop": f"Trace the final iteration of your {role}: does the loop stop before stepping past the last valid element?",
            "assignment_in_condition": f"In your {role}, are you comparing two values or accidentally storing a value inside the check?",
            "zero_division": f"In your {role}, could the denominator evaluate to zero for any input?",
        }
        specific = sub_prompts.get(
            ctx.sub_bug,
            f"Focus on your {role} and trace what {lang_label} expects at that exact step.",
        )
        return f"\n\nCode-specific check ({role}):\n- {specific}"

    if level == 2:
        sub_label = ctx.sub_bug.replace("_", " ")
        note = f"\n\nDetected in your {lang_label} code: {sub_label} inside a {role}."
        if error_type:
            note += f"\nDetected Error Signal: {error_type}"
        return note

    # level == 3
    lines = [
        f"\n\nFocused area from your code: line {ctx.focus_line} ({role})."
    ]
    if ctx.previous_line_note:
        lines.append(ctx.previous_line_note)
    if ctx.column_number:
        lines.append(f"Exact Column Hint: inspect near column {ctx.column_number}.")
    if ctx.sub_bug in ("typo_variable", "undefined_symbol") and undefined_name and undefined_name != "variable":
        lines.append(f"Unrecognized identifier reported here: '{undefined_name}'.")
    return "\n".join(lines)
