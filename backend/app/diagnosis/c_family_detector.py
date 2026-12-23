"""Finds the exact mistake in a failing Java or C++ program from compiler/runtime messages and its source."""

import difflib
import re
from typing import Any, Dict, List, Optional, Tuple

from app.diagnosis.models import Diagnosis, Failure
from app.diagnosis.python_detector import items
from app.parser.python_parser import ParsedError

IDENT = r"[A-Za-z_]\w*"
SIZE_CALL = r"\.(?:length\(\)|length|size\(\))"
TYPES = r"(?:int|double|float|long|short|char|boolean|bool|String|string|std::string|auto|size_t|var)"
DECLARED = re.compile(rf"\b(?:{TYPES}|[A-Z]\w*(?:<[^>]*>)?|(?:std::)?vector<[^>]*>)(?:\s*\[\s*\])?[\s&*]+({IDENT})")
# Names beginners bring from another language, or type with the wrong capital letters
OTHER_NAMES = {
    "java": {"string": "String", "system": "System", "bool": "boolean", "Int": "int", "Double": "double", "integer": "int", "scanner": "Scanner", "math": "Math", "println": "System.out.println", "print": "System.out.print", "len": "length"},
    "cpp": {"String": "string", "boolean": "bool", "Cout": "cout", "Cin": "cin", "Endl": "endl", "integer": "int", "null": "nullptr", "println": "printf"},
}
JAVA_UTIL = {"Scanner", "ArrayList", "List", "HashMap", "Map", "HashSet", "Set", "Arrays", "Random", "Collections", "LinkedList", "Queue", "Stack"}
JAVA_METHODS = ["println", "print", "printf", "length", "charAt", "equals", "substring", "toUpperCase", "toLowerCase", "size", "add", "get", "remove", "contains", "indexOf", "nextInt", "nextLine", "parseInt", "valueOf", "sqrt", "pow", "abs", "max", "min"]
STD_NAMES = {"cout", "cin", "endl", "string", "vector", "sort", "max", "min", "getline", "map"}


def clean_lines(code: str) -> List[str]:
    """Source lines without // comments (line numbers are preserved)."""
    return [line.split("//", 1)[0] if '"' not in line.split("//", 1)[0] or line.split("//", 1)[0].count('"') % 2 == 0 else line for line in code.splitlines()]


def previous_code_line(lines: List[str], line: int) -> int:
    n = line - 1
    while n > 0 and not lines[n - 1].strip():
        n -= 1
    return n


def needs_semicolon(row: str) -> bool:
    row = row.strip()
    return bool(row) and not row.startswith(("#", "@")) and not row.endswith((";", "{", "}", ":", ",", "(", "&&", "||", "+", "<<", ">>")) and not re.match(
        r"^(if|for|while|else|switch|class|public class)\b", row
    )


def block_end(lines: List[str], start: int) -> int:
    """1-based line of the brace closing the block opened on `start` (or the next line)."""
    depth, opened = 0, False
    for n in range(start, len(lines) + 1):
        depth += lines[n - 1].count("{") - lines[n - 1].count("}")
        opened = opened or "{" in lines[n - 1]
        if opened and depth <= 0:
            return n
    return len(lines)


def for_loops(lines: List[str]) -> List[Dict[str, Any]]:
    found = []
    for n, row in enumerate(lines, 1):
        m = re.search(rf"\bfor\s*\(([^;]*);\s*({IDENT})\s*(<=|<|>=|>|!=)\s*([^;]+);\s*([^)]*)\)", row)
        if m:
            found.append({"line": n, "end": block_end(lines, n) if "{" in "".join(lines[n - 1 : n + 1]) else n + 1, "var": m.group(2), "op": m.group(3), "limit": m.group(4).strip(), "step": m.group(5).strip()})
    return found


def _bounds(f: Failure) -> Dict[str, Any]:
    """Index and size reported by the JVM or by std::vector::at."""
    for pattern in (r"Index (-?\d+) out of bounds for length (\d+)", r"which is (\d+)\) >= this->size\(\) \(which is (\d+)\)", r"index (\d+),? length (\d+)"):
        m = re.search(pattern, f.error_text, re.IGNORECASE)
        if m:
            size = int(m.group(2))
            return {"value": int(m.group(1)), "size": size, "size_text": items(size), "last": size - 1 if size else None}
    return {}


def _detect_index(f: Failure, lines: List[str], line: Optional[int]) -> Optional[Diagnosis]:
    facts = _bounds(f)
    access = re.compile(rf"({IDENT})\s*(?:\[\s*([^\]]+?)\s*\]|\.(?:at|get|charAt)\(\s*((?:[^()]|\(\))+?)\s*\))")
    rows = [line] if line else range(1, len(lines) + 1)
    loops = for_loops(lines)
    spare = None
    for n in rows:
        if re.search(rf"\bnew\s+\w+\s*\[|^\s*{TYPES}\s+\w+\s*\[\s*\d*\s*\]", lines[n - 1]) and not line:
            continue
        for m in access.finditer(lines[n - 1]):
            coll, index = m.group(1), (m.group(2) or m.group(3)).strip()
            here = {**facts, "coll": coll, "index": index}
            if facts.get("size") == 0:
                return Diagnosis("empty_collection", n, here)
            if re.fullmatch(re.escape(coll) + SIZE_CALL, index):
                return Diagnosis("index_equals_length", n, here)
            if index.isdigit():
                if facts.get("value") == int(index):
                    return Diagnosis("fixed_index_too_large", n, here)
                continue
            loop = next((x for x in reversed(loops) if x["line"] <= n <= x["end"] and re.search(rf"\b{x['var']}\b", index)), None)
            if not loop:
                continue
            here.update(var=loop["var"], loop_line=loop["line"], loop_kind="for", limit=loop["limit"])
            offset = re.fullmatch(rf"{loop['var']}\s*\+\s*(\d+)", index)
            if offset and (facts or loop["op"] == "<" and re.search(SIZE_CALL + "$", loop["limit"])):
                return Diagnosis("neighbour_access", n, {**here, "offset": int(offset.group(1))})
            if index == loop["var"] and (facts or loop["op"] == "<="):
                return Diagnosis("loop_past_end", n, here)
            spare = spare or Diagnosis("index_other", n, here, confidence=0.7)
    if spare is None and line:
        spare = Diagnosis("index_other", line, facts)
    return spare


def analyse_loops(lines: List[str]) -> Optional[Diagnosis]:
    """Explain why a Java/C++ loop cannot end."""
    for n, row in enumerate(lines, 1):
        m = re.search(r"\bwhile\s*\((.+)\)\s*(\{|;|$)", row)
        if not m or row.strip().startswith("}"):
            continue
        condition, end = m.group(1).strip(), block_end(lines, n)
        body = "\n".join(lines[n:end])
        if m.group(2) == ";":
            return Diagnosis("empty_loop_body", n, {"loop_line": n, "condition": condition})
        if condition in ("true", "1"):
            if not re.search(r"\b(break|return)\b", body):
                return Diagnosis("no_way_out", n, {"loop_line": n})
            continue
        names = [x for x in re.findall(IDENT, condition) if x not in ("length", "size")]
        if not names:
            continue
        var = names[0]
        facts = {"var": var, "loop_line": n, "condition": condition}
        writes = rf"(?:\+\+|--)\s*(?:{'|'.join(names)})\b|\b(?:{'|'.join(names)})\s*(?:\+\+|--|[-+*/%]?=(?!=)|>>)|>>\s*(?:{'|'.join(names)})\b|\b(?:{'|'.join(names)})\.\w+\("
        if not re.search(writes, body):
            if not re.search(r"\b(break|return)\b", body):
                return Diagnosis("counter_never_changes", n, facts)
            continue
        op = re.search(rf"\b{var}\s*(<=|<|>=|>)", condition)
        up = re.search(rf"\+\+\s*{var}\b|\b{var}\s*(?:\+\+|\+=)|\b{var}\s*=\s*{var}\s*\+", body)
        down = re.search(rf"--\s*{var}\b|\b{var}\s*(?:--|-=)|\b{var}\s*=\s*{var}\s*-", body)
        if op and ((op.group(1) in ("<", "<=") and down and not up) or (op.group(1) in (">", ">=") and up and not down)):
            step = up or down
            at = n + 1 + body[: step.start()].count("\n")
            return Diagnosis("moves_away", at, {**facts, "direction": "up" if up else "down"})
    for loop in for_loops(lines):
        down = "--" in loop["step"] or "-=" in loop["step"]
        up = "++" in loop["step"] or "+=" in loop["step"]
        if (loop["op"] in ("<", "<=") and down) or (loop["op"] in (">", ">=") and up):
            return Diagnosis("moves_away", loop["line"], {"var": loop["var"], "loop_line": loop["line"], "condition": f"{loop['var']} {loop['op']} {loop['limit']}", "direction": "up" if up else "down"})
        if not loop["step"]:
            return Diagnosis("counter_never_changes", loop["line"], {"var": loop["var"], "loop_line": loop["line"], "condition": f"{loop['var']} {loop['op']} {loop['limit']}"})
    return None


def _detect_name(f: Failure, lines: List[str], line: int) -> Diagnosis:
    m = re.search(r"symbol:\s*(variable|method|class)\s+(\w+)", f.error_text) or re.search(r"['‘](?P<n>[\w:]+)['’]\s+(?:was\s+)?not\s+declared", f.error_text)
    name = "" if not m else (m.group("n") if "n" in m.groupdict() else m.group(2))
    facts: Dict[str, Any] = {"name": name}
    if f.language == "java" and name in JAVA_UTIL:
        return Diagnosis("missing_import", line, facts)
    if name in OTHER_NAMES[f.language]:
        return Diagnosis("misspelled_name", line, {**facts, "suggested": OTHER_NAMES[f.language][name]})
    if f.language == "cpp" and name in STD_NAMES:
        return Diagnosis("missing_std", line, facts)
    declared: Dict[str, int] = {}
    for n, row in enumerate(lines, 1):
        for d in DECLARED.finditer(row):
            declared.setdefault(d.group(1), n)
        for extra in re.finditer(rf",\s*({IDENT})\s*(?=[,;=])", row):
            if re.match(rf"\s*(?:final\s+)?{TYPES}\b", row):
                declared.setdefault(extra.group(1), n)
    functions = {m.group(1): n for n, row in enumerate(lines, 1) for m in [re.match(rf"^\s*(?:(?:public|private|protected|static)\s+)*[\w:<>\[\]]+\s+({IDENT})\s*\([^;]*$", row)] if m and m.group(1) not in ("if", "for", "while", "switch", "main")}
    if f.language == "cpp" and functions.get(name, 0) > line:
        return Diagnosis("used_before_assigned", line, {**facts, "assigned_line": functions[name]})
    if m and m.groupdict().get("n") is None and m.group(1) == "method":
        near = difflib.get_close_matches(name, sorted(functions) + JAVA_METHODS, n=1, cutoff=0.7)
        if near:
            return Diagnosis("misspelled_name", line, {**facts, "suggested": near[0]})
    for known, at in functions.items():
        declared.setdefault(known, at)
    if name in declared and name not in functions:
        mistake = "used_before_assigned" if declared[name] > line else "name_in_other_block"
        return Diagnosis(mistake, line, {**facts, "assigned_line": declared[name]})
    close = difflib.get_close_matches(name, sorted(declared), n=1, cutoff=0.6)
    if not close and f.language == "cpp":
        close = difflib.get_close_matches(name, sorted(STD_NAMES), n=1, cutoff=0.75)
    if close:
        return Diagnosis("misspelled_name", line, {**facts, "suggested": close[0]})
    if re.search(rf"^\s*{re.escape(name)}\s*=[^=]", lines[line - 1]):
        return Diagnosis("missing_type", line, facts)
    return Diagnosis("never_defined", line, facts)


def _enclosing_function(lines: List[str], line: int) -> Tuple[Optional[str], int]:
    signature = re.compile(rf"^\s*(?:(?:public|private|protected|static)\s+)*(?:{TYPES}|[\w:<>\[\]]+)\s+({IDENT})\s*\([^;]*$")
    for n in range(min(line, len(lines)), 0, -1):
        m = signature.match(lines[n - 1])
        if m and m.group(1) not in ("if", "for", "while", "switch"):
            return m.group(1), n
    return None, line


def _loop_end(lines: List[str], start: int) -> int:
    """Last line of the loop that begins on `start`, with or without braces."""
    for n in range(start, len(lines) + 1):
        row = lines[n - 1].strip()
        if "{" in row:
            return block_end(lines, n)
        if row.endswith(";"):
            return n
    return len(lines)


def forgotten_counter(lines: List[str], line: int) -> Optional[Diagnosis]:
    """`total / count` on this line, where a loop adds to `total`, but nothing ever changes `count = 0`."""
    _, first = _enclosing_function(lines, line)
    body = range(first, block_end(lines, first) + 1)
    for m in re.finditer(rf"/\s*(?:\(\s*\w+\s*\)\s*)?({IDENT})\b(?!\s*[(\[.])", lines[line - 1]):
        name = m.group(1)
        change = re.compile(rf"\b{name}\s*(?:[-+*/%]?=(?!=)|\+\+|--)|(?:\+\+|--|>>|&)\s*{name}\b")
        changes = [n for n in body for _ in change.finditer(lines[n - 1])]
        if len(changes) != 1 or not re.search(rf"\b{name}\s*=\s*0(?:\.0)?\s*[;,]", lines[changes[0] - 1]):
            continue
        divided = set(re.findall(IDENT, lines[line - 1][: m.start()]))
        loops = [(n, _loop_end(lines, n)) for n in body if n > changes[0] and re.search(r"\b(?:for|while)\s*\(|\bdo\b", lines[n - 1])]
        for n in range(changes[0] + 1, line):
            add = re.search(rf"\b({IDENT})\s*(?:\+=|=\s*\1\s*\+(?!\+))[^;]*;", lines[n - 1])
            around = [start for start, end in loops if start <= n <= end]
            if add and around and add.group(1) in divided:
                return Diagnosis("counter_stays_zero", line, {
                    "divisor": name, "total": add.group(1), "start_line": changes[0], "used_line": line,
                    "loop_line": around[-1], "adds_line": n,
                })
    return None


def _silent_division(lines: List[str]) -> Optional[Diagnosis]:
    """C++ prints nothing when a whole number is divided by zero, so look for a counter that must be 0."""
    for n in range(1, len(lines) + 1):
        found = forgotten_counter(lines, n) if "/" in lines[n - 1] else None
        if found and not any(re.search(rf"\b(?:double|float)\b[^;()]*\b{v}\b", row) for v in (found.facts["divisor"], found.facts["total"]) for row in lines[: n - 1]) and not re.search(r"double|float|\d\.\d", lines[n - 1].split("/")[0].split("=")[-1]):
            return found
    return None


def detect_c_family(f: Failure, err: ParsedError) -> Optional[Diagnosis]:
    if not err.has_error:
        return None
    lines = clean_lines(f.code)
    if not lines:
        return None
    line = max(1, min(err.line_number, len(lines)))
    message, raw = err.message, f.error_text
    low = message.lower()

    forgotten = re.search(r":(\d+):\d+: warning: (?:no return statement in function returning|control reaches end of) non-void", raw)
    if f.language == "cpp" and forgotten:  # only a warning, but such a program crashes or never stops
        name, start = _enclosing_function(lines, min(int(forgotten.group(1)), len(lines)))
        return Diagnosis("missing_return", start, {"func": name})
    if err.error_type == "TimeoutError":
        return analyse_loops(lines) or Diagnosis("loop_never_ends", line, {}, confidence=0.7)
    if f.language == "cpp" and re.search(r">>\s*>>|<<\s*<<", lines[line - 1]):
        return Diagnosis("stream_gap", line)
    static = re.search(r"non-static (?:method|variable) (\w+)", message)
    if static:
        return Diagnosis("needs_static", line, {"name": static.group(1)})
    fixed = re.search(r"(?:final variable|assignment of read-only (?:variable|parameter)) ['‘]?(\w+)", message)
    if fixed:
        return Diagnosis("changes_constant", line, {"name": fixed.group(1)})
    again = re.search(r"variable (\w+) is already defined|redeclaration of ['‘].*?(\w+)['’]|redefinition of ['‘].*?(\w+)['’]", message)
    if again:
        return Diagnosis("declared_twice", line, {"name": next(g for g in again.groups() if g)})
    if "unclosed character literal" in low or re.search(r"'[^'\\]{2,}'", lines[line - 1]) and ("character" in low or "char" in low or "invalid conversion from 'int'" in low):
        return Diagnosis("quote_kind", line)
    if "unclosed string" in low or "missing terminating" in low:
        return Diagnosis("unclosed_text", line)
    if "reached end of file" in low or "at end of input" in low:
        return Diagnosis("unmatched_brace", line, {"opened": sum(x.count("{") for x in lines), "closed": sum(x.count("}") for x in lines)})
    if re.search(r"['‘]?;['’]?", low) and "expected" in low:
        if not needs_semicolon(lines[line - 1]) or f.language == "cpp":
            before = previous_code_line(lines, line)
            if before and needs_semicolon(lines[before - 1]):
                line = before
        if needs_semicolon(lines[line - 1]):
            if lines[line - 1].count("(") > lines[line - 1].count(")"):
                return Diagnosis("unclosed_bracket", line, {"symbol": "("})
            return Diagnosis("missing_semicolon", line)
    if "expected" in low and ("')'" in low or "‘)’" in low or lines[line - 1].count("(") > lines[line - 1].count(")")):
        return Diagnosis("unclosed_bracket", line, {"symbol": "("})
    if "cannot find symbol" in low or "not declared" in low:
        return _detect_name(f, lines, line)
    if "cannot be converted to boolean" in low and re.search(r"\b(if|while)\s*\([^=]*[^=!<>]=[^=]", lines[line - 1]):
        return Diagnosis("assign_in_condition", line, {"header": "if" if re.search(r"\bif\b", lines[line - 1]) else "while"})
    lossy = re.search(r"possible lossy conversion from (\w+) to (\w+)", low)
    if lossy:
        return Diagnosis("loses_decimals", line, {"from_type": lossy.group(1), "to_type": lossy.group(2)})
    types = re.search(r"incompatible types: ([\w.]+) cannot be converted to ([\w.]+)", message) or re.search(r"(?:cannot convert|invalid conversion from) ['‘](.+?)['’](?: \{aka .*?\})? to (?:non-scalar type )?['‘](.+?)['’]", message)
    if types:
        nice = {"const char*": "text", "String": "text", "std::string": "text"}
        return Diagnosis("wrong_value_type", line, {"from_type": nice.get(types.group(1), types.group(1)), "to_type": nice.get(types.group(2), types.group(2))})
    if "might not have been initialized" in low:
        m = re.search(r"variable (\w+) might", message)
        return Diagnosis("no_starting_value", line, {"name": m.group(1) if m else None})
    if "missing return" in low or "control reaches end" in low:
        name, start = _enclosing_function(lines, line)
        return Diagnosis("missing_return", start, {"func": name})
    counts = re.search(r"method (\w+) in class .* cannot be applied|too (?:few|many) arguments to function", raw)
    if counts:
        facts: Dict[str, Any] = {"func": counts.group(1)} if counts.group(1) else {}
        wanted = re.search(r"required:\s*(.+)", raw)
        given = re.search(r"found:\s*(.+)", raw)
        signature = re.search(r"arguments to function ['‘][\w:<> ]*?(\w+)\((.*?)\)['’]", raw)
        if signature:
            facts.update(func=signature.group(1), types=[t.strip() for t in signature.group(2).split(",") if t.strip()])
        elif wanted and given:
            split = lambda m: [] if "no arguments" in m.group(1) else [t.strip() for t in m.group(1).split(",")]
            facts.update(types=split(wanted), given=len(split(given)))
        if "types" in facts:
            call = re.search(rf"\b{facts['func']}\s*\(([^()]*)\)", lines[line - 1]) if facts.get("func") else None
            if call and "given" not in facts:
                facts["given"] = len([a for a in call.group(1).split(",") if a.strip()])
            facts.update(wanted=len(facts["types"]), params=", ".join(facts["types"]) or "none")
        return Diagnosis("wrong_argument_count", line, facts)
    if "OutOfBounds" in err.error_type or err.error_type in ("IndexError", "SegmentationFault"):
        return _detect_index(f, lines, line if f.language == "java" else None)
    if "by zero" in low:
        counter = forgotten_counter(lines, line)
        if counter:
            return counter
        m = re.search(r"[/%]\s*([\w.()]+)", lines[line - 1])
        return Diagnosis("divide_by_zero", line, {"divisor": m.group(1).rstrip(");")} if m else {})
    if err.error_type == "NumberFormatException":
        m = re.search(r'input string: "(.*?)"', raw)
        return Diagnosis("bad_number_text", line, {"value": f'"{m.group(1)}"'} if m else {})
    if err.error_type == "NullPointerException":
        m = re.search(r'because "(?:<local\d+>|([\w.]+))" is null', raw)
        name = m.group(1) if m else None
        used = re.search(r'Cannot (?:invoke|read field|load from|store to)[^"]*"(?:[\w.$]+\.)?(\w+)', raw)
        if not name and used:  # the compiler did not keep the variable's name, but the line shows it
            owner = re.search(rf"\b(\w+)\s*\.\s*{used.group(1)}\b", lines[line - 1])
            name = owner.group(1) if owner else None
        return Diagnosis("none_value", line, {"var": name})
    if err.error_type == "StackOverflowError":
        name, start = _enclosing_function(lines, line)
        return Diagnosis("endless_recursion", start, {"func": name})
    if err.error_type == "SyntaxError":
        return Diagnosis("other_syntax", line, {"message": message}, confidence=0.7)
    if f.language == "cpp" and "error:" not in raw:
        # A C++ program can crash without printing anything, so look for an access that must overrun.
        found = _detect_index(f, lines, None)
        return found if found and found.mistake != "index_other" else _silent_division(lines)
    return None
