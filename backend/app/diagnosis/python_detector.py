"""Finds the exact mistake in a failing Python program from its AST, its error and traced values."""

import ast
import builtins
import difflib
import importlib
import re
import sys
from typing import Any, Dict, List, Optional, Set

from app.diagnosis.models import Diagnosis, Failure
from app.parser.python_parser import ParsedError

HEADERS = ("def ", "if ", "elif ", "else", "for ", "while ", "class ", "try", "except", "finally", "with ")
MODULES = {"math", "random", "sys", "os", "datetime", "json", "time", "string", "re", "statistics", "itertools", "collections"}
OTHER_LANGUAGE_NAMES = {"true": "True", "false": "False", "null": "None", "none": "None", "TRUE": "True", "FALSE": "False"}
METHOD_WORDS = {
    ("list", "push"): "append", ("list", "add"): "append", ("list", "delete"): "remove",
    ("dict", "has_key"): "get", ("str", "toUpperCase"): "upper", ("str", "toLowerCase"): "lower",
    ("str", "uppercase"): "upper", ("str", "lowercase"): "lower", ("str", "trim"): "strip",
    ("set", "append"): "add", ("set", "push"): "add",
}
REMOVERS = {"pop", "remove"}


def module_names(module: str) -> List[str]:
    """Public names of a well-known standard library."""
    return [n for n in dir(importlib.import_module(module)) if not n.startswith("_")] if module in MODULES else []


def items(count: Optional[int]) -> Optional[str]:
    if count is None:
        return None
    return "no items" if count == 0 else ("1 item" if count == 1 else f"{count} items")


class ProgramView:
    """Small lookup helper around the AST of a valid Python program."""

    def __init__(self, code: str):
        self.code = code
        self.lines = code.splitlines()
        self.tree = ast.parse(code)
        self.parent: Dict[ast.AST, ast.AST] = {}
        for node in ast.walk(self.tree):
            for child in ast.iter_child_nodes(node):
                self.parent[child] = node

    def on_line(self, line: int, kind: Any) -> List[Any]:
        return [
            n for n in ast.walk(self.tree)
            if isinstance(n, kind) and n.lineno <= line <= (n.end_lineno or n.lineno)
            and not isinstance(n, (ast.FunctionDef, ast.For, ast.While, ast.If))
        ]

    def enclosing(self, node: ast.AST, kind: Any) -> List[Any]:
        found = []
        while node in self.parent:
            node = self.parent[node]
            if isinstance(node, kind):
                found.append(node)
        return found

    def function_at(self, line: int) -> Optional[ast.FunctionDef]:
        inside = [
            n for n in ast.walk(self.tree)
            if isinstance(n, ast.FunctionDef) and n.lineno <= line <= (n.end_lineno or n.lineno)
        ]
        return max(inside, key=lambda n: n.lineno) if inside else None

    def functions(self) -> Dict[str, ast.FunctionDef]:
        return {n.name: n for n in ast.walk(self.tree) if isinstance(n, ast.FunctionDef)}

    def assignments(self, name: str) -> List[ast.Assign]:
        return [
            n for n in ast.walk(self.tree)
            if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)
        ]

    def bound_names(self, node: Optional[ast.AST] = None) -> Set[str]:
        names: Set[str] = set()
        for n in ast.walk(node or self.tree):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                names.add(n.id)
            elif isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                names.add(n.name)
            elif isinstance(n, ast.arg):
                names.add(n.arg)
            elif isinstance(n, ast.alias):
                names.add((n.asname or n.name).split(".")[0])
        return names


def class_of(view: "ProgramView", func: Optional[ast.AST]) -> Optional[ast.ClassDef]:
    owner = view.parent.get(func) if func else None
    return owner if isinstance(owner, ast.ClassDef) else None


def class_attributes(cls: ast.ClassDef) -> Set[str]:
    """Methods of a class and everything stored on `self`."""
    names = {n.name for n in cls.body if isinstance(n, ast.FunctionDef)}
    return names | {
        n.attr for n in ast.walk(cls)
        if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name) and n.value.id == "self"
    }


def removes_from(view: "ProgramView", loop: ast.AST, coll: str) -> Optional[int]:
    """Line inside the loop that removes items from `coll`."""
    for n in ast.walk(loop):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in REMOVERS and text(n.func.value) == coll:
            return n.lineno
        if isinstance(n, ast.Delete) and any(isinstance(t, ast.Subscript) and text(t.value) == coll for t in n.targets):
            return n.lineno
    return None


def returns_value(func: ast.FunctionDef) -> bool:
    return any(isinstance(n, ast.Return) and n.value is not None for n in ast.walk(func))


def text(node: ast.AST) -> str:
    return ast.unparse(node)


def static_type(node: ast.AST) -> Optional[str]:
    """Type of an expression when the source alone makes it certain."""
    if isinstance(node, ast.Constant):
        return type(node.value).__name__
    if isinstance(node, ast.JoinedStr):
        return "str"
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("str", "input", "int", "float", "len"):
        return {"input": "str", "len": "int"}.get(node.func.id, node.func.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) and "str" in (static_type(node.left), static_type(node.right)):
        return "str"
    return None


def _input_source(view: ProgramView, name: str) -> Optional[ast.Assign]:
    """The assignment `name = input(...)` when the value was never converted to a number."""
    for assign in view.assignments(name):
        v = assign.value
        if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id == "input":
            return assign
    return None


# ---------------------------------------------------------------- syntax errors

def _detect_syntax(f: Failure, err: ParsedError) -> Diagnosis:
    lines = f.code.splitlines()
    line = max(1, min(err.line_number, max(1, len(lines))))
    msg = err.message.lower()

    def row(n: int) -> str:
        return lines[n - 1].split("#", 1)[0].strip() if 0 < n <= len(lines) else ""

    def header_word(n: int) -> str:
        return re.split(r"[\s(:]", row(n), maxsplit=1)[0]

    here = row(line)
    if re.search(r"\w\s*(\+\+|--)\s*$", here):
        return Diagnosis("no_increment_operator", line, {"var": re.split(r"[+-]", here)[0].strip()})
    if here.startswith("else if"):
        return Diagnosis("else_if_spelling", line)
    if "&&" in here or "||" in here:
        return Diagnosis("symbol_logic_operator", line, {"symbol": "&&" if "&&" in here else "||"})
    if "indent" in msg:
        after = re.search(r"after (.+?) on line (\d+)", err.message)
        kind = "missing_indent" if after else ("extra_indent" if "unexpected indent" in msg else "uneven_indent")
        facts: Dict[str, Any] = {}
        if after:
            facts = {"header": after.group(1).replace("statement", "").replace("definition", "").replace("'", "").strip(), "header_line": int(after.group(2))}
        return Diagnosis(kind, line, facts)
    if re.match(r"^(if|elif|while)\b", here) and re.search(r"(?<![=!<>:])=(?!=)", here) and ("==" in msg or "invalid syntax" in msg):
        return Diagnosis("assign_in_condition", line, {"header": header_word(line)})
    if "expected ':'" in msg or (here.startswith(HEADERS) and not here.endswith(":") and "never closed" not in msg and "unterminated" not in msg and here.count("(") == here.count(")")):
        return Diagnosis("missing_colon", line, {"header": header_word(line)})
    if "unterminated" in msg:
        return Diagnosis("unclosed_text", line)
    if "never closed" in msg:
        symbol = err.message.split("'")[1] if "'" in err.message else "("
        return Diagnosis("unclosed_bracket", line, {"symbol": symbol})
    if "unmatched" in msg or "does not match" in msg:
        symbol = err.message.split("'")[1] if "'" in err.message else ")"
        return Diagnosis("extra_bracket", line, {"symbol": symbol})
    if "missing parentheses in call" in msg:
        return Diagnosis("print_without_brackets", line)
    if "forgot a comma" in msg:
        return Diagnosis("missing_comma", line)
    previous = next((n for n in range(line - 1, 0, -1) if row(n)), None)
    if previous and row(previous).startswith(HEADERS) and not row(previous).endswith(":"):
        return Diagnosis("missing_colon", previous, {"header": header_word(previous)})
    return Diagnosis("other_syntax", line, {"message": err.message}, confidence=0.7)


# ---------------------------------------------------------------- runtime errors

def _loop_limit(view: ProgramView, node: ast.AST, var: str) -> Dict[str, Any]:
    """Find the loop that controls `var` and describe where it stops."""
    for loop in view.enclosing(node, (ast.For, ast.While)):
        if isinstance(loop, ast.For) and isinstance(loop.target, ast.Name) and loop.target.id == var:
            facts: Dict[str, Any] = {"loop_line": loop.lineno, "loop_kind": "for"}
            it = loop.iter
            if isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == "range" and it.args:
                facts["limit"] = text(it.args[0] if len(it.args) == 1 else it.args[1])
            return facts
        if isinstance(loop, ast.While) and var in {n.id for n in ast.walk(loop.test) if isinstance(n, ast.Name)}:
            return {"loop_line": loop.lineno, "loop_kind": "while", "limit": text(loop.test)}
    return {}


def _detect_index(view: ProgramView, line: int, trace: Dict[str, Any]) -> Diagnosis:
    exprs = trace.get("exprs", {})
    best = None
    for sub in view.on_line(line, ast.Subscript):
        if isinstance(sub.slice, ast.Slice):
            continue
        base, index = text(sub.value), text(sub.slice)
        size = exprs.get(base, {}).get("size")
        value = exprs.get(index, {}).get("value")
        if size is not None and value is not None and re.fullmatch(r"-?\d+", value):
            if -size <= int(value) < size:
                continue  # this access was valid, so it is not the culprit
            best = (sub, base, index, size, int(value))
            break
        best = best or (sub, base, index, size, None)
    if best is None:
        pops = [c for c in view.on_line(line, ast.Call) if isinstance(c.func, ast.Attribute) and c.func.attr == "pop"]
        facts = {"coll": text(pops[0].func.value)} if pops else {}
        return Diagnosis("empty_collection" if pops else "index_other", line, facts)

    sub, base, index, size, value = best
    facts = {"coll": base, "index": index, "size": size, "size_text": items(size), "value": value}
    if size:
        facts["last"] = size - 1
    if size == 0:
        return Diagnosis("empty_collection", line, facts)
    node = sub.slice
    if index == f"len({base})":
        return Diagnosis("index_equals_length", line, facts)
    if isinstance(node, ast.Constant):
        return Diagnosis("fixed_index_too_large", line, facts)
    if isinstance(node, ast.BinOp) and isinstance(node.left, ast.Name) and isinstance(node.right, ast.Constant):
        loop = _loop_limit(view, sub, node.left.id)
        if loop:
            facts.update(loop, var=node.left.id, offset=node.right.value)
            return Diagnosis("neighbour_access", line, facts)
    if isinstance(node, ast.Name):
        loop = _loop_limit(view, sub, node.id)
        if loop:
            facts.update(loop, var=node.id)
            owner = next((n for n in view.enclosing(sub, ast.For) if n.lineno == loop["loop_line"]), None)
            removed = removes_from(view, owner, base) if owner else None
            if removed:
                return Diagnosis("changes_while_looping", removed, facts)
            start = _starts_at_size(view, node.id, base, loop["loop_line"])
            if start and value == size:
                return Diagnosis("starts_past_end", start, facts)
            return Diagnosis("loop_past_end", line, facts)
    return Diagnosis("index_other", line, facts)


def _starts_at_size(view: ProgramView, name: str, coll: str, loop_line: int) -> Optional[int]:
    """The line that sets the position to len(coll) before a loop that counts down."""
    before = [
        n for n in ast.walk(view.tree)
        if isinstance(n, ast.Assign) and n.lineno < loop_line and isinstance(n.targets[0], ast.Name) and n.targets[0].id == name
    ]
    last = max(before, key=lambda n: n.lineno, default=None)
    return last.lineno if last and text(last.value) == f"len({coll})" else None


def _none_origin(view: ProgramView, line: int, trace: Dict[str, Any]) -> Diagnosis:
    """Something was None: find the function without a return, or the method that returns nothing."""
    funcs = view.functions()
    names = [n.id for n in view.on_line(line, ast.Name)]
    calls = [c for c in view.on_line(line, ast.Call)]
    for name in names:
        for assign in view.assignments(name):
            if isinstance(assign.value, ast.Call):
                calls.append(assign.value)
    for call in calls:
        if isinstance(call.func, ast.Name) and call.func.id in funcs and not returns_value(funcs[call.func.id]):
            func = funcs[call.func.id]
            return Diagnosis("missing_return", func.lineno, {"func": func.name, "used_line": line})
        if isinstance(call.func, ast.Attribute) and call.func.attr in ("append", "sort", "reverse", "extend", "insert", "remove", "add", "update"):
            owner = view.parent.get(call)
            if isinstance(owner, ast.Assign):
                return Diagnosis("method_gives_none", owner.lineno, {"method": call.func.attr, "coll": text(call.func.value), "var": text(owner.targets[0]), "used_line": line})
        if isinstance(call.func, ast.Attribute) and call.func.attr == "get" and len(call.args) == 1:
            return Diagnosis("none_value", line, {"lookup": text(call), "key": f"`{text(call.args[0])}`", "owner": text(call.func.value)})
    none_vars = [k for k, v in trace.get("vars", {}).items() if v["type"] == "NoneType" and k in names]
    return Diagnosis("none_value", line, {"var": none_vars[0]} if none_vars else {}, confidence=0.9)


def _detect_type(view: ProgramView, line: int, message: str, trace: Dict[str, Any]) -> Diagnosis:
    exprs = trace.get("exprs", {})
    if "NoneType" in message:
        return _none_origin(view, line, trace)

    args = re.search(r"(?:(\w+)\.)?(\w+)\(\) (missing|takes) (.+)", message)
    if args:
        cls_name, name = args.group(1), args.group(2)
        func = next(
            (n for n in ast.walk(view.tree) if isinstance(n, ast.FunctionDef) and n.name == name
             and (not cls_name or getattr(class_of(view, n), "name", None) == cls_name)), None)
        called = cls_name if name == "__init__" and cls_name else name
        call = next((c for c in view.on_line(line, ast.Call) if text(c.func).split(".")[-1] == called), None)
        facts: Dict[str, Any] = {"func": called}
        if func:
            params = [a.arg for a in func.args.args]
            if class_of(view, func) and not func.decorator_list:
                if params[:1] not in (["self"], ["cls"]):
                    return Diagnosis("missing_self", func.lineno, {"func": name, "used_line": line})
                params = params[1:]
            facts.update(wanted=len(params), params=", ".join(params) or "none", def_line=func.lineno)
        facts["missing"] = re.findall(r"'(\w+)'", args.group(4)) if args.group(3) == "missing" else []
        if call:
            facts["given"] = len(call.args) + len(call.keywords)
        return Diagnosis("wrong_argument_count", line, facts)

    if "not callable" in message:
        kind = re.search(r"'(\w+)' object", message)
        names = [text(c.func) for c in view.on_line(line, ast.Call) if isinstance(c.func, (ast.Name, ast.Constant))]
        wanted = kind.group(1) if kind else None
        user_names = [n for n in names if n not in dir(builtins)] or names
        hit = next((n for n in names if exprs.get(n, {}).get("type") == wanted), user_names[0] if user_names else None)
        mistake = "round_brackets_for_index" if kind and kind.group(1) in ("list", "tuple", "dict", "str") and hit not in dir(builtins) else "not_a_function"
        return Diagnosis(mistake, line, {"name": hit, "type": kind.group(1) if kind else "value"})

    if "not iterable" in message:
        loop = next((n for n in ast.walk(view.tree) if isinstance(n, ast.For) and n.lineno == line), None)
        if loop:
            return Diagnosis("number_not_iterable", line, {"name": text(loop.iter), "var": text(loop.target), "value": exprs.get(text(loop.iter), {}).get("value")})

    if "indices must be integers" in message:
        for sub in view.on_line(line, ast.Subscript):
            info = exprs.get(text(sub.slice), {})
            if info.get("type") not in ("int", None) or not exprs:
                kind_found = re.search(r"not '?(\w+)'?$", message)
                return Diagnosis("index_not_whole_number", line, {"coll": text(sub.value), "index": text(sub.slice), "type": info.get("type") or (kind_found.group(1) if kind_found else "text"), "value": info.get("value")})

    if "does not support item" in message:
        subs = view.on_line(line, ast.Subscript)
        return Diagnosis("cannot_change", line, {"coll": text(subs[0].value) if subs else None, "type": {"str": "text", "tuple": "tuple"}.get(message.split("'")[1], message.split("'")[1])})
    if "can only concatenate list" in message or "'list' object is not iterable" in message or "object is not iterable" in message:
        for op in view.on_line(line, (ast.BinOp, ast.AugAssign)):
            left, right = (op.left, op.right) if isinstance(op, ast.BinOp) else (op.target, op.value)
            if isinstance(op.op, ast.Add) and exprs.get(text(left), {}).get("type") == "list":
                return Diagnosis("list_plus_item", line, {"coll": text(left), "item": text(right)})
    if "cannot unpack" in message:
        return _detect_unpack(view, line, message, trace)

    # Two operands whose types do not fit together. In `a + b + c` the innermost pair is calculated first.
    operations = view.on_line(line, (ast.BinOp, ast.Compare, ast.AugAssign))
    for op in reversed(operations):
        if isinstance(op, ast.Compare):
            left, right = op.left, op.comparators[0]
        elif isinstance(op, ast.AugAssign):
            left, right = op.target, op.value
        else:
            left, right = op.left, op.right
        lt = exprs.get(text(left), {}).get("type") or static_type(left)
        rt = exprs.get(text(right), {}).get("type") or static_type(right)
        if "str" in (lt, rt) and lt == rt:
            continue
        if exprs and "str" not in (lt, rt):
            continue
        if not exprs and lt is None and rt is None and len(operations) > 1 and op is not operations[0]:
            continue
        sides = [s for s in (left, right) if isinstance(s, ast.Name)]
        for side in sides:
            source = _input_source(view, side.id)
            if source and exprs.get(side.id, {}).get("type", "str") == "str" and not any(
                isinstance(n, ast.Constant) and isinstance(n.value, str) for n in ast.walk(op)
            ):
                return Diagnosis("input_is_text", source.lineno, {"var": side.id, "used_line": line, "value": exprs.get(side.id, {}).get("value")})
        text_side, other = (left, right) if lt == "str" or (lt is None and rt != "str") else (right, left)
        info = exprs.get(text(text_side), {})
        facts = {"text_part": text(text_side), "number_part": text(other), "value": info.get("value"), "number_type": exprs.get(text(other), {}).get("type")}
        if isinstance(text_side, ast.Name) and re.fullmatch(r"'-?\d+(\.\d+)?'", info.get("value") or ""):
            return Diagnosis("number_stored_as_text", line, {**facts, "var": text_side.id})
        return Diagnosis("text_plus_number", line, facts)
    return Diagnosis("type_other", line, {"message": message}, confidence=0.75)


def _detect_unpack(view: ProgramView, line: int, message: str, trace: Dict[str, Any]) -> Diagnosis:
    """`a, b = value` or `for a, b in values` where the number of parts differs."""
    facts: Dict[str, Any] = {"line": line}
    for n in ast.walk(view.tree):
        target = n.target if isinstance(n, ast.For) else n.targets[0] if isinstance(n, ast.Assign) else None
        if isinstance(target, ast.Tuple) and n.lineno == line:
            source = n.iter if isinstance(n, ast.For) else n.value
            info = trace.get("exprs", {}).get(text(source), {})
            facts.update(names=text(target).strip("()"), wanted=len(target.elts), coll=text(source), coll_type=info.get("type"),
                         kind="few" if "not enough" in message else "single" if "cannot unpack" in message else "many", loop=isinstance(n, ast.For))
    return Diagnosis("unpack_count", line, facts)


def _detect_value(view: ProgramView, line: int, message: str, trace: Dict[str, Any]) -> Optional[Diagnosis]:
    if "invalid literal" in message or "could not convert string to float" in message:
        return Diagnosis("bad_number_text", line, {"value": message.rsplit(": ", 1)[-1]})
    if "values to unpack" in message:
        return _detect_unpack(view, line, message, trace)
    if "not in list" in message or "not in tuple" in message or "substring not found" in message:
        for call in view.on_line(line, ast.Call):
            if isinstance(call.func, ast.Attribute) and call.func.attr in ("remove", "index") and call.args:
                part = _removes_a_part(view, call)
                if part:
                    return part
                return Diagnosis("value_not_found", line, {"coll": text(call.func.value), "item": text(call.args[0]), "method": call.func.attr})
    return None


def _removes_a_part(view: ProgramView, call: ast.Call) -> Optional[Diagnosis]:
    """`for s in students: if s["name"] == name: students.remove(name)`: the list holds records, not names."""
    coll, item = text(call.func.value), call.args[0]  # type: ignore[attr-defined]
    if call.func.attr != "remove" or not isinstance(item, ast.Name):  # type: ignore[attr-defined]
        return None
    for loop in view.enclosing(call, ast.For):
        if text(loop.iter) not in (coll, f"{coll}[:]", f"list({coll})") or not isinstance(loop.target, ast.Name):
            continue
        for test in (n.test for n in view.enclosing(call, ast.If)):
            if not (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)):
                continue
            sides = [test.left, test.comparators[0]]
            part = next((s for s in sides if isinstance(s, (ast.Subscript, ast.Attribute)) and text(s.value) == loop.target.id), None)
            if part is not None and any(text(s) == item.id for s in sides):
                return Diagnosis("removes_a_part", call.lineno, {
                    "coll": coll, "item": item.id, "suggested": loop.target.id, "loop_line": loop.lineno, "if_line": test.lineno})
    return None


def _detect_import(line: int, message: str) -> Diagnosis:
    names = re.findall(r"'([\w.]+)'", message)
    name = names[0] if names else ""
    known = module_names(names[1]) if len(names) > 1 else [m for m in sys.stdlib_module_names if not m.startswith("_")]
    close = difflib.get_close_matches(name, known, n=1, cutoff=0.55 if len(names) > 1 else 0.7)
    return Diagnosis("unknown_module", line, {"name": name, "suggested": close[0] if close else None})


def _not_stored(view: ProgramView, message: str) -> Optional[Diagnosis]:
    """`name = name` in a method: the value is never put on the object."""
    said = re.search(r"'(\w+)' object has no attribute '(\w+)'", message)
    cls = next((n for n in ast.walk(view.tree) if isinstance(n, ast.ClassDef) and said and n.name == said.group(1)), None)
    for node in ast.walk(cls) if cls else ():
        if isinstance(node, ast.Assign) and view.enclosing(node, (ast.FunctionDef,)) and text(node.targets[0]) == said.group(2):
            return Diagnosis("not_stored_on_object", node.lineno, {"name": said.group(2), "cls": cls.name})
    return None


def _skipped_block(view: ProgramView, name: str, line: int, func: Optional[ast.FunctionDef]) -> Optional[int]:
    """Line of the earlier if/for/while/try that alone gives `name` its value, when the program can skip it."""
    body = func.body if func else view.tree.body
    owner = next((s for s in body if s.lineno <= line <= (s.end_lineno or s.lineno)), None)
    earlier = body[: body.index(owner)] if owner else []
    makes = lambda s: any(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id == name for n in ast.walk(s))
    holders = [s for s in earlier if makes(s)]
    if holders and all(isinstance(s, (ast.If, ast.For, ast.While, ast.Try)) for s in holders):
        return holders[0].lineno
    return None


def _detect_name(view: ProgramView, line: int, message: str, unbound: bool) -> Diagnosis:
    found = re.search(r"'([^']+)'", message)
    name = found.group(1) if found else ""
    facts: Dict[str, Any] = {"name": name}
    func = view.function_at(line)
    accumulates = any(
        isinstance(n.target, ast.Name) and n.target.id == name for n in ast.walk(view.tree) if isinstance(n, ast.AugAssign)
    ) or any(name in {x.id for x in ast.walk(a.value) if isinstance(x, ast.Name)} for a in view.assignments(name))
    cls = class_of(view, func)
    if cls and func and not unbound:
        if name == "self" and [a.arg for a in func.args.args][:1] != ["self"]:
            return Diagnosis("missing_self", func.lineno, {"func": func.name, "used_line": line})
        if name in class_attributes(cls):
            return Diagnosis("missing_self_prefix", line, facts)
    skipped = _skipped_block(view, name, line, func)
    if skipped:
        return Diagnosis("not_always_assigned", line, {**facts, "branch_line": skipped})
    if unbound:
        top_level = {t.id for s in view.tree.body if isinstance(s, ast.Assign) for t in s.targets if isinstance(t, ast.Name)}
        facts.update(func=func.name if func else None, is_global=name in top_level)
        return Diagnosis("local_before_value", line, facts)
    if name in OTHER_LANGUAGE_NAMES:
        return Diagnosis("misspelled_name", line, {**facts, "suggested": OTHER_LANGUAGE_NAMES[name]})
    if name in MODULES:
        return Diagnosis("missing_import", line, facts)
    if name in view.bound_names():
        if accumulates:
            return Diagnosis("no_starting_value", line, facts)
        owners = [f for f in view.functions().values() if name in view.bound_names(f) and f is not func]
        if owners:
            return Diagnosis("name_in_other_function", line, {**facts, "func": owners[0].name})
        first = min((a.lineno for a in view.assignments(name)), default=None)
        return Diagnosis("used_before_assigned", line, {**facts, "assigned_line": first})
    scope = view.bound_names(func) if func else set()
    scope |= {n for s in view.tree.body for n in ([s.name] if isinstance(s, (ast.FunctionDef, ast.ClassDef)) else view.bound_names(s))}
    close = difflib.get_close_matches(name, sorted(scope - {name}), n=1, cutoff=0.6) or difflib.get_close_matches(
        name, [b for b in dir(builtins) if b[0].islower()], n=1, cutoff=0.75
    )
    if close:
        return Diagnosis("misspelled_name", line, {**facts, "suggested": close[0]})
    if accumulates:
        return Diagnosis("no_starting_value", line, facts)
    return Diagnosis("never_defined", line, facts)


def _detect_attribute(view: ProgramView, line: int, message: str, trace: Dict[str, Any]) -> Optional[Diagnosis]:
    found = re.search(r"'(\w+)' object has no attribute '(\w+)'", message)
    module = re.search(r"module '(\w+)' has no attribute '(\w+)'", message)
    if module:
        close_names = difflib.get_close_matches(module.group(2), module_names(module.group(1)), n=1, cutoff=0.55)
        return Diagnosis("unknown_method", line, {"type": "module", "method": module.group(2), "coll": module.group(1), "suggested": close_names[0] if close_names else None})
    if not found:
        return Diagnosis("type_other", line, {"message": message}, confidence=0.75)
    kind, attr = found.groups()
    if kind == "NoneType":
        return _none_origin(view, line, trace)
    owner = next((text(n.value) for n in view.on_line(line, ast.Attribute) if n.attr == attr), None)
    cls = getattr(builtins, kind, None)
    known = [m for m in dir(cls) if not m.startswith("_")] if cls else []
    own = next((n for n in ast.walk(view.tree) if isinstance(n, ast.ClassDef) and n.name == kind), None)
    known = sorted(class_attributes(own) - {attr}) if own else known
    close = METHOD_WORDS.get((kind, attr)) or next(iter(difflib.get_close_matches(attr, known, n=1, cutoff=0.6)), None)
    return Diagnosis("unknown_method", line, {"type": kind, "method": attr, "coll": owner, "suggested": close})


def _detect_key(view: ProgramView, line: int, message: str, trace: Dict[str, Any]) -> Diagnosis:
    facts: Dict[str, Any] = {"key": message.strip()}
    exprs = trace.get("exprs", {})
    for sub in view.on_line(line, ast.Subscript):
        info = exprs.get(text(sub.value), {})
        if exprs and (info.get("type") != "dict" or text(sub) in exprs):
            continue
        facts.update(coll=text(sub.value), index=text(sub.slice), size_text=items(info.get("size")))
        for assign in view.assignments(text(sub.value)):
            if isinstance(assign.value, ast.Dict):
                keys = [k.value for k in assign.value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]
                close = difflib.get_close_matches(facts["key"].strip("'\"").lower(), [k.lower() for k in keys], n=1, cutoff=0.7)
                if close and isinstance(sub.slice, ast.Constant):
                    facts["suggested"] = next(k for k in keys if k.lower() == close[0])
        break
    return Diagnosis("missing_key", line, facts)


def _forgotten_counter(view: ProgramView, line: int, op: ast.AST) -> Optional[Diagnosis]:
    """`total / count` where a loop adds to `total`, but nothing ever changes `count = 0`."""
    if not isinstance(op, ast.BinOp) or isinstance(op.op, ast.Mod) or not isinstance(op.right, ast.Name):
        return None
    name, scope = op.right.id, view.function_at(line) or view.tree
    nodes = list(ast.walk(scope))
    if any(isinstance(n, (ast.Global, ast.Nonlocal)) and name in n.names for n in nodes):
        return None
    stored = [n for n in nodes if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Store)]
    if len(stored) != 1:
        return None
    start, values = stored[0], None
    parent = view.parent[start]
    if isinstance(parent, ast.Assign):
        values = parent.value
    elif isinstance(parent, ast.Tuple) and isinstance(view.parent[parent], ast.Assign):
        right = view.parent[parent].value
        if isinstance(right, ast.Tuple) and len(right.elts) == len(parent.elts):
            values = right.elts[parent.elts.index(start)]
    if not isinstance(values, ast.Constant) or type(values.value) not in (int, float) or values.value != 0:
        return None
    divided = {n.id for n in ast.walk(op.left) if isinstance(n, ast.Name)}
    for n in sorted((n for n in nodes if isinstance(n, (ast.AugAssign, ast.Assign))), key=lambda n: n.lineno):
        if isinstance(n, ast.AugAssign):
            target, adds = n.target, isinstance(n.op, ast.Add)
        else:
            target, value = n.targets[0], n.value
            adds = isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add) and text(target) in (text(value.left), text(value.right))
        loops = [x for x in view.enclosing(n, (ast.For, ast.While)) if x.lineno > start.lineno]
        if adds and isinstance(target, ast.Name) and target.id in divided and loops and n.lineno < line and view.function_at(n.lineno) is view.function_at(line):
            return Diagnosis("counter_stays_zero", line, {
                "divisor": name, "total": target.id, "start_line": start.lineno, "used_line": line,
                "loop_line": loops[0].lineno, "adds_line": n.end_lineno or n.lineno,
            })
    return None


def _detect_division(view: ProgramView, line: int, trace: Dict[str, Any]) -> Diagnosis:
    exprs = trace.get("exprs", {})
    ops = [n for n in view.on_line(line, (ast.BinOp, ast.AugAssign)) if isinstance(n.op, (ast.Div, ast.FloorDiv, ast.Mod))]
    for op in ops:
        divisor = text(op.right if isinstance(op, ast.BinOp) else op.value)
        if not exprs or exprs.get(divisor, {}).get("value") in ("0", "0.0"):
            return _forgotten_counter(view, line, op) or Diagnosis("divide_by_zero", line, {"divisor": divisor})
    return Diagnosis("divide_by_zero", line, {})


def analyse_while(view: ProgramView, loop: ast.While) -> Optional[Diagnosis]:
    """Explain statically why a while loop cannot end, or None when nothing looks wrong."""
    body = [n for stmt in loop.body for n in ast.walk(stmt)]
    leaves = any(isinstance(n, (ast.Break, ast.Return)) for n in body)
    names = sorted({n.id for n in ast.walk(loop.test) if isinstance(n, ast.Name)} - set(dir(builtins)))
    if isinstance(loop.test, ast.Constant):
        return None if leaves else Diagnosis("no_way_out", loop.lineno, {"loop_line": loop.lineno})
    if not names:
        return None
    changed, steps = set(), {}
    for n in body:
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            changed.add(n.id)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name):
            changed.add(n.func.value.id)
        if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and isinstance(n.op, (ast.Add, ast.Sub)):
            steps[n.target.id] = (n, isinstance(n.op, ast.Add))
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.BinOp) and isinstance(n.value.op, (ast.Add, ast.Sub)) and isinstance(n.targets[0], ast.Name) and text(n.value.left) == n.targets[0].id:
            steps[n.targets[0].id] = (n, isinstance(n.value.op, ast.Add))
    var = loop.test.left.id if isinstance(loop.test, ast.Compare) and isinstance(loop.test.left, ast.Name) else names[0]
    facts = {"var": var, "loop_line": loop.lineno, "condition": text(loop.test)}
    if not (set(names) & changed):
        if leaves:
            return None
        for n in body:
            if isinstance(n, ast.Expr) and isinstance(n.value, ast.BinOp) and var in {x.id for x in ast.walk(n.value) if isinstance(x, ast.Name)}:
                return Diagnosis("result_thrown_away", n.lineno, {**facts, "expression": text(n.value)})
        return Diagnosis("counter_never_changes", loop.lineno, facts)
    if var in steps and isinstance(loop.test, ast.Compare):
        node, grows = steps[var]
        op = loop.test.ops[0]
        if (isinstance(op, (ast.Lt, ast.LtE)) and not grows) or (isinstance(op, (ast.Gt, ast.GtE)) and grows):
            return Diagnosis("moves_away", node.lineno, {**facts, "direction": "up" if grows else "down"})
    return None


def _detect_endless(view: ProgramView, trace: Dict[str, Any]) -> Diagnosis:
    loops = sorted((n for n in ast.walk(view.tree) if isinstance(n, ast.While)), key=lambda n: n.lineno)
    stopped = trace.get("stopped")
    if stopped:
        active = [n for n in loops if n.lineno <= stopped <= (n.end_lineno or n.lineno)]
        loops = active or loops
    result = next((d for d in (analyse_while(view, n) for n in loops) if d), None)
    if result is None:
        if not loops:
            return Diagnosis("too_slow", 1, {}, confidence=0.7)
        loop = loops[-1]
        names = sorted({n.id for n in ast.walk(loop.test) if isinstance(n, ast.Name)})
        result = Diagnosis("loop_never_ends", loop.lineno, {"loop_line": loop.lineno, "condition": text(loop.test), "var": names[0] if names else None}, confidence=0.9)
    seen = trace.get("loops", {}).get(str(result.facts.get("loop_line")), {})
    var = result.facts.get("var")
    if var and seen.get("last", {}).get(var):
        result.facts.update(first=seen["first"].get(var, {}).get("value"), latest=seen["last"][var].get("value"), passes=seen["passes"])
    return result


def detect_python(f: Failure, err: ParsedError, trace: Dict[str, Any]) -> Optional[Diagnosis]:
    """Return the exact mistake, or None when the program gives no evidence of one."""
    if not err.has_error:
        return None
    if err.error_type in ("SyntaxError", "IndentationError", "TabError"):
        return _detect_syntax(f, err)
    try:
        view = ProgramView(f.code)
    except (SyntaxError, ValueError):
        return None
    if err.error_type == "TimeoutError":
        return _detect_endless(view, trace)
    if trace and trace.get("error") != err.error_type:
        trace = {}  # the re-run behaved differently (e.g. random numbers), so its values prove nothing
    line = trace.get("line", err.line_number)
    kind, message = err.error_type, err.message
    if kind == "IndexError":
        return _detect_index(view, line, trace)
    if kind == "TypeError":
        return _detect_type(view, line, message, trace)
    if kind in ("NameError", "UnboundLocalError"):
        return _detect_name(view, line, message, kind == "UnboundLocalError")
    if kind == "AttributeError":
        return _not_stored(view, message) or _detect_attribute(view, line, message, trace)
    if kind == "KeyError":
        return _detect_key(view, line, message, trace)
    if kind == "ZeroDivisionError":
        return _detect_division(view, line, trace)
    if kind == "RecursionError":
        func = view.function_at(line)
        return Diagnosis("endless_recursion", func.lineno if func else line, {"func": func.name if func else None})
    if kind == "ValueError":
        return _detect_value(view, line, message, trace)
    if kind == "FileNotFoundError":
        name = re.search(r"'([^']+)'\s*$", message)
        return Diagnosis("missing_file", line, {"file": name.group(1) if name else None})
    if kind in ("ModuleNotFoundError", "ImportError"):
        return _detect_import(line, message)
    if kind == "EOFError":
        return Diagnosis("no_input", line)
    return None
