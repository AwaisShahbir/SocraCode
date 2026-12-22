"""
Lists every small edit that could explain a wrong result in a Java or C++ program.

The counterpart of candidates.py. Edits are made on the tree-sitter syntax tree, so text inside
quotes and comments is never touched.
"""

import re
from typing import Any, Dict, Iterator, List, Optional

from app.diagnosis.candidates import Candidate
from app.parser.treesitter_helper import _get_parser

OPPOSITE = {"<": ">", ">": "<", "<=": ">=", ">=": "<=", "==": "!=", "!=": "=="}
EDGE = {"<": "<=", ">": ">=", "<=": "<", ">=": ">"}
ARITHMETIC = ("+", "-", "*", "/")
LOOPS = {"for_statement", "while_statement", "do_statement", "enhanced_for_statement", "for_range_loop"}
FUNCTIONS = {"method_declaration", "function_definition", "constructor_declaration"}
MAX_WRONG_VARIABLE = 40


def _walk(node: Any) -> Iterator[Any]:
    yield node
    for child in node.children:
        yield from _walk(child)


def _above(node: Any, kinds: set) -> Optional[Any]:
    """The nearest surrounding node of one of these kinds, inside the same function."""
    node = node.parent
    while node is not None and node.type not in FUNCTIONS:
        if node.type in kinds:
            return node
        node = node.parent
    return None


def list_c_family_candidates(code: str, language: str) -> List[Candidate]:
    parser = _get_parser(language)
    if parser is None:
        return []
    source = code.encode()
    root = parser.parse(source).root_node
    lines, found, seen = code.splitlines(), [], {code.rstrip()}

    def words(node: Any) -> str:
        return source[node.start_byte : node.end_byte].decode()

    def put(kind: str, node: Any, new_source: bytes, summary: str = "") -> None:
        new_code = new_source.decode()
        if new_code.rstrip() in seen:
            return
        seen.add(new_code.rstrip())
        line, after = node.start_point[0] + 1, new_code.splitlines()
        found.append(Candidate(kind, line, new_code, lines[line - 1].strip(), after[line - 1].strip() if line <= len(after) else "", summary))

    def swap(kind: str, node: Any, new: str) -> None:
        put(kind, node, source[: node.start_byte] + new.encode() + source[node.end_byte :])

    def move(kind: str, node: Any, loop: Any, after: bool) -> None:
        """Move a statement on its own line to just before or just after a loop."""
        first, last = node.start_point[0], node.end_point[0]
        if first != last or lines[first].strip() != words(node).strip():
            return
        rest = lines[:first] + lines[first + 1 :]
        at = loop.end_point[0] if after else loop.start_point[0]  # one row disappeared above the end of the loop
        pad = " " * loop.start_point[1]
        rest.insert(at, pad + words(node).strip())
        if after and at + 1 < len(rest) and rest[at + 1].strip().startswith("return"):
            del rest[at + 1]  # the old last line could never be reached any more
        place = "after" if after else "before"
        put(kind, node, "\n".join(rest).encode(), f"Moved '{words(node).strip()}' from line {first + 1} to just {place} the loop")

    declared: Dict[Any, set] = {}
    uses: List[Any] = []
    for node in _walk(root):
        kind = node.type
        if kind == "binary_expression":
            left, op, right = (node.child_by_field_name(f) for f in ("left", "operator", "right"))
            if not (left and op and right):
                continue
            sign, loop = words(op), _above(node, {"for_statement"})
            in_header = loop is not None and loop.child_by_field_name("condition") is not None and loop.child_by_field_name("condition").start_byte <= node.start_byte < loop.child_by_field_name("condition").end_byte
            if sign in ("==", "!=") and language == "java" and "string_literal" in (left.type, right.type):
                call = f"{words(left)}.equals({words(right)})"
                swap("compare_text", node, call if sign == "==" else "!" + call)
            if sign in EDGE:
                swap("range_limits" if in_header else "boundary_comparison", op, EDGE[sign])
            if sign in OPPOSITE and not in_header:
                swap("flipped_comparison", op, OPPOSITE[sign])
            if sign in ("&&", "||"):
                swap("flipped_logic", op, "||" if sign == "&&" else "&&")
            if sign in ARITHMETIC + ("%",) and not any(n.type == "string_literal" for n in _walk(node)):
                if sign == "/":
                    swap("integer_division", left, f"(double) {words(left)}")
                if sign in "+-" and words(right) == "1":
                    swap("off_by_one", node, words(left))
                if sign in "-/":
                    swap("wrong_order", node, f"{words(right)} {sign} {words(left)}")
                for other in ARITHMETIC:
                    if other != sign:
                        swap("wrong_arithmetic", op, other)
            if sign in OPPOSITE and words(right) in ("0", "1", "2") and not in_header:
                for number in {"0", "1", "2"} - {words(right)}:
                    swap("wrong_value", right, number)
        elif kind in ("variable_declarator", "init_declarator"):
            name = node.child_by_field_name("name") or node.child_by_field_name("declarator")
            value = node.child_by_field_name("value")
            owner = _above(node, set()) or node
            while owner.parent is not None and owner.type not in FUNCTIONS:
                owner = owner.parent
            if name is not None:
                declared.setdefault(owner.start_byte, set()).add(words(name))
            if value is not None and words(value) in ("0", "1"):
                loop = _above(node, LOOPS)
                header = loop is not None and loop.type == "for_statement" and loop.child_by_field_name("body") is not None and node.start_byte < loop.child_by_field_name("body").start_byte
                swap("range_limits" if header else "wrong_start_value", value, "1" if words(value) == "0" else "0")
        elif kind in ("formal_parameter", "parameter_declaration"):
            name, owner = node.child_by_field_name("name") or node.child_by_field_name("declarator"), node
            while owner.parent is not None and owner.type not in FUNCTIONS:
                owner = owner.parent
            if name is not None:
                declared.setdefault(owner.start_byte, set()).add(words(name).lstrip("&* "))
        elif kind == "assignment_expression":
            target, value, op = node.child_by_field_name("left"), node.child_by_field_name("right"), node.child_by_field_name("operator")
            loop = _above(node, LOOPS)
            if loop is None or op is None or words(op) != "=" or node.parent.type != "expression_statement":
                continue
            if not re.search(rf"\b{re.escape(words(target))}\b", words(value)):
                for new in ("+=", "*="):
                    swap("overwrites_total", op, new)
            if re.fullmatch(r"-?\d+(\.\d+)?|\"\"", words(value)):
                move("reset_in_loop", node.parent, loop, after=False)
        elif kind == "return_statement":
            block = node.parent
            loop = block.parent if block is not None else None
            if loop is not None and loop.type in LOOPS and block.named_children[-1] == node and len(block.named_children) > 1:
                move("return_in_loop", node, loop, after=True)
        elif kind == "identifier" and node.parent.type in ("binary_expression", "assignment_expression", "return_statement", "argument_list", "array_access", "subscript_argument_list", "subscript_expression"):
            if node.parent.type != "assignment_expression" or node.parent.child_by_field_name("right") == node:
                uses.append(node)

    count = 0
    for node in uses:
        owner = node
        while owner.parent is not None and owner.type not in FUNCTIONS:
            owner = owner.parent
        for other in sorted(declared.get(owner.start_byte, set()) - {words(node), "args", "argv", "argc"}):
            if words(node) in declared.get(owner.start_byte, set()) and count < MAX_WRONG_VARIABLE:
                count += 1
                swap("wrong_variable", node, other)
    return found
