"""
Is a change that prints the expected output really the correction, or only lucky?

Up to 240 changes are tried, so a wrong one can print the right result by chance. Our own small model,
trained by ml/scripts/train_certainty.py, looks at how the match came about: how likely the ranker found
the change, how much the output proves, and whether the matching changes still agree when the program gets
other values. Below the threshold the change is never shown (never guess a fix).
"""

import ast
import json
import math
import os
import re
from typing import Any, Dict, List, Optional, Sequence

from app.diagnosis.candidates import Candidate
from app.diagnosis.ranking import _unused_names

WEIGHTS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ml", "certainty.json")
# These are mistakes whatever the program prints, so a match is no coincidence.
ALWAYS_REAL = {"compare_text", "input_is_text"}


def _other_value(node: Any, step: int) -> Optional[ast.expr]:
    """The same kind of value with different content."""
    if isinstance(node, ast.Constant):
        value = node.value
        if isinstance(value, bool):
            return ast.Constant(not value) if step % 2 else node
        if isinstance(value, (int, float)):
            return ast.Constant([value + 1, value * 2 + 3, max(value - 1, 1), value + 6, value * 3][step % 5])
        if isinstance(value, str) and value:
            return ast.Constant([value[::-1], value + value[0], value[1:] or value + "a", "b" + value, value + " end"][step % 5])
    if isinstance(node, (ast.List, ast.Tuple)) and len(node.elts) > 1:
        items = list(node.elts)
        if all(isinstance(e, ast.Constant) for e in items):
            changed = _other_value(items[0], 1) or items[0]
            items = [items[1:] + items[:1], items[::-1] + [changed], items[1:], items + items[:1], [changed] + items[::-1]][step % 5]
            return type(node)(elts=items, ctx=ast.Load())
    return None


def other_inputs(code: str, count: int = 5) -> List[Dict[str, str]]:
    """Ways to give a Python program other values: each one says which lines are replaced by what."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    rows, ways = code.splitlines(), []
    for step in range(count):
        way = {}
        for statement in tree.body:
            if not isinstance(statement, (ast.Assign, ast.Expr)) or statement.lineno != statement.end_lineno:
                continue

            class Change(ast.NodeTransformer):
                def visit_Call(self, node: ast.Call) -> ast.AST:
                    if isinstance(node.func, ast.Name) and node.func.id == "print":  # a label is not a value
                        node.args = [a if isinstance(a, ast.Constant) else self.visit(a) for a in node.args]
                        return node
                    node.args = [self.visit(a) for a in node.args]
                    return node

                def generic_visit(self, node: ast.AST) -> ast.AST:
                    return _other_value(node, step) or super().generic_visit(node)

            row = rows[statement.lineno - 1]
            try:
                new = ast.unparse(ast.fix_missing_locations(Change().visit(ast.parse(row))))
            except (SyntaxError, ValueError):
                continue
            if new != ast.unparse(ast.parse(row)):
                way[row] = new
        if way and way not in ways:
            ways.append(way)
    return ways


def with_input(code: str, way: Dict[str, str]) -> str:
    return "\n".join(way.get(row, row) for row in code.splitlines())


def agreement(outputs: Sequence[Sequence[Optional[str]]]) -> float:
    """How many of the other matching changes behave like the first one with other values (1.0: all)."""
    if len(outputs) < 2:
        return 1.0
    return sum(o == outputs[0] for o in outputs[1:]) / (len(outputs) - 1)


def evidence(code: str, expected: str, hits: List[Candidate], chances: Dict[str, float], tried: int, agree: float) -> List[float]:
    """What we know about a match, as numbers. The last one needs a Python program."""
    best, wanted = hits[0], expected.strip()
    single = [chances.get(h.code, 0.0) for h in hits if not h.first]
    chance = chances.get((best.first or best).code, 0.0)
    better = sum(c > chance for c in chances.values())
    literals = set(re.findall(r"-?\d+(?:\.\d+)?|\"[^\"\n]*\"|'[^'\n]*'", code))
    after_loop = 0.0
    try:
        tree = ast.parse(best.code)
        for block in (getattr(n, "body", None) for n in ast.walk(tree)):
            for one, two in zip(block, block[1:]) if isinstance(block, list) else ():
                if isinstance(one, ast.For) and isinstance(one.target, ast.Name) and not isinstance(two, ast.For):
                    after_loop = max(after_loop, float(any(isinstance(n, ast.Name) and n.id == one.target.id and isinstance(n.ctx, ast.Load) for n in ast.walk(two))))
    except SyntaxError:
        pass  # Java and C++: a loop variable cannot be used after its loop anyway
    itself = re.fullmatch(r"(.+?)\s*=\s*\1;?", best.after.strip())
    return [
        math.log(chance + 1e-4) / 5, math.log(better + 1) / 3, chance / (sum(single) or 1.0),
        math.log(tried + 1) / 5, math.log(len(hits)) / 3, min(1.0, 5 * len(hits) / max(tried, 1)),
        math.log(len(wanted) + 1) / 4, math.log(len(set(re.findall(r"[\w.]+", wanted))) + 1) / 2,
        float(wanted in literals or f"'{wanted}'" in literals or f'"{wanted}"' in literals),
        float(wanted.lower() in ("true", "false", "0", "1")), float(best.first is not None),
        after_loop, float(itself is not None), (_unused_names(best.code) - _unused_names(code)) / 2,
        float(best.mistake == "wrong_variable"), agree,
    ]


class Certainty:
    """Runs the trained model. Without its file nothing counts as certain."""

    def __init__(self, path: str = WEIGHTS_PATH):
        self.models: Dict[str, Any] = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                self.models = json.load(fh)

    def chance(self, values: List[float], python: bool) -> float:
        """Probability that the match is the real correction."""
        model = self.models.get("python" if python else "other")
        if not model:
            return 0.0
        total = model["bias"] + sum(w * v for w, v in zip(model["weights"], values if python else values[:-1]))
        return 1 / (1 + math.exp(-max(-60.0, min(60.0, total))))

    def is_certain(self, values: List[float], python: bool) -> bool:
        model = self.models.get("python" if python else "other")
        return bool(model) and self.chance(values, python) >= model["threshold"]


certainty = Certainty()
