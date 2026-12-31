"""
Our own trained model: given a program and one possible edit, how likely is that edit the right one?

Small neural network trained from scratch by ml/scripts/train_ranker.py. No pretrained weights, no API.
"""

import ast
import json
import math
import os
import re
import zlib
from collections import Counter
from functools import lru_cache
from typing import FrozenSet, List, Tuple

from app.diagnosis.candidates import Candidate, parts_of

WEIGHTS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ml", "ranker.json")
KINDS = [
    "flipped_comparison", "boundary_comparison", "wrong_arithmetic", "flipped_logic", "overwrites_total",
    "reset_in_loop", "return_in_loop", "range_limits", "wrong_start_value", "wrong_variable",
    "wrong_order", "swapped_numbers", "slice_limits", "off_by_one", "old_value_lost", "wrong_indent", "repeat_loop", "wrong_value",
    "wrong_function", "result_ignored", "input_is_text", "missing_return", "changes_while_looping", "integer_division", "compare_text",
]
HASH_SIZE = 96
_TOKENS = re.compile(r"[A-Za-z_]\w*|\d+|[^\w\s]+")
_SIGNATURE = re.compile(r"^\s*(?:(?:public|private|static)\s+)*[\w:<>\[\]]+\s+(?!if\b|for\b|while\b)(\w+)\s*\([^;=]*\)\s*\{")
_KEEP = {"for", "while", "if", "elif", "in", "range", "len", "return", "and", "or", "not", "print", "append", "sum", "max", "min"}
# Words in names that carry meaning for beginners' programs
_HINTS = {
    "max": "BIG", "largest": "BIG", "biggest": "BIG", "highest": "BIG", "best": "BIG", "longest": "BIG", "top": "BIG",
    "min": "SMALL", "smallest": "SMALL", "lowest": "SMALL", "shortest": "SMALL", "cheapest": "SMALL",
    "sum": "ADD", "total": "ADD", "add": "ADD", "average": "AVG", "mean": "AVG", "avg": "AVG",
    "count": "COUNT", "counter": "COUNT", "product": "MUL", "factorial": "MUL", "power": "MUL", "area": "MUL",
    "even": "EVEN", "odd": "ODD", "reverse": "REV", "difference": "SUB", "result": "RES",
}


def _word(token: str) -> str:
    if token.isdigit():
        return token if len(token) == 1 else "NUM"
    if not re.match(r"[A-Za-z_]", token) or token in _KEEP:
        return token
    for part in re.split(r"_|(?<=[a-z])(?=[A-Z])", token.lower()):
        if part in _HINTS:
            return _HINTS[part]
    return "ID"


def _slot(feature: str) -> int:
    return zlib.crc32(feature.encode()) % HASH_SIZE


def features(code: str, edit: Candidate) -> List[float]:
    """Numbers describing the edit and the place where it happens."""
    kind = [1.0 if edit.mistake == k else 0.0 for k in KINDS]
    lines = code.splitlines()
    row = lines[edit.line - 1] if edit.line <= len(lines) else ""
    purpose = "NONE"
    for above in reversed(lines[: edit.line]):
        if above.startswith("def "):
            purpose = next((w for w in (_word(t) for t in _TOKENS.findall(above.split("(")[0][4:])) if w != "ID"), "NONE")
            break
        signature = _SIGNATURE.match(above)
        if signature and signature.group(1) != "main":
            purpose = next((w for w in [_word(signature.group(1))] if w != "ID"), "NONE")
            break
    old, new = [_word(t) for t in _TOKENS.findall(edit.before)], [_word(t) for t in _TOKENS.findall(edit.after)]
    bag = [0.0] * HASH_SIZE

    def put(name: str) -> None:
        bag[_slot(name)] += 1.0

    for tag, words in (("old", old), ("new", new)):
        for a, b in zip(["^"] + words, words + ["$"]):
            put(f"{tag}:{a}:{b}")
    for w in set(new) - set(old):
        put(f"added:{w}:{purpose}")
        put(f"kind:{edit.mistake}:{w}")
    for w in set(old) - set(new):
        put(f"removed:{w}:{purpose}")
    put(f"purpose:{edit.mistake}:{purpose}")
    # Does a name on the line stay unused elsewhere, before and after the edit?
    repeated = lambda ws: float(any(a == b and a not in "()[]" for a, b in zip(ws, ws[2:])))
    norm = math.sqrt(sum(v * v for v in bag)) or 1.0
    extra = [
        min(len(row) - len(row.lstrip()), 16) / 16.0,
        edit.line / max(1, len(lines)),
        (_lonely_names(edit.code) - _lonely_names(code)) / 3.0,
        repeated(old), repeated(new),
        (_unused_names(edit.code) - _unused_names(code)) / 2.0,
        float("return" in old), float("print" in old),
    ]
    return kind + [v / norm for v in bag] + extra


@lru_cache(maxsize=512)
def _lonely_names(source: str) -> int:
    """How many names appear only once."""
    return sum(1 for times in Counter(re.findall(r"[A-Za-z_]\w*", source)).values() if times == 1)


def _names(tree: ast.AST) -> Tuple[FrozenSet[str], FrozenSet[str]]:
    """The names that are created and the names that are read."""
    stored, read = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.arg):
            stored.add(n.arg)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Load)):
            (stored if isinstance(n.ctx, ast.Store) else read).add(n.id)
    return frozenset(stored), frozenset(read)


@lru_cache(maxsize=2048)
def _names_of_part(part: str) -> Tuple[FrozenSet[str], FrozenSet[str]]:
    return _names(ast.parse(part))


@lru_cache(maxsize=512)
def _unused_names(source: str) -> int:
    """How many variables are created but never read: a typical trace of using the wrong one."""
    try:
        # An edit changes one function. The other parts of a long program are remembered, not read again.
        found = [_names_of_part(part) for part in parts_of(source)]
    except SyntaxError:
        try:
            found = [_names(ast.parse(source))]
        except SyntaxError:
            return 0
    stored = frozenset().union(*(one for one, _ in found))
    return len(stored - frozenset().union(*(two for _, two in found)))


class RepairRanker:
    """Runs the trained network. The weights are plain numbers, so no ML library is needed here."""

    def __init__(self, path: str = WEIGHTS_PATH):
        self.layers = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                self.layers = json.load(fh)["layers"]

    @property
    def is_loaded(self) -> bool:
        return bool(self.layers)

    def score(self, values: List[float]) -> float:
        for depth, layer in enumerate(self.layers):
            values = [sum(w * v for w, v in zip(row, values)) + b for row, b in zip(layer["w"], layer["b"])]
            if depth < len(self.layers) - 1:
                values = [v if v > 0 else 0.0 for v in values]  # ReLU
        return values[0]

    def rank(self, code: str, edits: List[Candidate]) -> List[tuple]:
        """Return (probability, edit) pairs, most likely first. Probabilities add up to 1."""
        if not edits:
            return []
        if not self.is_loaded:
            return [(1.0 / len(edits), e) for e in edits]
        scores = [self.score(features(code, e)) for e in edits]
        top = max(scores)
        weights = [math.exp(s - top) for s in scores]
        total = sum(weights)
        return sorted(((w / total, e) for w, e in zip(weights, edits)), key=lambda p: -p[0])


ranker = RepairRanker()
