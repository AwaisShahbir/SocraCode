"""
Finds slips that can be seen in the program itself: a value that is calculated but never kept, a `;` that
ends a loop too early, a list that nothing is ever put into, and similar.

candidates.py lists hundreds of possible changes and needs our trained model to judge them. A slip needs no
such judgement: the code shows it. There are two groups:
- SURE: wrong whatever the program should print. Reported even when it does not explain the whole result.
- the others can be meant that way, so they are only reported when the correction prints the expected output.
"""

import ast
import re
from typing import Any, Dict, Iterator, List, Optional

from app.diagnosis.c_family_detector import IDENT, _enclosing_function, block_end, clean_lines
from app.diagnosis.models import Diagnosis, Failure
from app.diagnosis.python_detector import ProgramView, returns_value, text

SURE = {"value_not_stored", "result_ignored", "stray_semicolon", "never_filled"}
LOOPS = (ast.For, ast.While)
# Functions that read a list and leave it as it is
READERS = {"len", "sum", "max", "min", "print", "sorted", "list", "set", "tuple", "str", "enumerate", "any", "all", "reversed"}
PYTHON_TEXT = {"upper", "lower", "strip", "lstrip", "rstrip", "replace", "title", "capitalize"}
JAVA_TEXT = "trim|strip|toUpperCase|toLowerCase|replace|replaceAll|concat|substring|repeat"
NUMBER = r"(?:int|long|double|float)"


def find_slips(language: str, code: str) -> List[Diagnosis]:
    """All slips of a program that runs, the sure ones first, then from top to bottom."""
    if language == "python":
        try:
            found = list(_python_slips(ProgramView(code)))
        except (SyntaxError, ValueError):
            return []
    else:
        found = list(_c_family_slips(clean_lines(code), language))
    return sorted(found, key=lambda d: (d.mistake not in SURE, d.line))


# ---------------------------------------------------------------- Python

def _python_slips(view: ProgramView) -> Iterator[Diagnosis]:
    functions = view.functions()
    for node in ast.walk(view.tree):
        if isinstance(node, ast.Expr) and node.lineno == node.end_lineno:
            yield from _unkept_value(view, node, functions)
        elif isinstance(node, ast.Assign):
            unfilled = _unfilled_python(view, node)
            if unfilled:
                yield unfilled
        elif isinstance(node, ast.If):
            yield from _extreme_python(view, node)


def _unkept_value(view: ProgramView, node: ast.Expr, functions: Dict[str, ast.FunctionDef]) -> Iterator[Diagnosis]:
    """A line that only calculates: `total + n`, `total == total + n`, `sorted(xs)`, `name.upper()`."""
    value, source = node.value, ast.get_source_segment(view.code, node) or text(node)
    facts = {"expression": source, "new_value": source}
    if isinstance(value, ast.BinOp) and isinstance(value.left, ast.Name):
        yield Diagnosis("value_not_stored", node.lineno, {**facts, "var": value.left.id})
    elif isinstance(value, ast.Compare) and isinstance(value.left, ast.Name) and isinstance(value.ops[0], ast.Eq) and len(value.ops) == 1:
        new = ast.get_source_segment(view.code, value.comparators[0])
        yield Diagnosis("value_not_stored", node.lineno, {**facts, "var": value.left.id, "new_value": new})
    elif isinstance(value, ast.Call):
        given = [a.id for a in value.args if isinstance(a, ast.Name)]
        if isinstance(value.func, ast.Attribute) and value.func.attr in PYTHON_TEXT and isinstance(value.func.value, ast.Name):
            yield Diagnosis("result_ignored", node.lineno, {**facts, "var": value.func.value.id})
        elif isinstance(value.func, ast.Name) and value.func.id == "sorted" and given:
            yield Diagnosis("value_not_stored", node.lineno, {**facts, "var": given[0]})
        elif isinstance(value.func, ast.Name) and value.func.id in functions and returns_value(functions[value.func.id]):
            for name in given:  # the function may also be called for what it prints, so this one is not sure
                yield Diagnosis("unused_answer", node.lineno, {**facts, "var": name, "func": value.func.id})


def _unfilled_python(view: ProgramView, start: ast.Assign, used_line: Optional[int] = None) -> Optional[Diagnosis]:
    """`evens = []`, then a loop, and nothing ever goes into `evens`."""
    empty = text(start.value) in ("[]", "{}", "list()", "dict()", "set()")
    if not empty or len(start.targets) != 1 or not isinstance(start.targets[0], ast.Name):
        return None
    name, scope = start.targets[0].id, view.function_at(start.lineno) or view.tree
    if view.enclosing(start, LOOPS):
        return None
    last = 0
    for node in ast.walk(scope):
        if not (isinstance(node, ast.Name) and node.id == name) or node is start.targets[0]:
            continue
        parent = view.parent.get(node)
        reads = (
            isinstance(parent, ast.Subscript) and parent.value is node and isinstance(parent.ctx, ast.Load)
            or isinstance(parent, ast.Call) and node in parent.args and text(parent.func) in READERS
            or isinstance(parent, (ast.Return, ast.For, ast.If, ast.While, ast.Compare)) and isinstance(node.ctx, ast.Load)
        )
        if not reads:
            return None  # filled, copied or handed to other code
        last = max(last, node.lineno)
    used = used_line or last
    loops = [n for n in ast.walk(scope) if isinstance(n, LOOPS) and start.lineno < n.lineno < used and text(getattr(n, "iter", n)) != name]
    if not loops:
        return None
    facts: Dict[str, Any] = {"coll": name, "start_line": start.lineno, "used_line": used, "loop_line": min(n.lineno for n in loops)}
    # A line that only names the item shows where it should have been added
    alone = [n for loop in loops for n in ast.walk(loop) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Name)]
    if len(alone) == 1 and text(start.value) in ("[]", "list()"):
        facts.update(item_line=alone[0].lineno, item=text(alone[0].value))
    return Diagnosis("never_filled", used, facts)


def _extreme_python(view: ProgramView, node: ast.If) -> Iterator[Diagnosis]:
    """`best = 0`, then `if n > best: best = n`: wrong when every value is below 0 (or, for the smallest, above)."""
    test, loops = node.test, [n for n in view.enclosing(node, ast.For)]
    if not loops or not isinstance(test, ast.Compare) or len(test.ops) != 1 or not isinstance(test.ops[0], (ast.Lt, ast.Gt, ast.LtE, ast.GtE)):
        return
    for best, value in ((test.left, test.comparators[0]), (test.comparators[0], test.left)):
        kept = [s for s in node.body if isinstance(s, ast.Assign) and text(s.targets[0]) == text(best) and text(s.value) == text(value)]
        starts = [a for a in view.assignments(text(best)) if isinstance(a.value, ast.Constant) and a.lineno < loops[0].lineno and a.lineno == a.end_lineno]
        coll = text(loops[0].iter) if text(loops[0].target) == text(value) else text(value.value) if isinstance(value, ast.Subscript) else ""
        if kept and len(starts) == 1 and re.fullmatch(IDENT, coll):
            row = view.lines[starts[0].lineno - 1]
            yield Diagnosis("extreme_start", starts[0].lineno, {
                "var": text(best), "start": text(starts[0].value), "loop_line": loops[0].lineno,
                "new_row": f"{row[: len(row) - len(row.lstrip())]}{text(best)} = {coll}[0]",
            })


# ---------------------------------------------------------------- Java and C++

def _c_family_slips(lines: List[str], language: str) -> Iterator[Diagnosis]:
    for n, row in enumerate(lines, 1):
        stray = _stray_semicolon(lines, n)
        if stray:
            yield stray
        if language == "java":
            m = re.fullmatch(rf"\s*(({IDENT})\.(?:{JAVA_TEXT})\(.*\));\s*", row)
            if m and any(re.search(rf"\bString\s+{m.group(2)}\b", above) for above in lines[: n - 1]):
                yield Diagnosis("result_ignored", n, {"expression": m.group(1), "new_value": m.group(1), "var": m.group(2)})
        unkept = _unkept_c_family(lines, n)
        if unkept:
            yield unkept
        unfilled = _unfilled_c_family(lines, n)
        if unfilled:
            yield unfilled
        if re.match(r"\s*switch\s*\(", row):
            yield from _missing_break(lines, n)
        yield from _extreme_c_family(lines, n)


def _next_code_row(lines: List[str], n: int) -> int:
    """1-based number of the next line that is not empty, or 0."""
    return next((i for i in range(n + 1, len(lines) + 1) if lines[i - 1].strip()), 0)


def _pad(row: str) -> int:
    return len(row) - len(row.lstrip())


def _stray_semicolon(lines: List[str], n: int) -> Optional[Diagnosis]:
    """`for (...);` or `if (...);` followed by a block: the block no longer belongs to it."""
    row = lines[n - 1]
    m = re.fullmatch(r"\s*(for|if|while)\s*(\(.*\))\s*;\s*", row)
    if not m or m.group(2).count("(") != m.group(2).count(")"):
        return None
    if m.group(1) == "while" and any(re.search(r"\bdo\b", above) for above in lines[:n]):
        return None  # the end of a do-while loop
    after = _next_code_row(lines, n)
    if not after or not (lines[after - 1].strip().startswith("{") or _pad(lines[after - 1]) > _pad(row)):
        return None
    counter = re.search(rf"\(\s*(?:{IDENT}\s+)?({IDENT})\s*=", m.group(2)) if m.group(1) == "for" else None
    return Diagnosis("stray_semicolon", n, {"header": m.group(1), "block_line": after, "counter": counter.group(1) if counter else None})


def _unkept_c_family(lines: List[str], n: int) -> Optional[Diagnosis]:
    """A statement that only calculates: `total + n;` or `total == total + n;`."""
    m = re.fullmatch(rf"\s*(({IDENT})\s*(==|[-+*/%])\s*([^-+=;][^=;]*));\s*", lines[n - 1])
    if not m or not any(re.search(rf"\b{NUMBER}\b[^;()]*\b{m.group(2)}\b", above) for above in lines[: n - 1]):
        return None
    new = m.group(4).strip() if m.group(3) == "==" else m.group(1).strip()
    return Diagnosis("value_not_stored", n, {"expression": m.group(1).strip(), "var": m.group(2), "new_value": new})


def _unfilled_c_family(lines: List[str], n: int, used_line: Optional[int] = None) -> Optional[Diagnosis]:
    """An empty ArrayList or vector, then a loop, and nothing is ever added."""
    m = re.fullmatch(rf"\s*(?:[\w.]*List<[^>]*>\s+({IDENT})\s*=\s*new\s+[\w.]+<[^>]*>\(\)|(?:std::)?vector<[^>]*>\s+({IDENT}))\s*;\s*", lines[n - 1])
    if not m:
        return None
    name = m.group(1) or m.group(2)
    _, first = _enclosing_function(lines, n)
    end, last = block_end(lines, first), 0
    reads = rf"\b{name}(?:\.(?:get|size|isEmpty|at|empty|front|back)\(|\s*\[[^\]]*\](?!\s*(?:=(?!=)|\+\+|--|[-+*/]=)))|\bprintln?\(\s*{name}\s*\)|\breturn\s+{name}\s*;|:\s*{name}\s*\)"
    for row_number in range(n + 1, end + 1):
        row = lines[row_number - 1]
        uses = len(re.findall(rf"\b{name}\b", row))
        if uses != len(re.findall(reads, row)):
            return None  # filled, copied or handed to other code
        last = row_number if uses else last
    used = used_line or last
    loops = [i for i in range(n + 1, used) if re.search(r"\b(?:for|while)\s*\(", lines[i - 1]) and not re.search(rf"\b{name}\b", lines[i - 1])]
    return Diagnosis("never_filled", used, {"coll": name, "start_line": n, "used_line": used, "loop_line": loops[0]}) if loops else None


def _missing_break(lines: List[str], start: int) -> Iterator[Diagnosis]:
    """Cases that do something and then run on into the next case."""
    end, depth, labels = block_end(lines, start), 0, []
    for n in range(start, end + 1):
        row = lines[n - 1]
        if depth == 1 and re.match(r"\s*(?:case\b.*?|default\s*):(?!:)", row):
            labels.append(n)
        depth += row.count("{") - row.count("}")
    ends = []
    for label, following in zip(labels, labels[1:]):
        last = next(i for i in range(following - 1, label - 1, -1) if lines[i - 1].strip())
        done = re.sub(r"^\s*(?:case\b.*?|default\s*):", "", lines[last - 1]).strip() if last == label else lines[last - 1].strip()
        if done and not lines[label - 1].rstrip().endswith("{") and not re.search(r"\b(?:break|return|continue|throw)\b[^;]*;\s*\}?$", done):
            ends.append((label, last))
    if ends:
        yield Diagnosis("missing_break", ends[0][0], {"case": lines[ends[0][0] - 1].split(":")[0].strip(), "switch_line": start, "ends": ends})


def _extreme_c_family(lines: List[str], n: int) -> Iterator[Diagnosis]:
    m = re.search(rf"\bif\s*\(\s*([\w.\[\]()]+?)\s*[<>]=?\s*([\w.\[\]()]+?)\s*\)\s*\{{?\s*$", lines[n - 1])
    after = _next_code_row(lines, n)
    if not m or not after:
        return
    for best, value in (m.groups(), m.groups()[::-1]):
        if not re.fullmatch(IDENT, best) or not re.fullmatch(rf"\s*{best}\s*=\s*{re.escape(value)}\s*;\s*", lines[after - 1]):
            continue
        starts = [i for i in range(1, n) if re.fullmatch(rf"\s*(?:{NUMBER}\s+)?{best}\s*=\s*-?\d+(?:\.\d+)?\s*;\s*", lines[i - 1])]
        loop = next((i for i in range(n - 1, 0, -1) if re.search(r"\bfor\s*\(", lines[i - 1])), 0)
        each = re.search(rf"\bfor\s*\([^;:]*\b{re.escape(value)}\s*:\s*({IDENT})\s*\)", lines[loop - 1]) if loop else None
        item = re.fullmatch(rf"({IDENT})(\[|\.get\(|\.at\()\s*{IDENT}\s*[\])]", value)
        source = each or item  # where the compared value comes from
        if not source or not loop or len(starts) != 1 or starts[0] > loop:
            continue
        coll = source.group(1)
        listed = any(re.search(rf"\bList<[^>]*>\s+{coll}\b|\bArrayList<[^>]*>\s+{coll}\b", row) for row in lines)
        first = f"{coll}.get(0)" if listed else f"{coll}[0]"
        row = lines[starts[0] - 1]
        yield Diagnosis("extreme_start", starts[0], {
            "var": best, "start": row.split("=")[1].split(";")[0].strip(), "loop_line": loop,
            "new_row": re.sub(r"=.*;", f"= {first};", row).rstrip(),
        })
        return


# ---------------------------------------------------------------- slips behind an error

def refine(f: Failure, found: Optional[Diagnosis]) -> Optional[Diagnosis]:
    """The error shows where a program stopped. Sometimes the program also shows why: then report that instead."""
    if f.language == "python":
        return _refine_python(f, found) or found
    lines = clean_lines(f.code)
    if found is None:
        # C++ can stop without any message, for example when it reads from a vector that is still empty
        crashed = f.language == "cpp" and "error:" not in f.error_text and not f.timed_out
        return next(filter(None, (_unfilled_c_family(lines, n) for n in range(1, len(lines) + 1))), None) if crashed else None
    if "not a statement" in f.error_text:
        return _unkept_c_family(lines, found.line) or found
    if found.mistake in ("empty_collection", "divide_by_zero"):
        row = lines[found.line - 1]
        empty = (_unfilled_c_family(lines, n, found.line) for n in range(1, found.line))
        return next((d for d in empty if d and re.search(rf"\b{d.facts['coll']}\b", row)), found)
    if found.mistake in ("never_defined", "misspelled_name", "name_in_other_block"):
        strays = (_stray_semicolon(lines, n) for n in range(1, found.line))
        return next((d for d in strays if d and d.facts["counter"] == found.facts.get("name")), found)
    if found.mistake == "loop_never_ends":
        return _conditional_step_c_family(lines, found) or found
    return found


def _refine_python(f: Failure, found: Optional[Diagnosis]) -> Optional[Diagnosis]:
    if found is None or found.mistake not in ("empty_collection", "divide_by_zero", "loop_never_ends"):
        return None
    view = ProgramView(f.code)
    if found.mistake == "loop_never_ends":
        return _conditional_step_python(view, found)
    used = {n.id for n in view.on_line(found.line, ast.Name)}
    for name in sorted(used):
        starts = view.assignments(name)
        empty = _unfilled_python(view, starts[0], found.line) if len(starts) == 1 else None
        if empty:
            return empty
    return None


def _conditional_step_python(view: ProgramView, found: Diagnosis) -> Optional[Diagnosis]:
    """`while i < 5: if ...: i += 1`: as soon as the condition is false, `i` stands still."""
    loop = next((n for n in ast.walk(view.tree) if isinstance(n, ast.While) and n.lineno == found.facts.get("loop_line")), None)
    if loop is None or any(isinstance(n, (ast.Break, ast.Return)) for n in ast.walk(loop)):
        return None
    tested = {n.id for n in ast.walk(loop.test) if isinstance(n, ast.Name)}
    changes = [n for n in ast.walk(loop) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id in tested]
    step = view.parent.get(changes[0]) if len(changes) == 1 else None
    branch = view.parent.get(step) if step else None
    if not isinstance(step, ast.AugAssign) or not isinstance(step.value, ast.Constant) or not isinstance(branch, ast.If):
        return None
    if branch not in loop.body or branch.orelse or len(branch.body) < 2 or branch.body[-1] is not step:
        return None
    return Diagnosis("step_in_condition", step.lineno, {
        **found.facts, "var": changes[0].id, "check": text(branch.test), "check_line": branch.lineno,
        "to_line": loop.end_lineno or loop.lineno, "pad": branch.col_offset,
    })


def _conditional_step_c_family(lines: List[str], found: Diagnosis) -> Optional[Diagnosis]:
    for n, row in enumerate(lines, 1):
        head = re.match(r"\s*while\s*\((.+)\)\s*\{\s*$", row)
        if not head:
            continue
        end = block_end(lines, n)
        body = lines[n : end - 1]
        for var in dict.fromkeys(re.findall(IDENT, head.group(1))):
            change = rf"\b{var}\s*(?:[-+*/%]?=(?!=)|\+\+|--)|(?:\+\+|--|>>)\s*{var}\b"
            changed = [i for i, inner in enumerate(body, n + 1) if re.search(change, inner)]
            if len(changed) != 1 or any(re.search(r"\b(?:break|return)\b", inner) for inner in body):
                continue
            step = changed[0]
            if not re.fullmatch(rf"\s*(?:{var}(?:\+\+|--)|(?:\+\+|--){var}|{var}\s*[-+]=\s*\d+)\s*;\s*", lines[step - 1]):
                continue
            close = _next_code_row(lines, step)
            opens = next((i for i in range(step - 1, n, -1) if block_end(lines, i) == close and "{" in lines[i - 1]), 0)
            check = re.match(r"\s*if\s*\((.+)\)\s*\{\s*$", lines[opens - 1]) if opens else None
            depth = "".join(lines[n : opens - 1]) if opens else ""
            if not check or lines[close - 1].strip() != "}" or depth.count("{") != depth.count("}") or step - opens < 2:
                continue
            if lines[_next_code_row(lines, close) - 1].strip().startswith("else"):
                continue
            return Diagnosis("step_in_condition", step, {
                "var": var, "loop_line": n, "condition": head.group(1), "check": check.group(1), "check_line": opens,
                "to_line": end - 1, "pad": _pad(lines[opens - 1]),
            })
    return None
