"""
Proposes one correction for an exact mistake (used only by hint level 5 and the leak check).

A proposal is never shown directly: engine.repair() runs or compiles it first.
"""

import ast
import builtins
import re
from typing import Callable, Dict, List, Optional

from app.categories import BugCategory
from app.diagnosis.c_family_detector import _enclosing_function, block_end, clean_lines
from app.diagnosis.catalogue import MISTAKES
from app.diagnosis.models import Diagnosis, Edit
from app.diagnosis.python_detector import ProgramView, returns_value, text
from app.rules.fixer import RuleBasedFixer

_fixer = RuleBasedFixer()


def _describe(old: str, new: str, line: int) -> str:
    return f"Line {line}: '{old.strip()}' -> '{new.strip()}'"


def _replace(code: str, line: int, new: str, note: Optional[str] = None) -> Optional[Edit]:
    lines = code.splitlines()
    if not 0 < line <= len(lines) or lines[line - 1] == new:
        return None
    old = lines[line - 1]
    lines[line - 1] = new
    return Edit("\n".join(lines) + ("\n" if code.endswith("\n") else ""), _describe(old, new, line), note)


def _named(edit: Optional[Edit], what: str) -> Optional[Edit]:
    """Put a plain description in front of the line difference."""
    if edit:
        edit.summary = f"{what}. {edit.summary}"
    return edit


def _insert(code: str, before: int, new: List[str], note: Optional[str] = None) -> Edit:
    lines = code.splitlines()
    lines[before - 1 : before - 1] = new
    return Edit("\n".join(lines) + ("\n" if code.endswith("\n") else ""), f"Added before line {before}: '{' / '.join(n.strip() for n in new)}'", note)


def _row(code: str, line: int) -> str:
    lines = code.splitlines()
    return lines[line - 1] if 0 < line <= len(lines) else ""


def _indent(row: str) -> str:
    return row[: len(row) - len(row.lstrip())]


def _split_comment(row: str, mark: str) -> tuple:
    """Split a trailing comment off, ignoring marks inside quotes."""
    quote = None
    for i, ch in enumerate(row):
        if quote:
            quote = None if ch == quote and row[i - 1] != "\\" else quote
        elif ch in "\"'":
            quote = ch
        elif row.startswith(mark, i):
            return row[:i].rstrip(), "  " + row[i:]
    return row.rstrip(), ""


# ---------------------------------------------------------------- both language families

def _colon(d: Diagnosis, code: str, lang: str) -> Optional[Edit]:
    body, comment = _split_comment(_row(code, d.line), "#")
    return _named(_replace(code, d.line, body + ":" + comment), "Added missing colon")


def _semicolon(d, code, lang):
    body, comment = _split_comment(_row(code, d.line), "//")
    return _named(_replace(code, d.line, body + ";" + comment), "Added missing semicolon")


def _close_bracket(d, code, lang):
    mark = "#" if lang == "python" else "//"
    body, comment = _split_comment(_row(code, d.line), mark)
    closing = {"(": ")", "[": "]", "{": "}"}.get(d.facts.get("symbol", "("), ")")
    tail = next((t for t in (" {", "{", ":", ";") if body.endswith(t)), "")
    return _replace(code, d.line, body[: len(body) - len(tail)] + closing + tail + comment)


def _extra_bracket(d, code, lang):
    row, symbol = _row(code, d.line), d.facts.get("symbol", ")")
    at = row.rfind(symbol)
    return _replace(code, d.line, row[:at] + row[at + 1 :]) if at >= 0 else None


def _close_text(d, code, lang):
    row = _row(code, d.line).rstrip()
    quote = next((q for q in ('"', "'") if row.count(q) % 2), None)
    if not quote:
        return None
    tail = re.search(r"[\s)\]:;,]*$", row).group(0)
    return _replace(code, d.line, row[: len(row) - len(tail)] + quote + tail)


def _equality(d, code, lang):
    return _replace(code, d.line, re.sub(r"(?<![=!<>:+\-*/])=(?!=)", "==", _row(code, d.line), count=1))


def _spelling(d, code, lang):
    name, good = d.facts.get("name"), d.facts.get("suggested")
    if not name or not good:
        return None
    return _replace(code, d.line, re.sub(rf"\b{re.escape(name)}\b", good, _row(code, d.line)))


# ---------------------------------------------------------------- Python

def _indentation(d, code, lang):
    lines = code.splitlines()
    row = _row(code, d.line)
    if d.mistake == "missing_indent":
        header = d.facts.get("header_line", d.line - 1)
        return _replace(code, d.line, _indent(_row(code, header)) + "    " + row.strip())
    above = next((n for n in range(d.line - 1, 0, -1) if lines[n - 1].strip()), None)
    if above is None:
        return _replace(code, d.line, row.strip())
    if d.mistake == "extra_indent":
        return _replace(code, d.line, _indent(lines[above - 1]) + row.strip())
    levels = {len(_indent(x)) for x in lines[: d.line - 1] if x.strip()}
    nearest = min(levels, key=lambda n: abs(n - len(_indent(row))))
    return _replace(code, d.line, " " * nearest + row.strip())


def _print_call(d, code, lang):
    m = re.match(r"^(\s*)print\s+(.+)$", _row(code, d.line).rstrip())
    return _replace(code, d.line, f"{m.group(1)}print({m.group(2)})") if m else None


def _comma(d, code, lang):
    row = _row(code, d.line)
    for m in re.finditer(r"(?<=[\w\"'\])])\s+(?=[\w\"'\[(])", row):
        edit = _replace(code, d.line, row[: m.start()] + ", " + row[m.end() :])
        try:
            ast.parse(edit.code if edit else "(")
            return edit
        except SyntaxError:
            continue
    return None


def _increment(d, code, lang):
    m = re.match(r"^(\s*)(.+?)\s*(\+\+|--)\s*$", _row(code, d.line))
    return _replace(code, d.line, f"{m.group(1)}{m.group(2)} {m.group(3)[0]}= 1") if m else None


def _elif(d, code, lang):
    return _replace(code, d.line, _row(code, d.line).replace("else if", "elif", 1))


def _logic_words(d, code, lang):
    return _replace(code, d.line, re.sub(r"\s*\|\|\s*", " or ", re.sub(r"\s*&&\s*", " and ", _row(code, d.line))))


def _starting_value(d, code, lang):
    name = d.facts.get("name")
    if not name:
        return None
    if lang == "java":
        for n, row in enumerate(code.splitlines(), 1):
            m = re.match(rf"^(\s*(\w+)\s+{re.escape(name)})\s*;", row)
            if m:
                zero = {"String": '""', "boolean": "false"}.get(m.group(2), "0")
                return _replace(code, n, f"{m.group(1)} = {zero};", f"`{name}` starts at {zero}.")
        return None
    view = ProgramView(code)
    func = view.function_at(d.line)
    if d.facts.get("is_global") and func:
        first = func.body[0].lineno
        return _insert(code, first, [_indent(_row(code, first)) + f"global {name}"], f"`{func.name}` should change the `{name}` that exists outside it.")
    node = next((n for n in ast.walk(view.tree) if isinstance(n, ast.stmt) and n.lineno == d.line), None)
    if node is None:
        return None
    loops = view.enclosing(node, (ast.For, ast.While))
    at = loops[-1].lineno if loops else d.line
    multiplies = isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Mult)
    uses_text = isinstance(node, ast.AugAssign) and any(isinstance(n, ast.Constant) and isinstance(n.value, str) for n in ast.walk(node.value))
    start = '""' if uses_text else ("1" if multiplies else "0")
    return _insert(code, at, [_indent(_row(code, at)) + f"{name} = {start}"], f"`{name}` starts at {start}.")


def _import(d, code, lang):
    return _insert(code, 1, [f"import {d.facts['name']}"])


def _use_result(d, code, lang):
    """A name lives in another function: use that function's returned value instead."""
    view = ProgramView(code)
    func, name = view.functions().get(d.facts.get("func", "")), d.facts["name"]
    if not func or not returns_value(func):
        return None
    for stmt in view.tree.body:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) and text(stmt.value.func) == func.name and stmt.lineno < d.line:
            return _replace(code, stmt.lineno, f"{name} = {_row(code, stmt.lineno).strip()}")
    return None


def _move_up(d, code, lang):
    """The creating line comes directly after the reading line: swap their order."""
    first = d.facts.get("assigned_line")
    if not first or first <= d.line:
        return None
    lines = code.splitlines()
    if _indent(lines[first - 1]) != _indent(lines[d.line - 1]):
        return None
    moved = lines.pop(first - 1)
    lines.insert(d.line - 1, moved)
    return Edit("\n".join(lines) + "\n", f"Moved line {first} ('{moved.strip()}') above line {d.line}")


def _method(d, code, lang):
    good = d.facts.get("suggested")
    return _replace(code, d.line, re.sub(rf"\.{d.facts['method']}\b", f".{good}", _row(code, d.line))) if good else None


def _wrap_text(d, code, lang):
    """Turn every part of a joined text that is not text yet into text."""
    part = d.facts.get("number_part")
    row = _row(code, d.line)
    if not part or part not in row:
        return None
    pattern = rf"(?<![\w.(]){re.escape(part)}(?![\w.(\[])" if re.match(r"^\w+$", part) else re.escape(part)
    matches = list(re.finditer(pattern, row)) or list(re.finditer(rf"\b{re.escape(part)}(?!\w)", row))
    if not matches:
        return None
    m = matches[-1]
    return _replace(code, d.line, row[: m.start()] + f"str({part})" + row[m.end() :])


def _to_number(d, code, lang):
    var, value = d.facts.get("var"), d.facts.get("value") or ""
    kind = "float" if "." in value else "int"
    if d.mistake == "input_is_text":
        row = _row(code, d.line)
        at = row.find("input(")
        depth, end = 0, None
        for i in range(at, len(row)):
            depth += (row[i] == "(") - (row[i] == ")")
            if row[i] == ")" and depth == 0:
                end = i + 1
                break
        return _replace(code, d.line, row[:at] + f"{kind}({row[at:end]})" + row[end:]) if at >= 0 and end else None
    return _replace(code, d.line, re.sub(rf"\b{re.escape(var)}\b(?!\s*=(?!=))", f"{kind}({var})", _row(code, d.line)))


def _square(d, code, lang):
    return _replace(code, d.line, re.sub(rf"\b{re.escape(d.facts['name'])}\(([^()]*)\)", rf"{d.facts['name']}[\1]", _row(code, d.line)))


def _whole_index(d, code, lang):
    index = d.facts["index"]
    row = _row(code, d.line)
    if d.facts.get("type") == "float":
        view = ProgramView(code)
        for assign in view.assignments(index):
            if "/" in text(assign.value):
                return _replace(code, assign.lineno, re.sub(r"(?<!/)/(?!/)", "//", _row(code, assign.lineno), count=1))
        if "/" in index:
            return _replace(code, d.line, re.sub(r"(?<!/)/(?!/)", "//", row, count=1))
    if re.match(r"^'-?\d+'$", d.facts.get("value") or ""):
        return _replace(code, d.line, row.replace(f"[{index}]", f"[int({index})]"))
    return None


def _use_range(d, code, lang):
    name = d.facts["name"]
    return _replace(code, d.line, re.sub(rf"\bin\s+{re.escape(name)}\s*:", f"in range({name}):", _row(code, d.line)))


def _key(d, code, lang):
    row, coll, index, good = _row(code, d.line), d.facts.get("coll"), d.facts.get("index"), d.facts.get("suggested")
    if not coll:
        return None
    if good:
        quote = '"' if f'"{d.facts["key"][1:-1]}"' in row else "'"
        return _replace(code, d.line, row.replace(f"{quote}{d.facts['key'][1:-1]}{quote}", f"{quote}{good}{quote}"))
    raw = re.search(rf"{re.escape(coll)}\[([^\]]+)\]", row)
    if not raw:
        return None
    adds = re.match(rf"^(\s*){re.escape(coll)}\[([^\]]+)\]\s*([+\-*])=\s*(.+)$", row)
    if adds:
        ws, key, op, value = adds.groups()
        return _replace(code, d.line, f"{ws}{coll}[{key}] = {coll}.get({key}, 0) {op} {value}", "A key that is not there yet starts at 0.")
    return _replace(code, d.line, row[: raw.start()] + f"{coll}.get({raw.group(1)})" + row[raw.end() :], "A missing key gives None instead of stopping the program.")


def _decimal(d, code, lang):
    row = _row(code, d.line)
    value = d.facts.get("value", "")
    if not re.match(r"^['\"]-?\d+\.\d+['\"]$", value):
        return None
    if lang == "python":
        return _replace(code, d.line, row.replace("int(", "float(", 1))
    changed = row.replace("Integer.parseInt(", "Double.parseDouble(", 1)
    return _replace(code, d.line, re.sub(r"^(\s*)int(\s+\w+\s*=)", r"\1double\2", changed))


def _keep_list(d, code, lang):
    row = _row(code, d.line)
    m = re.match(r"^(\s*)[\w.]+\s*=\s*(.+)$", row)
    if not m:
        return None
    if d.facts["method"] == "sort" and d.facts["var"] != d.facts["coll"]:
        return _replace(code, d.line, f"{m.group(1)}{d.facts['var']} = sorted({d.facts['coll']})")
    if d.facts["var"] == d.facts["coll"]:
        return _replace(code, d.line, m.group(1) + m.group(2))
    return None


def _loop_stop(d, code, lang):
    """Make the loop stop at the last valid position."""
    at, coll, var = d.facts["loop_line"], d.facts["coll"], d.facts["var"]
    row, offset = _row(code, at), d.facts.get("offset", 0)
    if lang != "python":
        m = re.search(rf"\b{var}\s*(<=|<)\s*([^;]+);", row)
        if not m:
            return None
        size = re.search(rf"{re.escape(coll)}\s*\.(length\(\)|length|size\(\))", row)
        if size:
            limit = f"{coll}.{size.group(1)}"
        elif lang == "java":
            limit = f"{coll}.length()" if f"{coll}.charAt" in _row(code, d.line) else (f"{coll}.size()" if f"{coll}.get" in _row(code, d.line) else f"{coll}.length")
        elif re.search(rf"vector<[^>]*>[\s&]*{re.escape(coll)}|string[\s&]+{re.escape(coll)}", code):
            limit = f"{coll}.size()"
        elif not offset and m.group(1) == "<=":
            limit = m.group(2).strip()  # plain C++ array: keep the student's own size, exclude the end
        else:
            limit = m.group(2).strip()
        if offset and lang == "cpp" and limit.endswith("size()"):
            return _replace(code, at, row[: m.start()] + f"{var} + {offset} < {limit};" + row[m.end() :])
        return _replace(code, at, row[: m.start()] + f"{var} < {limit}{f' - {offset}' if offset else ''};" + row[m.end() :])
    if d.facts.get("loop_kind") == "while":
        return _replace(code, at, row.replace("<=", "<", 1)) if not offset else None
    view = ProgramView(code)
    loop = next((n for n in ast.walk(view.tree) if isinstance(n, ast.For) and n.lineno == at), None)
    if loop is None or not isinstance(loop.iter, ast.Call):
        return None
    args = [text(a) for a in loop.iter.args]
    index = 0 if len(args) == 1 else 1
    args[index] = f"len({coll})" + (f" - {offset}" if offset else "")
    return _replace(code, at, re.sub(r"\brange\(.*\)(\s*:)", lambda m: f"range({', '.join(args)}){m.group(1)}", row))


def _guard_empty(d, code, lang):
    coll = d.facts.get("coll")
    if not coll or not re.match(r"^\w+$", coll):
        return None
    if lang == "python":
        view = ProgramView(code)
        func = view.function_at(d.line)
        if func and coll in {a.arg for a in func.args.args}:
            first = func.body[0].lineno
            pad = _indent(_row(code, first))
            return _insert(code, first, [f"{pad}if not {coll}:", f"{pad}    return None"], f"When `{coll}` is empty, `{func.name}` gives back None.")
        row = _row(code, d.line)
        pad = _indent(row)
        if not row.rstrip().endswith(":"):
            lines = code.splitlines()
            lines[d.line - 1 : d.line] = [f"{pad}if {coll}:", "    " + row]
            return Edit("\n".join(lines) + "\n", f"Line {d.line} now runs only when `{coll}` has items", f"Nothing happens when `{coll}` is empty.")
        return None
    if lang == "java":
        row = _row(code, d.line)
        size = f"{coll}.length()" if f"{coll}.charAt" in row else f"{coll}.size()" if f"{coll}.get" in row else f"{coll}.length"
    else:
        size = f"{coll}.size()"
    return _only_if(code, d.line, f"{size} > 0", f"Line {d.line} now runs only when `{coll}` has items", f"Nothing happens when `{coll}` is empty.")


def _only_if(code: str, line: int, condition: str, summary: str, note: str) -> Optional[Edit]:
    """Java/C++: put one complete statement inside an if block."""
    row = _row(code, line)
    if not re.match(r"^\s*(System\.out|std::cout|cout|printf|\w+\s*\(|[\w.\[\]]+\s*[+\-*/]?=)", row) or not row.rstrip().endswith(";"):
        return None  # a declaration inside a block would disappear for the lines below
    pad, lines = _indent(row), code.splitlines()
    lines[line - 1 : line] = [f"{pad}if ({condition}) {{", "    " + row, f"{pad}}}"]
    return Edit("\n".join(lines) + "\n", summary, note)


def _last_item(d, code, lang):
    return _replace(code, d.line, _row(code, d.line).replace(d.facts["index"], d.facts["index"] + " - 1", 1))


def _shift_index(d, code, lang):
    if d.facts.get("value") != d.facts.get("size") or not d.facts.get("size"):
        return None
    index = d.facts["index"]
    new = re.sub(rf"({re.escape(d.facts['coll'])}\s*(?:\[|\.\w+\()\s*){index}(\s*[\])])", rf"\g<1>{int(index) - 1}\g<2>", _row(code, d.line))
    return _replace(code, d.line, new, "You wanted the last item, and counted the positions from 1.")


def _guard_zero(d, code, lang):
    divisor = d.facts.get("divisor")
    row = _row(code, d.line)
    if not divisor or divisor in ("0", "0.0"):
        return None
    if lang == "python":
        m = re.match(r"^(\s*(?:return\s+|\w+\s*=\s*))(.+?)(\s*#.*)?$", row)
        if m:
            return _replace(code, d.line, f"{m.group(1)}{m.group(2)} if {divisor} != 0 else 0{m.group(3) or ''}", f"The result is 0 when `{divisor}` is 0.")
        pad = _indent(row)
        lines = code.splitlines()
        if row.rstrip().endswith(":"):
            return None
        lines[d.line - 1 : d.line] = [f"{pad}if {divisor} != 0:", "    " + row]
        return Edit("\n".join(lines) + "\n", f"Line {d.line} now runs only when `{divisor}` is not 0", f"The step is skipped when `{divisor}` is 0.")
    if re.match(r"^\s*(System\.out|std::cout|cout|printf)", row):
        return _only_if(code, d.line, f"{divisor} != 0", f"Line {d.line} now runs only when `{divisor}` is not 0", f"Nothing is printed when `{divisor}` is 0.")
    m = re.match(r"^(\s*(?:return\s+|(?:\w+\s+)?\w+\s*=\s*))(.+);\s*$", row)
    return _replace(code, d.line, f"{m.group(1)}({divisor} != 0) ? {m.group(2)} : 0;", f"The result is 0 when `{divisor}` is 0.") if m else None


def _return_result(d, code, lang):
    if lang != "python":
        lines = clean_lines(code)
        _, start = _enclosing_function(lines, d.line)
        end = block_end(lines, start)
        body = lines[start : end - 1]
        names = [m.group(1) for r in body for m in [re.match(r"^\s*(?:[\w:<>\[\]]+\s+)?(\w+)\s*[+\-*/]?=(?!=)", r)] if m]
        inner = next((m.group(1) for r in reversed(body) for m in [re.search(r"\breturn\s+(\w+);", r)] if m), None)
        name = names[-1] if names else inner
        if not name or f"return {name};" in body[-1]:
            return None
        return _insert(code, end, [_indent(_row(code, end)) + f"    return {name};"])
    view = ProgramView(code)
    func = view.functions().get(d.facts.get("func") or "")
    if func is None:
        return None
    last = func.body[-1]
    if isinstance(last, ast.Expr) and isinstance(last.value, ast.Call) and text(last.value.func) == "print" and len(last.value.args) == 1:
        row = _row(code, last.lineno)
        return _replace(code, last.lineno, f"{_indent(row)}return {text(last.value.args[0])}", f"`{func.name}` should give its result back instead of printing it.")
    if isinstance(last, ast.Expr) and last.lineno == last.end_lineno and not isinstance(last.value, ast.Call):
        row = _row(code, last.lineno)
        return _replace(code, last.lineno, _indent(row) + "return " + row.strip())
    names = [n.id for s in func.body for n in ast.walk(s) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]
    loop_vars = {n.target.id for n in ast.walk(func) if isinstance(n, ast.For) and isinstance(n.target, ast.Name)}
    top = [t.id for s in func.body for t in (s.targets if isinstance(s, ast.Assign) else [s.target] if isinstance(s, ast.AugAssign) else []) if isinstance(t, ast.Name)]
    choice = top or [n for n in names if n not in loop_vars]
    if not choice:
        return None
    pad = _indent(_row(code, func.body[0].lineno))
    lines = code.splitlines()
    lines.insert(last.end_lineno or last.lineno, f"{pad}return {choice[-1]}")
    return Edit("\n".join(lines) + "\n", f"Added 'return {choice[-1]}' at the end of '{func.name}'")


def _store_result(d, code, lang):
    row = _row(code, d.line)
    return _replace(code, d.line, f"{_indent(row)}{d.facts['var']} = {row.strip()}")


def _move_counter(d, code, lang):
    var, condition, at = d.facts["var"], d.facts.get("condition", ""), d.facts["loop_line"]
    m = re.search(rf"\b{re.escape(var)}\b\s*(<=|<|>=|>)", condition)
    if not m:
        return None
    sign = "+" if "<" in m.group(1) else "-"
    if lang == "python":
        view = ProgramView(code)
        loop = next(n for n in ast.walk(view.tree) if isinstance(n, ast.While) and n.lineno == at)
        pad = _indent(_row(code, loop.body[0].lineno))
        end = loop.body[-1].end_lineno or loop.body[-1].lineno
        return _insert(code, end + 1, [f"{pad}{var} {sign}= 1"], f"`{var}` changes by 1 in each round.")
    row = _row(code, at)
    if re.search(r"\bfor\s*\(", row):
        return _replace(code, at, re.sub(r";\s*\)", f"; {var}{sign}{sign})", row))
    end = block_end(clean_lines(code), at)
    return _insert(code, end, [_indent(_row(code, end)) + f"    {var}{sign}{sign};"], f"`{var}` changes by 1 in each round.")


def _turn_around(d, code, lang):
    row, up = _row(code, d.line), d.facts.get("direction") == "up"
    old, new = ("+", "-") if up else ("-", "+")
    var = re.escape(d.facts["var"])
    for pattern, repl in (
        (rf"\b{var}\s*{re.escape(old * 2)}", f"{d.facts['var']}{new * 2}"),
        (rf"{re.escape(old * 2)}\s*{var}\b", f"{new * 2}{d.facts['var']}"),
        (rf"\b{var}\s*{re.escape(old)}=", f"{d.facts['var']} {new}="),
        (rf"\b{var}\s*=\s*{var}\s*{re.escape(old)}", f"{d.facts['var']} = {d.facts['var']} {new}"),
    ):
        changed = re.sub(pattern, repl, row, count=1)
        if changed != row:
            return _replace(code, d.line, changed)
    return None


def _quote_word(d, code, lang):
    """A lone unknown word that is only printed was most likely meant as text."""
    name, row = d.facts.get("name", ""), _row(code, d.line)
    new = re.sub(rf"((?:print|println)\(\s*|cout\s*<<\s*){re.escape(name)}(\s*(?:\)|;|<<))", rf'\g<1>"{name}"\g<2>', row)
    if not name or new == row or len(re.findall(rf"\b{re.escape(name)}\b", code)) != 1:
        return None
    return _replace(code, d.line, new, f"You wanted to print the word {name}. If it should be a variable, create it above this line instead.")


def _free_builtin(d, code, lang):
    """A variable hides a built-in function: rename the variable and keep the calls."""
    name = d.facts.get("name") or ""
    if name not in dir(builtins):
        return None
    pattern = re.compile(rf"(?<![\w.'\"]){re.escape(name)}\b(?!\s*\()")
    lines = code.splitlines()
    changed = [n for n, r in enumerate(lines, 1) if pattern.search(r)]
    if not changed:
        return None
    new = [pattern.sub(f"{name}_value", r) for r in lines]
    return Edit("\n".join(new) + "\n", f"Renamed the variable '{name}' to '{name}_value' on line(s) {', '.join(map(str, changed))}")


def _reachable_end(d, code, lang):
    """`x != limit` can be jumped over; compare in the direction of travel instead."""
    var, at = d.facts.get("var"), d.facts.get("loop_line")
    row = _row(code, at) if at else ""
    if not var or not re.search(rf"\b{re.escape(var)}\s*!=", row):
        return None
    up = re.search(rf"\b{re.escape(var)}\s*(\+=|=\s*{re.escape(var)}\s*\+)", code)
    down = re.search(rf"\b{re.escape(var)}\s*(-=|=\s*{re.escape(var)}\s*-)", code)
    if bool(up) == bool(down):
        return None
    return _replace(code, at, row.replace("!=", "<" if up else ">", 1), f"The loop should stop as soon as `{var}` reaches or passes the limit.")


# ---------------------------------------------------------------- Java / C++ only

def _brace(d, code, lang):
    missing = code.count("{") - code.count("}")
    if missing != 1:
        return None
    return Edit(code.rstrip() + "\n}\n", "Added the missing closing brace at the end of the file", "The block that was left open is the outermost one.")


def _stream(d, code, lang):
    fixed = _fixer.generate_fix(code, BugCategory.SYNTAX_ERROR, d.line, {}, language="cpp")
    return Edit(fixed.fixed_code, fixed.diff_summary or "") if fixed.can_fix and fixed.fixed_code else None


def _std(d, code, lang):
    name = d.facts["name"]
    header = {"cout": "iostream", "cin": "iostream", "endl": "iostream", "string": "string", "getline": "string", "vector": "vector", "map": "map", "sort": "algorithm", "max": "algorithm", "min": "algorithm"}[name]
    if f"#include <{header}>" not in code:
        return _insert(code, 1, [f"#include <{header}>"])
    lines = code.splitlines()
    after = max(n for n, r in enumerate(lines, 1) if r.strip().startswith("#include"))
    return _insert(code, after + 1, ["using namespace std;"])


def _declare(d, code, lang):
    row = _row(code, d.line)
    value = row.split("=", 1)[1].strip().rstrip(";")
    text_type = "String" if lang == "java" else "std::string"
    kind = text_type if value.startswith('"') else "double" if re.fullmatch(r"-?\d+\.\d+", value) else "int"
    return _replace(code, d.line, f"{_indent(row)}{kind} {row.strip()}", f"`{d.facts['name']}` should hold a {kind}.")


def _fit_type(d, code, lang):
    row = _row(code, d.line)
    if d.facts.get("from_type") == "text":
        m = re.match(r'^(\s*)(?:int|double|float|long)(\s+\w+\s*=\s*)"(-?\d+(?:\.\d+)?)";', row)
        if m:
            return _replace(code, d.line, row.replace(f'"{m.group(3)}"', m.group(3)))
        kind = "String" if lang == "java" else "std::string"
        new = re.sub(r"^(\s*)(?:int|double|float|long|char|boolean|bool)(\s+\w+\s*=)", rf"\1{kind}\2", row)
        return _replace(code, d.line, new, f"The variable should hold text.")
    if d.facts.get("to_type") == "text" and lang == "java":
        m = re.match(r"^(\s*String\s+\w+\s*=\s*)(.+);\s*$", row)
        return _replace(code, d.line, f"{m.group(1)}String.valueOf({m.group(2)});") if m else None
    return None


def _wider(d, code, lang):
    return _replace(code, d.line, re.sub(r"\b(int|long|float)\b", d.facts["from_type"], _row(code, d.line), count=1))


def _loop_body(d, code, lang):
    return _replace(code, d.line, re.sub(r"\)\s*;\s*(\{?)\s*$", lambda m: ") " + m.group(1) if m.group(1) else ")", _row(code, d.line).rstrip()))


_PROPOSERS: Dict[str, Callable[[Diagnosis, str, str], Optional[Edit]]] = {
    "missing_colon": _colon, "missing_semicolon": _semicolon, "unclosed_bracket": _close_bracket,
    "extra_bracket": _extra_bracket, "unclosed_text": _close_text, "assign_in_condition": _equality,
    "missing_indent": _indentation, "extra_indent": _indentation, "uneven_indent": _indentation,
    "print_without_brackets": _print_call, "missing_comma": _comma, "no_increment_operator": _increment,
    "else_if_spelling": _elif, "symbol_logic_operator": _logic_words, "stream_gap": _stream,
    "unmatched_brace": _brace, "misspelled_name": _spelling, "no_starting_value": _starting_value,
    "local_before_value": _starting_value, "missing_import": _import, "name_in_other_function": _use_result,
    "used_before_assigned": _move_up, "missing_std": _std, "missing_type": _declare, "unknown_method": _method,
    "text_plus_number": _wrap_text, "number_stored_as_text": _to_number, "input_is_text": _to_number,
    "round_brackets_for_index": _square, "index_not_whole_number": _whole_index, "number_not_iterable": _use_range,
    "missing_key": _key, "bad_number_text": _decimal, "method_gives_none": _keep_list,
    "wrong_value_type": _fit_type, "loses_decimals": _wider, "loop_past_end": _loop_stop,
    "neighbour_access": _loop_stop, "empty_collection": _guard_empty, "index_equals_length": _last_item,
    "fixed_index_too_large": _shift_index, "divide_by_zero": _guard_zero, "missing_return": _return_result,
    "result_thrown_away": _store_result, "counter_never_changes": _move_counter, "moves_away": _turn_around,
    "empty_loop_body": _loop_body, "never_defined": _quote_word, "not_a_function": _free_builtin,
    "loop_never_ends": _reachable_end,
}


def propose(diagnosis: Diagnosis, code: str, language: str) -> Optional[Edit]:
    """One candidate correction for this mistake, or None when only the student can decide."""
    make = _PROPOSERS.get(diagnosis.mistake)
    if make:
        try:
            edit = make(diagnosis, code, language)
            if edit and edit.code != code:
                return edit
        except (KeyError, ValueError, SyntaxError, IndexError, AttributeError, TypeError, StopIteration):
            pass
    if diagnosis.mistake in ("other_syntax", "index_other"):  # fall back to the older rule base
        fixed = _fixer.generate_fix(code, MISTAKES[diagnosis.mistake].category, diagnosis.line, dict(diagnosis.facts), language)
        if fixed.can_fix and fixed.fixed_code and fixed.fixed_code != code:
            return Edit(fixed.fixed_code, fixed.diff_summary or "")
    return None
