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
    start = row.rindex(quote) + 1
    others = "\n".join(r for n, r in enumerate(code.splitlines(), 1) if n != d.line)
    # `"Hello << name` or `"Hello + name)`: the text ends before the sign that joins it to a value
    sign = {"cpp": "<<", "java": r"\+", "python": r"\+|,"}[lang]
    for joined in re.finditer(rf"( ?)({sign})\s*([A-Za-z_]\w*)?", row[start:]):
        name, at = joined.group(3), start + joined.start()
        is_value = bool(name) and bool(re.search(rf"\b{name}\b", others)) and name != "endl"
        if lang != "cpp" and not is_value:
            continue  # part of the text, as in "bread + butter"
        # The space before the sign belongs to the text, or the value would be glued to the last word.
        # Python's comma prints a space by itself.
        space = " " if is_value and joined.group(1) and joined.group(2) != "," and row[start:at].strip() else ""
        assumption = f"`{name}` is the value from your program, not part of the text." if lang != "cpp" else None
        if space:
            assumption = f"There should be a space between the text and `{name}`. If not, remove it inside the quotes."
        return _replace(code, d.line, row[:at] + space + quote + row[at:], assumption)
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
    if lang == "java":
        return _insert(code, 1, [f"import java.util.{d.facts['name']};"])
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
    if lang == "cpp":
        head = re.match(r"^\s*([\w:<>& ]+\([^{;]*\))\s*\{?.*$", _row(code, first))
        _, start = _enclosing_function(clean_lines(code), d.line)
        return _insert(code, start, [head.group(1).strip() + ";"], "This line announces the function. Moving the whole function above `main` works too.") if head else None
    lines = code.splitlines()
    if _indent(lines[first - 1]) != _indent(lines[d.line - 1]):
        return None
    moved = lines.pop(first - 1)
    lines.insert(d.line - 1, moved)
    return Edit("\n".join(lines) + "\n", f"Moved line {first} ('{moved.strip()}') above line {d.line}")


def _method(d, code, lang):
    good = d.facts.get("suggested")
    return _replace(code, d.line, re.sub(rf"\.{d.facts['method']}\b", f".{good}", _row(code, d.line))) if good else None


def _swap(code: str, node: ast.AST, new: str, note: Optional[str] = None) -> Optional[Edit]:
    """Replace one single-line expression, using its exact place in the source."""
    if node.lineno != node.end_lineno:
        return None
    row = _row(code, node.lineno).encode()
    return _replace(code, node.lineno, (row[: node.col_offset] + new.encode() + row[node.end_col_offset :]).decode(), note)


def _source(code: str, node: ast.AST) -> str:
    return ast.get_source_segment(code, node) or text(node)


def _wrap_text(d, code, lang):
    """Turn the part of a joined text that is not text yet into text."""
    part, view = d.facts.get("number_part"), ProgramView(code)
    spots = [
        n for n in view.on_line(d.line, ast.expr)
        if text(n) == part and isinstance(view.parent.get(n), (ast.BinOp, ast.AugAssign, ast.Compare))
    ]
    return _swap(code, max(spots, key=lambda n: n.col_offset), f"str({_source(code, spots[-1])})") if spots else None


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


def _start_at_last(d, code, lang):
    size = f"len({d.facts['coll']})"
    return _replace(code, d.line, _row(code, d.line).replace(size, f"{size} - 1", 1))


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


def _count_items(d, code, lang):
    """Count next to the line that adds, so a value that is skipped is not counted either."""
    n, name = d.facts["adds_line"], d.facts["divisor"]
    row, note = _row(code, n), f"`{name}` goes up by 1 each time line {n} adds something to `{d.facts['total']}`."
    if lang == "python":
        if re.match(r"^\s*(for|while|if|elif|else)\b.*:\s*\S", row):  # everything on one line
            body, comment = _split_comment(row, "#")
            return _replace(code, n, f"{body}; {name} += 1{comment}", note)
        start = next(x.lineno for x in ast.walk(ast.parse(code)) if isinstance(x, (ast.Assign, ast.AugAssign)) and x.end_lineno == n)
        new = f"{_indent(_row(code, start))}{name} += 1"
    else:
        lines = clean_lines(code)
        before = next((x.rstrip() for x in reversed(lines[: n - 1]) if x.strip()), "")
        total = re.escape(d.facts["total"])
        add = re.search(rf"\b{total}\s*(?:\+=|=\s*{total}\s*\+)[^;]*;", row)
        if lines[n - 1].strip() != add.group(0) or not before.endswith(("{", "}", ";", ":")):  # the loop has no braces yet
            return _replace(code, n, f"{row[: add.start()]}{{ {add.group(0)} {name}++; }}{row[add.end():]}", note)
        new = f"{_indent(row)}{name}++;"
    edit = _insert(code, n + 1, [new], note)
    edit.summary = f"Added after line {n}: '{new.strip()}'"
    return edit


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


def _counts_by_one(var: str, up: bool, body: str, before: str) -> bool:
    """Does the program show that `var` goes through the numbers one by one?

    Every step ends the loop, so a run cannot tell `cells = cells / 2` from `cells = cells - 1`.
    Without a sign in the code, the size of the step is the student's decision.
    """
    name = re.escape(var)
    if re.search(rf"(?:\[|\.(?:get|at|charAt)\()\s*{name}\s*[\])]", body):
        return True  # a position in a list or text
    body = re.sub(r"\"[^\"{]*\"|'[^'{]*'", "", body)  # a word in printed text is not the variable
    used = bool(re.search(rf"\b{name}\b", body))
    # `steps++` beside it: then the rounds are counted there, and `var` probably changes in another way
    other_counter = bool(re.search(r"\+\+|\+=\s*1\b|\b(\w+)\s*=\s*\1\s*\+\s*1\b", body))
    if up:
        starts = re.findall(rf"\b{name}\s*=\s*(-?[\d.]+)", before)
        return used or starts[-1:] in (["0"], ["1"]) and not other_counter
    # Going down, a number is often divided: halving, or taking off its last digit
    divided = re.search(rf"\b{name}\s*(?:%|/)", body)
    return used and not divided and not other_counter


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
        rows = code.splitlines()
        if not _counts_by_one(var, sign == "+", "\n".join(rows[at:end]), "\n".join(rows[: at - 1])):
            return None
        return _insert(code, end + 1, [f"{pad}{var} {sign}= 1"], f"`{var}` changes by 1 in each round.")
    row = _row(code, at)
    if re.search(r"\bfor\s*\(", row):
        return _replace(code, at, re.sub(r";\s*\)", f"; {var}{sign}{sign})", row))
    rows = clean_lines(code)
    end = block_end(rows, at)
    if not _counts_by_one(var, sign == "+", "\n".join(rows[at : end - 1]), "\n".join(rows[: at - 1])):
        return None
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
    """Close the block that its indentation shows to be open, or the outermost one."""
    if code.count("{") - code.count("}") != 1:
        return None
    lines, opened = clean_lines(code), []
    for n, row in enumerate(lines, 1):
        body = row.strip()
        if opened and body and len(_indent(row)) <= opened[-1] and not body.startswith("}"):
            pad = " " * opened[-1]
            return _insert(code, n, [f"{pad}}}"], "The place follows from your indentation.")
        if opened and body.startswith("}") and len(_indent(row)) < opened[-1]:
            return _insert(code, n, [" " * opened[-1] + "}"], "The place follows from your indentation.")
        for ch in body:
            if ch == "{":
                opened.append(len(_indent(row)))
            elif ch == "}" and opened:
                opened.pop()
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


def _value_before_block(d, code, lang):
    """Give the name a value that also exists when the block is skipped."""
    at, name = d.facts["branch_line"], d.facts["name"]
    return _insert(code, at, [_indent(_row(code, at)) + f"{name} = None"], f"`{name}` is None when no part of the block on line {at} gives it a value. Choose another starting value if that suits your program better.")


# ---------------------------------------------------------------- classes, calls and values

def _self_parameter(d, code, lang):
    return _replace(code, d.line, re.sub(r"(\bdef\s+\w+\s*\()\s*(\)?)", lambda m: m.group(1) + ("self)" if m.group(2) else "self, "), _row(code, d.line), count=1))


def _self_prefix(d, code, lang):
    view, name = ProgramView(code), d.facts["name"]
    func = view.function_at(d.line)
    spots = [n for n in ast.walk(func) if isinstance(n, ast.Name) and n.id == name] if func else []
    edit = None
    for node in sorted(spots, key=lambda n: (n.lineno, n.col_offset), reverse=True):
        code = (edit := _swap(code, node, f"self.{name}") or edit).code
    return edit


def _store_on_object(d, code, lang):
    view = ProgramView(code)
    node = next((n for n in view.on_line(d.line, ast.Assign) if text(n.targets[0]) == d.facts["name"]), None)
    return _swap(code, node.targets[0], f"self.{d.facts['name']}") if node else None


ZERO = {"int": "0", "long": "0", "double": "0.0", "float": "0", "boolean": "false", "bool": "false", "char": "'a'", "String": '""', "string": '""', "std::string": '""'}


def _arguments(d, code, lang):
    """Give a call as many values as its function needs."""
    note = "The added value is only an example. Replace it with the value you want."
    if lang != "python":
        func, types, given = d.facts["func"], d.facts["types"], d.facts["given"]
        row = _row(code, d.line)
        call = re.search(rf"\b{re.escape(func)}\s*\(([^()]*)\)", row)
        if not call:
            return None
        args = [a.strip() for a in call.group(1).split(",") if a.strip()]
        if given > len(types):
            args, note = args[: len(types)], f"`{func}` has no place for the removed value."
        else:
            args += [ZERO[t.replace("const ", "").rstrip("& ")] for t in types[given:]]
        return _replace(code, d.line, row[: call.start(1)] + ", ".join(args) + row[call.end(1) :], note)
    view, name = ProgramView(code), d.facts["func"]
    call = next(c for c in view.on_line(d.line, ast.Call) if text(c.func).split(".")[-1] == name)
    args = [_source(code, a) for a in call.args] + [f"{k.arg}={_source(code, k.value)}" for k in call.keywords]
    if d.facts.get("missing"):
        func = next(n for n in ast.walk(view.tree) if isinstance(n, ast.FunctionDef) and n.lineno == d.facts["def_line"])
        counted = {
            x.id for n in ast.walk(func) for x in ast.walk(n) if isinstance(x, ast.Name)
            and isinstance(n, (ast.BinOp, ast.AugAssign, ast.Compare)) and not any(isinstance(c, ast.Constant) and isinstance(c.value, str) for c in ast.walk(n))
        } | {x.id for n in ast.walk(func) if isinstance(n, ast.Call) and text(n.func) == "range" for x in ast.walk(n) if isinstance(x, ast.Name)}
        args += ["1" if p in counted else repr(p) for p in d.facts["missing"]]
        note = f"The value for {', '.join(f'`{p}`' for p in d.facts['missing'])} is only an example. Replace it with the value you want."
    else:
        args, note = args[: d.facts["wanted"]], f"`{name}` has no place for the removed value."
    return _swap(code, call, f"{_source(code, call.func)}({', '.join(args)})", note)


def _changeable(d, code, lang):
    """Tuples and text cannot be changed in place: use a list, or build a new text."""
    view, coll = ProgramView(code), d.facts.get("coll") or ""
    if d.facts.get("type") == "tuple":
        for assign in reversed(view.assignments(coll)):
            if isinstance(assign.value, ast.Tuple) and assign.lineno <= d.line:
                inner = _source(code, assign.value).strip()
                return _swap(code, assign.value, "[" + (inner[1:-1] if inner.startswith("(") else inner).rstrip(", ") + "]", f"`{coll}` is now a list, because a list can change.")
        return None
    row = _row(code, d.line)
    m = re.match(rf"^(\s*){re.escape(coll)}\[(.+?)\]\s*=\s*(.+)$", row)
    if d.facts.get("type") != "text" or not m or not coll:
        return None
    ws, at, new = m.groups()
    after = str(int(at) + 1) if at.isdigit() else f"{at} + 1"
    return _replace(code, d.line, f"{ws}{coll} = {coll}[:{at}] + {new} + {coll}[{after}:]")


def _walk_backwards(d, code, lang):
    at, coll = d.facts["loop_line"], d.facts["coll"]
    row = _row(code, at)
    new = re.sub(rf"\brange\(\s*(?:0\s*,\s*)?len\({re.escape(coll)}\)\s*\)", f"range(len({coll}) - 1, -1, -1)", row)
    return _replace(code, at, new, "The loop now starts at the last item, so a removed item cannot move the ones still to come.")


def _unpack(d, code, lang):
    row, coll, names = _row(code, d.line), d.facts.get("coll"), d.facts.get("names")
    if not coll:
        return None
    if d.facts.get("coll_type") == "dict" and d.facts.get("loop") and d.facts["wanted"] == 2:
        return _replace(code, d.line, re.sub(rf"\bin\s+{re.escape(coll)}\s*:", f"in {coll}.items():", row))
    if d.facts["kind"] == "single" and d.facts.get("loop") and d.facts["wanted"] == 2:
        return _replace(code, d.line, re.sub(rf"\bin\s+{re.escape(coll)}\s*:", f"in enumerate({coll}):", row), "The first name counts the rounds and the second one holds the item.")
    if d.facts["kind"] == "many" and names in row:
        return _replace(code, d.line, row.replace(names, f"{names}, *rest", 1), "`rest` collects the values that have no name of their own yet.")
    return None


def _statement(view: ProgramView, line: int) -> Optional[ast.stmt]:
    return next((n for n in ast.walk(view.tree) if isinstance(n, ast.stmt) and n.lineno == line), None)


def _guard_file(d, code, lang):
    """Run everything that needs the file only when the file can be opened."""
    view = ProgramView(code)
    node = _statement(view, d.line)
    if node is None:
        return None
    block = next(b for b in (getattr(view.parent[node], k, None) for k in ("body", "orelse")) if b and node in b)
    end, lines = block[-1].end_lineno or d.line, code.splitlines()
    pad, name = _indent(_row(code, d.line)), d.facts.get("file") or "The file"
    lines[d.line - 1 : end] = [f"{pad}try:"] + ["    " + r if r.strip() else r for r in lines[d.line - 1 : end]] + [f"{pad}except FileNotFoundError:", f'{pad}    print("{name} was not found")']
    return Edit("\n".join(lines) + "\n", f"The lines from {d.line} on now run only when '{name}' can be opened", f"Your program prints a message when the file is missing. To read it, put {name} in the folder the program runs in.")


def _remove_record(d: Diagnosis, code: str, language: str) -> Optional[Edit]:
    lines = code.splitlines()
    old = lines[d.line - 1]
    new = re.sub(rf"\.remove\(\s*{re.escape(d.facts['item'])}\s*\)", f".remove({d.facts['suggested']})", old, count=1)
    lines[d.line - 1] = new
    return Edit("\n".join(lines), f"Line {d.line}: '{old.strip()}' -> '{new.strip()}'") if new != old else None


def _only_when_there(d, code, lang):
    coll, item, row = d.facts.get("coll"), d.facts.get("item"), _row(code, d.line)
    pad = _indent(row)
    if d.facts.get("method") == "remove" and row.strip().startswith(f"{coll}.remove"):
        lines = code.splitlines()
        lines[d.line - 1 : d.line] = [f"{pad}if {item} in {coll}:", "    " + row]
        return Edit("\n".join(lines) + "\n", f"Line {d.line} now runs only when {item} is in `{coll}`", f"Nothing happens when {item} is not there.")
    m = re.match(r"^(\s*\w+\s*=\s*)([\w.]+\.index\(.+\))\s*$", row)
    return _replace(code, d.line, f"{m.group(1)}{m.group(2)} if {item} in {coll} else -1", f"The position is -1 when {item} is not there.") if m else None


def _module(d, code, lang):
    name, good = d.facts.get("name"), d.facts.get("suggested")
    if not good:
        return None
    lines = code.splitlines()
    changed = [n for n, r in enumerate(lines, 1) if re.search(rf"\b{re.escape(name)}\b", r)]
    new = re.sub(rf"\b{re.escape(name)}\b", good, code)
    return Edit(new, f"Line(s) {', '.join(map(str, changed))}: '{name}' -> '{good}'")


def _list_item(d, code, lang):
    view, item = ProgramView(code), d.facts["item"]
    for op in view.on_line(d.line, (ast.BinOp, ast.AugAssign)):
        right = op.right if isinstance(op, ast.BinOp) else op.value
        if text(right) == item:
            return _swap(code, right, f"[{_source(code, right)}]")
    return None


def _number_or_default(d, code, lang):
    """Text that is no number at all: keep the program alive and use 0 instead."""
    edit = _decimal(d, code, lang)
    if edit:
        return edit
    row, note = _row(code, d.line), "The value is 0 when the text is not a number."
    pad, lines = _indent(row), code.splitlines()
    if lang == "python":
        m = re.match(r"^\s*(\w+)\s*=\s*(?:int|float)\(.+\)\s*$", row)
        new = [f"{pad}try:", "    " + row, f"{pad}except ValueError:", f"{pad}    {m.group(1)} = 0"] if m else None
    else:
        m = re.match(r"^\s*(int|double|long)\s+(\w+)\s*=\s*(.*parse\w+\(.+\));\s*$", row)
        new = [f"{pad}{m.group(1)} {m.group(2)} = 0;", f"{pad}try {{", f"{pad}    {m.group(2)} = {m.group(3)};", f"{pad}}} catch (NumberFormatException e) {{", f'{pad}    System.out.println("That is not a number");', f"{pad}}}"] if m else None
    if not new:
        return None
    lines[d.line - 1 : d.line] = new
    return Edit("\n".join(lines) + "\n", f"Line {d.line} now copes with text that is not a number", note)


def _simple_case(d, code, lang):
    """A function that calls itself needs an input it can answer directly."""
    if lang != "python":
        return None
    view = ProgramView(code)
    func = next((n for n in ast.walk(view.tree) if isinstance(n, ast.FunctionDef) and n.lineno == d.line), None)
    if func is None or not func.args.args:
        return None
    calls = [n for n in ast.walk(func) if isinstance(n, ast.Call) and text(n.func) == func.name and n.args]
    params = [a.arg for a in func.args.args]
    if not calls:
        return None
    first = func.body[0]
    if any(isinstance(s, ast.If) and any(isinstance(n, ast.Return) for n in ast.walk(s)) for s in func.body):
        same = next((c for c in calls if [text(a) for a in c.args] == params), None)
        return _swap(code, same.args[0], f"{params[0]} - 1", f"Each call now works on a smaller `{params[0]}`.") if same and len(params) == 1 else None
    name = next((p for p, a in zip(params, calls[0].args) if text(a) != p), None)
    if name is None:
        return None
    step = calls[0].args[params.index(name)]
    returned = next((n.value for n in ast.walk(func) if isinstance(n, ast.Return) and n.value is not None), None)
    joins_text = any(isinstance(c.args[params.index(name)], ast.Constant) and isinstance(c.args[params.index(name)].value, str)
                     for c in ast.walk(view.tree) if isinstance(c, ast.Call) and text(c.func) == func.name and len(c.args) > params.index(name) and c not in calls)
    has_text = returned is not None and any(isinstance(n, ast.Constant) and isinstance(n.value, str) for n in ast.walk(returned))
    multiplies = isinstance(returned, ast.BinOp) and isinstance(returned.op, ast.Mult)
    if isinstance(step, ast.Subscript):
        test, answer = f"not {name}", '""' if joins_text or has_text else "1" if multiplies else "0"
    elif len(calls) > 1:
        test, answer = f"{name} <= 1", name
    elif multiplies:
        test, answer = f"{name} <= {'1' if text(returned.left) == name or text(returned.right) == name else '0'}", "1"
    else:
        test, answer = f"{name} <= 0", '""' if has_text else "0"
    pad = _indent(_row(code, first.lineno))
    return _insert(code, first.lineno, [f"{pad}if {test}:", f"{pad}    return" + (f" {answer}" if returned is not None else "")], f"`{func.name}` answers {answer if returned is not None else 'nothing'} directly when `{test}`.")


def _fit_operation(d, code, lang):
    message, view = d.facts.get("message", ""), ProgramView(code) if lang == "python" else None
    if view is None:
        return None
    for call in view.on_line(d.line, ast.Call):
        if "has no len()" in message and text(call.func) == "len":
            return _swap(code, call.args[0], f"str({_source(code, call.args[0])})", "You wanted to count the digits of the number.")
        if "unsupported operand" in message and "'str'" in message and text(call.func) == "sum" and isinstance(call.args[0], ast.Name):
            return _swap(code, call.args[0], f"int(x) for x in {call.args[0].id}", "Every text in the list is a whole number.")
    if "'int' object is not subscriptable" in message:
        spot = next((n for n in view.on_line(d.line, ast.Subscript) if isinstance(n.value, ast.Name)), None)
        return _swap(code, spot.value, f"str({spot.value.id})", "You wanted one digit of the number.") if spot else None
    return None


def _guard_null(d, code, lang):
    var = d.facts.get("var")
    if not var:
        return None
    return _only_if(code, d.line, f"{var} != null", f"Line {d.line} now runs only when `{var}` holds a value", f"Nothing happens when `{var}` is null. If it should hold a value, give it one above this line.")


def _static(d, code, lang):
    name = d.facts["name"]
    for n, row in enumerate(code.splitlines(), 1):
        m = re.match(rf"^(\s*(?:(?:public|private|protected)\s+)?)([\w<>\[\]]+\s+{re.escape(name)}\s*[(=;].*)$", row)
        if m and not m.group(2).startswith(("return", "static")):
            return _replace(code, n, f"{m.group(1)}static {m.group(2)}")
    return None


def _variable(d, code, lang):
    word, name = "final" if lang == "java" else "const", d.facts["name"]
    for n, row in enumerate(code.splitlines(), 1):
        if re.search(rf"\b{word}\b.*\b{re.escape(name)}\s*[=;,)]", row):
            return _replace(code, n, re.sub(rf"\b{word}\s+", "", row, count=1), f"`{name}` is meant to change.")
    return None


def _declare_once(d, code, lang):
    name = re.escape(d.facts["name"])
    return _replace(code, d.line, re.sub(rf"^(\s*)[\w:<>\[\]]+\s+({name}\s*=)", r"\1\2", _row(code, d.line)))


def _keep_value(d, code, lang):
    """`total + n` becomes `total = total + n`."""
    row, mark = _row(code, d.line), "#" if lang == "python" else "//"
    _, comment = _split_comment(row, mark)
    end = "" if lang == "python" else ";"
    return _replace(code, d.line, f"{_indent(row)}{d.facts['var']} = {d.facts['new_value']}{end}{comment}")


def _fill_list(d, code, lang):
    """Only when a line of the loop names the item: otherwise the student must decide what belongs in the list."""
    row = _row(code, d.facts["item_line"])
    return _replace(code, d.facts["item_line"], f"{_indent(row)}{d.facts['coll']}.append({d.facts['item']})")


def _real_start(d, code, lang):
    return _replace(code, d.line, d.facts["new_row"])


def _drop_semicolon(d, code, lang):
    body, comment = _split_comment(_row(code, d.line), "//")
    return _replace(code, d.line, body.rstrip().rstrip(";").rstrip() + comment)


def _leave_switch(d, code, lang):
    lines, ends = code.splitlines(), d.facts["ends"]
    for label, last in reversed(ends):  # from the bottom up, so the line numbers above stay correct
        inside = _indent(lines[last - 1]) if last != label else _indent(lines[label - 1]) + "    "
        lines.insert(last, inside + "break;")
    where = ", ".join(str(last) for _, last in ends)
    return Edit("\n".join(lines) + "\n", f"Added 'break;' after line{'s' if len(ends) > 1 else ''} {where}")


def _step_every_round(d, code, lang):
    lines = code.splitlines()
    step = lines.pop(d.line - 1).strip()
    lines.insert(d.facts["to_line"] - 1, " " * d.facts["pad"] + step)
    return Edit("\n".join(lines) + "\n", f"Moved '{step}' from line {d.line} out of the `if`, to the end of the loop", f"`{d.facts['var']}` changes in every round, not only when `{d.facts['check']}` is true.")


def _double_quotes(d, code, lang):
    return _replace(code, d.line, re.sub(r"'([^'\\]{2,})'", r'"\1"', _row(code, d.line)))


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
    "missing_key": _key, "bad_number_text": _number_or_default, "method_gives_none": _keep_list,
    "wrong_value_type": _fit_type, "loses_decimals": _wider, "loop_past_end": _loop_stop, "starts_past_end": _start_at_last,
    "neighbour_access": _loop_stop, "empty_collection": _guard_empty, "index_equals_length": _last_item,
    "fixed_index_too_large": _shift_index, "divide_by_zero": _guard_zero, "counter_stays_zero": _count_items, "missing_return": _return_result,
    "result_thrown_away": _store_result, "counter_never_changes": _move_counter, "moves_away": _turn_around,
    "empty_loop_body": _loop_body, "never_defined": _quote_word, "not_a_function": _free_builtin,
    "loop_never_ends": _reachable_end, "not_stored_on_object": _store_on_object, "not_always_assigned": _value_before_block, "missing_self": _self_parameter, "missing_self_prefix": _self_prefix,
    "wrong_argument_count": _arguments, "cannot_change": _changeable, "changes_while_looping": _walk_backwards,
    "unpack_count": _unpack, "missing_file": _guard_file, "value_not_found": _only_when_there, "removes_a_part": _remove_record, "unknown_module": _module,
    "list_plus_item": _list_item, "endless_recursion": _simple_case, "type_other": _fit_operation, "none_value": _guard_null,
    "needs_static": _static, "changes_constant": _variable, "declared_twice": _declare_once, "quote_kind": _double_quotes,
    "value_not_stored": _keep_value, "result_ignored": _keep_value, "unused_answer": _keep_value, "never_filled": _fill_list,
    "extreme_start": _real_start, "stray_semicolon": _drop_semicolon, "missing_break": _leave_switch, "step_in_condition": _step_every_round,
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
