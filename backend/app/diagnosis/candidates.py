"""
Lists every small edit that could explain a wrong result in a Python program.

Used twice: to train our own ranking model (ml/scripts/train_ranker.py) and, when a student says
which output they expected, to find the edit that really produces that output.
"""

import ast
from dataclasses import dataclass
from typing import List, Optional

from app.diagnosis.python_detector import ProgramView, text


@dataclass
class Candidate:
    mistake: str
    line: int
    code: str
    before: str
    after: str


_OPPOSITE = {ast.Lt: ">", ast.Gt: "<", ast.LtE: ">=", ast.GtE: "<=", ast.Eq: "!=", ast.NotEq: "=="}
_EDGE = {ast.Lt: "<=", ast.Gt: ">=", ast.LtE: "<", ast.GtE: ">"}
_ARITHMETIC = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%"}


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

    def add(mistake: str, line: int, new_code: Optional[str]) -> None:
        if not new_code or new_code.rstrip() in seen:
            return
        try:
            ast.parse(new_code)
        except SyntaxError:
            return
        seen.add(new_code.rstrip())
        new_lines = new_code.splitlines()
        found.append(Candidate(mistake, line, new_code, lines[line - 1].strip(), new_lines[line - 1].strip() if line <= len(new_lines) else ""))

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
