"""
Lists every small edit that could explain a wrong result in a Python program.

Used twice: to train our own ranking model (ml/scripts/train_ranker.py) and, when a student says
which output they expected, to find the edit that really produces that output.
"""

import ast
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional

from app.diagnosis.python_detector import ProgramView, removes_from, text


@dataclass
class Candidate:
    mistake: str
    line: int
    code: str
    before: str
    after: str
    summary: str = ""  # used when the change is more than one replaced line
    facts: Dict[str, Any] = field(default_factory=dict)
    first: Optional["Candidate"] = None  # an earlier edit this one builds on


_OPPOSITE = {ast.Lt: ">", ast.Gt: "<", ast.LtE: ">=", ast.GtE: "<=", ast.Eq: "!=", ast.NotEq: "=="}
_EDGE = {ast.Lt: "<=", ast.Gt: ">=", ast.LtE: "<", ast.GtE: ">"}
_ARITHMETIC = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%"}


# A line that starts a new part of the program: not indented, and not the rest of the statement above it
_PART = re.compile(r"^(?=[A-Za-z_@#])(?!(?:else|elif|except|finally)\b)", re.MULTILINE)


def parts_of(code: str) -> List[str]:
    """The program cut into its functions and top-level lines. An edit changes one, so the others can be remembered."""
    return [part for part in _PART.split(code) if part.strip()]


@lru_cache(maxsize=2048)
def _is_valid(source: str) -> bool:
    try:
        ast.parse(source)
        return True
    except SyntaxError:
        return False


def _swap(code: str, node: ast.expr, new: str) -> Optional[str]:
    """Replace one single-line expression in the source, keeping everything else as typed."""
    if node.lineno != node.end_lineno:
        return None
    lines = code.splitlines()
    row = lines[node.lineno - 1].encode()
    lines[node.lineno - 1] = (row[: node.col_offset] + new.encode() + row[node.end_col_offset :]).decode()
    return "\n".join(lines)


def _between(code: str, left: ast.expr, right: ast.expr, old: str, new: str) -> Optional[str]:
    """Replace the operator that stands between two expressions."""
    if left.end_lineno != right.lineno:
        return None
    lines = code.splitlines()
    row = lines[right.lineno - 1].encode()
    middle = row[left.end_col_offset : right.col_offset].decode()
    if old not in middle:
        return None
    lines[right.lineno - 1] = (row[: left.end_col_offset] + middle.replace(old, new, 1).encode() + row[right.col_offset :]).decode()
    return "\n".join(lines)


def _symbol(op: ast.cmpop) -> str:
    return {ast.Lt: "<", ast.Gt: ">", ast.LtE: "<=", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!="}.get(type(op), "")


def _move_line(code: str, line: int, before: int, indent: int) -> str:
    """Move a line so that it stands before `before` (1-based) with the given indentation."""
    lines = code.splitlines()
    row = " " * indent + lines.pop(line - 1).strip()
    target = before - 1 if before <= line else before - 2
    lines.insert(target, row)
    return "\n".join(lines)


def list_candidates(code: str) -> List[Candidate]:
    try:
        view = ProgramView(code)
    except (SyntaxError, ValueError):
        return []
    lines = code.splitlines()
    found: List[Candidate] = []
    seen = {code.rstrip()}

    def add(mistake: str, line: int, new_code: Optional[str], summary: str = "", facts: Optional[Dict[str, Any]] = None) -> None:
        if not new_code or new_code.rstrip() in seen:
            return
        # When a part alone is not valid (for example a text over several lines), the whole program decides.
        if not all(_is_valid(part) for part in parts_of(new_code)) and not _is_valid(new_code):
            return
        seen.add(new_code.rstrip())
        new_lines = new_code.splitlines()
        found.append(Candidate(mistake, line, new_code, lines[line - 1].strip(), new_lines[line - 1].strip() if line <= len(new_lines) else "", summary, facts or {}))

    for node in ast.walk(view.tree):
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            old, kind = _symbol(node.ops[0]), type(node.ops[0])
            if kind in _OPPOSITE:
                add("flipped_comparison", node.lineno, _between(code, node.left, node.comparators[0], old, _OPPOSITE[kind]))
            if kind in _EDGE:
                add("boundary_comparison", node.lineno, _between(code, node.left, node.comparators[0], old, _EDGE[kind]))
        elif isinstance(node, ast.BoolOp) and len(node.values) == 2:
            old, new = ("and", "or") if isinstance(node.op, ast.And) else ("or", "and")
            add("flipped_logic", node.lineno, _between(code, node.values[0], node.values[1], old, new))
        elif isinstance(node, ast.BinOp) and type(node.op) in _ARITHMETIC:
            if isinstance(node.left, ast.Constant) and isinstance(node.left.value, str):
                continue
            old = _ARITHMETIC[type(node.op)]
            for new in _ARITHMETIC.values():
                if new != old:
                    add("wrong_arithmetic", node.lineno, _between(code, node.left, node.right, old, new))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "range" and node.args:
            args = [text(a) for a in node.args]
            stop = 0 if len(args) == 1 else 1
            for index, delta in ((stop, " + 1"), (stop, " - 1")):
                arg = args[index]
                opposite = " - 1" if delta == " + 1" else " + 1"
                new = arg[: -len(opposite)] if arg.endswith(opposite) else arg + delta
                if arg.isdigit():
                    new = str(int(arg) + (1 if "+" in delta else -1))
                add("range_limits", node.lineno, _swap(code, node.args[index], new))
            if len(args) > 1 and args[0] in ("0", "1", "2"):
                for start in {"0", "1", "2"} - {args[0]}:
                    add("range_limits", node.lineno, _swap(code, node.args[0], start))
            elif len(args) == 1:
                add("range_limits", node.lineno, _swap(code, node.args[0], f"1, {args[0]}"))
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            loops = view.enclosing(node, (ast.For, ast.While))
            before_loop = any(a is not node and not view.enclosing(a, (ast.For, ast.While)) for a in view.assignments(name))
            if loops and before_loop and name not in {n.id for n in ast.walk(node.value) if isinstance(n, ast.Name)}:
                row = lines[node.lineno - 1]
                for op in ("+=", "*="):
                    lines_new = list(lines)
                    lines_new[node.lineno - 1] = row.replace("=", op, 1)
                    add("overwrites_total", node.lineno, "\n".join(lines_new))
            plain = isinstance(node.value, ast.Constant) or (isinstance(node.value, (ast.List, ast.Dict)) and text(node.value) in ("[]", "{}"))
            if loops and plain and node in loops[0].body:
                add("reset_in_loop", node.lineno, _move_line(code, node.lineno, loops[0].lineno, loops[0].col_offset))
            if not loops and isinstance(node.value, ast.Constant) and node.value.value in (0, 1) and not isinstance(node.value.value, bool):
                add("wrong_start_value", node.lineno, _swap(code, node.value, "1" if node.value.value == 0 else "0"))
        elif isinstance(node, ast.Return):
            loops = view.enclosing(node, (ast.For, ast.While))
            if loops and node in loops[0].body and node is loops[0].body[-1] and len(loops[0].body) > 1:
                lines_new = list(lines)
                lines_new[node.lineno - 1] = " " * loops[0].col_offset + lines[node.lineno - 1].strip()
                add("return_in_loop", node.lineno, "\n".join(lines_new))

    _wider_edits(view, code, add)

    # A different variable of the same function used in one place
    functions = view.functions()
    for node in ast.walk(view.tree):
        if not (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)) or node.id in functions:
            continue
        parent = view.parent.get(node)
        if isinstance(parent, ast.Call) and parent.func is node:
            continue
        scope = view.function_at(node.lineno)
        names = view.bound_names(scope) - {scope.name} if scope else view.bound_names() - set(functions)
        for other in sorted(names - {node.id}):
            if len(found) < 240:
                add("wrong_variable", node.lineno, _swap(code, node, other))
    return found


# ---------------------------------------------------------------- edits beyond one swapped symbol

FUNCTION_SWAPS = {"min": ["max"], "max": ["min"]}
METHOD_SWAPS = {
    "upper": ["lower", "title"], "lower": ["upper", "title"], "title": ["upper", "capitalize"], "capitalize": ["title", "upper"],
    "startswith": ["endswith"], "endswith": ["startswith"], "keys": ["values"], "values": ["keys"],
}
TEXT_ACTIONS = {"upper", "lower", "strip", "replace", "title", "capitalize"}


def _is_number(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and type(node.value) in (int, float)


def _shift(code: str, first: int, last: int, by: int) -> List[str]:
    """All lines, with lines first..last moved right (or left) by some spaces."""
    lines = code.splitlines()
    for n in range(first - 1, last):
        lines[n] = " " * by + lines[n] if by > 0 else lines[n][-by:]
    return lines


def _wider_edits(view: ProgramView, code: str, add: Callable[..., None]) -> None:
    lines = code.splitlines()
    source = lambda n: ast.get_source_segment(code, n) or text(n)

    for node in ast.walk(view.tree):
        if isinstance(node, ast.BinOp):
            numbers = [n for n in ast.walk(node) if _is_number(n)]
            if len(numbers) == 2 and numbers[0].value != numbers[1].value and not isinstance(view.parent.get(node), ast.BinOp) and node.lineno == node.end_lineno:
                early, late = sorted(numbers, key=lambda n: n.col_offset)
                step = _swap(code, late, source(early))
                add("swapped_numbers", node.lineno, _swap(step, early, source(late)) if step else None)
            if isinstance(node.op, (ast.Add, ast.Sub, ast.Div)) and not (_is_number(node.left) and _is_number(node.right)) and not isinstance(node.left, ast.BinOp):
                sign = _ARITHMETIC[type(node.op)]
                add("wrong_order", node.lineno, _swap(code, node, f"{source(node.right)} {sign} {source(node.left)}"))
            if isinstance(node.op, (ast.Add, ast.Sub)) and _is_number(node.right) and node.right.value == 1:
                add("off_by_one", node.lineno, _swap(code, node, source(node.left)))
        elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add) and isinstance(node.target, ast.Name):
            add("wrong_order", node.lineno, _swap(code, node, f"{node.target.id} = {source(node.value)} + {node.target.id}"))
        elif isinstance(node, ast.Compare) and len(node.ops) == 1 and _is_number(node.comparators[0]) and node.comparators[0].value in (0, 1, 2):
            for number in {0, 1, 2} - {node.comparators[0].value}:
                add("wrong_value", node.lineno, _swap(code, node.comparators[0], str(number)))
        elif isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, bool):
            add("wrong_value", node.lineno, _swap(code, node.value, str(not node.value.value)))
        elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice) and node.slice.step is None:
            low, high = node.slice.lower, node.slice.upper
            start, stop = (source(low) if low else ""), (source(high) if high else "")
            starts = {start} | ({str(int(start) - 1), str(int(start) + 1)} if start.isdigit() else {"1"} if not start else set())
            stops = {stop} | ({str(int(stop) - 1), str(int(stop) + 1)} if stop.isdigit() else {f"{stop} + 1", f"{stop} - 1"} if stop and not stop.startswith("-") else set())
            for a in sorted(starts):
                for b in sorted(stops):
                    if (a, b) != (start, stop) and not a.startswith("-") and (a == start or b == stop):
                        add("slice_limits", node.lineno, _swap(code, node.slice, f"{a}:{b}"))
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                for other in FUNCTION_SWAPS.get(node.func.id, []):
                    add("wrong_function", node.lineno, _swap(code, node.func, other))
                if node.func.id == "sorted" and len(node.args) == 1 and not node.keywords:
                    add("wrong_function", node.lineno, _swap(code, node, f"sorted({source(node.args[0])}, reverse=True)"))
            elif isinstance(node.func, ast.Attribute):
                for other in METHOD_SWAPS.get(node.func.attr, []):
                    add("wrong_function", node.lineno, _swap(code, node.func, f"{source(node.func.value)}.{other}"))
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute):
            owner = node.value.func.value
            if node.value.func.attr in TEXT_ACTIONS and isinstance(owner, ast.Name):
                add("result_ignored", node.lineno, _swap(code, node, f"{owner.id} = {source(node)}"))
        elif isinstance(node, ast.For):
            coll = text(node.iter)
            if isinstance(node.iter, ast.Name) and removes_from(view, node, coll):
                add("changes_while_looping", node.lineno, _swap(code, node.iter, f"{coll}[:]"), facts={"coll": coll, "loop_line": node.lineno})
            swaps = [
                n for n in ast.walk(node) if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Tuple)
                and all(isinstance(t, ast.Subscript) for t in n.targets[0].elts)
            ]
            if swaps and not view.enclosing(node, (ast.For, ast.While)):
                new = _shift(code, node.lineno, node.end_lineno or node.lineno, 4)
                new.insert(node.lineno - 1, " " * node.col_offset + f"for _ in range(len({text(swaps[0].targets[0].elts[0].value)})):")
                add("repeat_loop", node.lineno, "\n".join(new), f"The loop on line {node.lineno} now runs once for every item, inside a second loop")

        for block in (getattr(node, "body", None), getattr(node, "orelse", None)):
            if isinstance(block, list):
                _block_edits(view, code, lines, block, node, add)

    # Typed numbers that were never converted
    reads = [n for n in ast.walk(view.tree) if isinstance(n, ast.Call) and text(n.func) == "input" and isinstance(view.parent.get(n), ast.Assign)]
    for kind in ("int", "float") if reads else ():
        new: Optional[str] = code
        for call in sorted(reads, key=lambda n: (n.lineno, n.col_offset), reverse=True):
            new = _swap(new, call, f"{kind}({source(call)})") if new else None
        add("input_is_text", reads[0].lineno, new, f"The typed values are turned into numbers with {kind}(...)", {"var": text(view.parent[reads[0]].targets[0])})

    # Functions that work out a value and never hand it back
    from app.diagnosis.models import Diagnosis
    from app.diagnosis.repairs import propose
    from app.diagnosis.python_detector import returns_value
    for func in view.functions().values():
        if func.name != "__init__" and not returns_value(func):
            edit = propose(Diagnosis("missing_return", func.lineno, {"func": func.name}), code, "python")
            if edit:
                add("missing_return", func.lineno, edit.code, edit.summary, {"func": func.name})


def _block_edits(view: ProgramView, code: str, lines: List[str], block: List[ast.stmt], owner: ast.AST, add: Callable[..., None]) -> None:
    """Edits that need two neighbouring statements of one block."""
    for one, two in zip(block, block[1:]):
        # a = b, then b = a + b: the second line needs the old value of a
        if all(isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name) and s.lineno == s.end_lineno for s in (one, two)):
            a, b = one.targets[0].id, two.targets[0].id
            if a != b and a in {n.id for n in ast.walk(two.value) if isinstance(n, ast.Name)} and b in {n.id for n in ast.walk(one.value) if isinstance(n, ast.Name)}:
                new = list(lines)
                new[one.lineno - 1 : two.lineno] = [" " * one.col_offset + f"{a}, {b} = {text(one.value)}, {text(two.value)}"]
                add("old_value_lost", two.lineno, "\n".join(new), f"Lines {one.lineno} and {two.lineno} became one line: '{a}, {b} = {text(one.value)}, {text(two.value)}'")
        # the statement after a block belongs inside it
        if isinstance(one, (ast.For, ast.While, ast.If)) and not one.orelse and not isinstance(two, (ast.FunctionDef, ast.ClassDef)):
            by = one.body[0].col_offset - two.col_offset
            add("wrong_indent", two.lineno, "\n".join(_shift(code, two.lineno, two.end_lineno or two.lineno, by)), f"Line {two.lineno} ('{lines[two.lineno - 1].strip()}') now belongs to the block above it")
    # the last statement of a block belongs after it
    if isinstance(owner, (ast.For, ast.While, ast.If)) and block is owner.body and len(block) > 1 and not owner.orelse:
        last = block[-1]
        by, row = owner.col_offset - last.col_offset, lines[last.lineno - 1].strip()
        moved = _shift(code, last.lineno, last.end_lineno or last.lineno, by)
        add("return_in_loop" if isinstance(last, ast.Return) and not isinstance(owner, ast.If) else "wrong_indent", last.lineno, "\n".join(moved), f"Line {last.lineno} ('{row}') now stands after the block instead of inside it")
        if isinstance(owner, ast.For) and any(isinstance(n, ast.Break) for n in ast.walk(owner)) and not isinstance(last, ast.If):
            tested = list(moved)
            tested[last.lineno - 1 : (last.end_lineno or last.lineno)] = [" " * owner.col_offset + "else:"] + lines[last.lineno - 1 : (last.end_lineno or last.lineno)]
            add("wrong_indent", last.lineno, "\n".join(tested), f"Line {last.lineno} ('{row}') now runs only when the loop ended without 'break'")
