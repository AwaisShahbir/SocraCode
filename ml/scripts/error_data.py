"""
Real errors for training the mistake classifier.

Takes correct programs, damages them the way beginners do, and runs the result. The error messages
are therefore the ones Python, Java and g++ really print. Every example remembers its program, so
training and testing can be kept apart by program.
"""

import random
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Tuple

from app.diagnosis.catalogue import MISTAKES
from app.diagnosis.engine import WRONG_OUTPUT
from app.parser import parse_error
from app.runner.local_runner import LocalSubprocessRunner

KEYWORDS = {"for", "while", "if", "else", "elif", "return", "def", "in", "range", "len", "print", "class", "import", "and", "or", "not", "True", "False",
            "int", "double", "public", "static", "void", "main", "String", "args", "System", "out", "println", "new", "include", "using", "namespace", "std",
            "cout", "endl", "vector", "string", "bool", "boolean", "Main", "self", "input", "float", "str", "java", "util"}


def _misspell(name: str, rng: random.Random) -> str:
    at = rng.randrange(1, len(name))
    return rng.choice([name[:at] + name[at + 1 :], name[:at] + name[at] + name[at:], name[:-1] + "x", name.capitalize()])


def damages(language: str, program: str, rng: random.Random) -> List[Tuple[str, str]]:
    """(mistake, damaged program) pairs whose damage should cause an error."""
    lines, found = program.rstrip("\n").split("\n"), []

    def put(mistake: str, i: int, new: List[str]) -> None:
        if new != [lines[i]]:
            found.append((mistake, "\n".join(lines[:i] + new + lines[i + 1 :]) + "\n"))

    python = language == "python"
    for i, row in enumerate(lines):
        pad, bare = row[: len(row) - len(row.lstrip())], row.strip()
        if not bare or bare.startswith("#") or bare.startswith("using"):
            continue
        # punctuation
        if python and bare.endswith(":"):
            put("missing_colon", i, [row[:-1]])
        if not python and bare.endswith(";"):
            put("missing_semicolon", i, [row[:-1]])
        if ")" in row:
            at = row.rindex(")")
            put("missing_bracket", i, [row[:at] + row[at + 1 :]])
        if not python and bare == "}":
            put("unmatched_brace", i, [])
        quotes = [m.start() for m in re.finditer("'" if python else '"', row)]
        if len(quotes) == 2:
            put("missing_quote", i, [row[: quotes[1]] + row[quotes[1] + 1 :]])
            if python and re.fullmatch(r"\w+", row[quotes[0] + 1 : quotes[1]]):
                put("missing_quotes", i, [row.replace("'", "")])
        if python and pad and lines[i - 1].strip().endswith(":"):
            put("missing_indent", i, [bare])
        if python and re.match(r"(if|elif|while) .*==", bare):
            put("assign_in_condition", i, [row.replace("==", "=", 1)])
        # names
        names = [n for n in re.findall(r"\b[a-zA-Z_]\w{2,}\b", re.sub(r"'[^']*'|\"[^\"]*\"", "", row)) if n not in KEYWORDS and program.count(n) > 1]
        if names:
            name = rng.choice(names)
            put("misspelled_name", i, [re.sub(rf"\b{name}\b", _misspell(name, rng), row, count=1)])
        if re.match(r"(int |double )?\w+ = [\w'\"\[\]{}]+;?$", bare):
            put("undefined_name", i, [])
        if bare.startswith("import"):
            put("missing_import", i, [])
        # kinds of values
        value = re.match(r"^(\s*(?:int |double )?\w+ = )(\d+)(;?)$", row)
        if value:
            put("wrong_value_type" if not python else "text_and_number", i, [f'{value[1]}"{value[2]}"{value[3]}'])
        if python and "str(" in row:
            put("text_plus_number", i, [re.sub(r"\bstr\((\w+)\)", r"\1", row)])
        if python and re.search(r"\b(int|float)\(input\(\)\)", row):
            put("input_is_text", i, [re.sub(r"\b(int|float)\((input\(\))\)", r"\2", row)])
        call = re.search(r"\b(\w+)\((\w[\w ,\[\]]*)\)", row)
        if call and not re.match(r"\s*(def|public|static|int \w+\(|double \w+\(|string \w+\(|bool \w+\()", row) and re.search(rf"(def|int|double|String|string|boolean|bool) {call[1]}\(", program):
            put("wrong_argument_count", i, [row.replace(call[0], f"{call[1]}({call[2]}, 1)", 1)])
        if python and re.search(r"\blen\(\w+\)", row):
            put("len_of_number", i, [re.sub(r"\blen\((\w+)\)", r"len(len(\1))", row, count=1)])
        # positions and loops
        if re.search(r"range\((\d+, )?len\(\w+\)\)", row):
            put("loop_past_end", i, [re.sub(r"(len\(\w+\))\)", r"\1 + 1)", row, count=1)])
        if language == "java" and re.search(r"< \w+\.(length|size\(\)|length\(\))", row):
            put("loop_past_end", i, [row.replace(" < ", " <= ", 1)])
        if re.search(r"\w\[0\]", row) and language != "cpp":
            put("index_too_big", i, [re.sub(r"(\w)\[0\]", r"\1[9]", row, count=1)])
        if python and re.search(r"range\(len\(\w+\) - 1\)", row):
            put("loop_past_end", i, [re.sub(r"(len\(\w+\)) - 1\)", r"\1)", row)])
        if re.search(r"\blen\(\w+\) - 1\]", row):
            put("index_too_big", i, [re.sub(r"(len\(\w+\)) - 1\]", r"\1]", row)])
        if re.match(r"(return [^;]+;?)$", bare) and (python or pad == ("        " if language == "java" else "    ")) and "return 0;" not in bare:
            put("missing_return", i, [pad + "pass"] if python else [])
        inside = any(l.strip().startswith("while") and len(l) - len(l.lstrip()) < len(pad) for l in lines[:i])
        if inside and re.match(r"\w+ [-+]= 1$|\w+(--|\+\+);$|n = n / 10;$", bare):
            put("loop_never_ends", i, [pad + "pass"] if python else [])
        if python and re.match(r"return \w+ \* \w+\(\w+ - 1\)", bare):
            start = next((k for k in range(i) if lines[k].strip().startswith("if ")), None)
            if start is not None:
                found.append(("endless_recursion", "\n".join(lines[:start] + lines[start + 2 :]) + "\n"))
    # a few examples of every mistake per program are enough
    chosen, seen = [], {}
    rng.shuffle(found)
    for mistake, code in found:
        seen[mistake] = seen.get(mistake, 0) + 1
        if seen[mistake] <= (1 if category_of(mistake) == "syntax_error" else 3):  # punctuation can break on every line
            chosen.append((mistake, code))
    return chosen


# Damage named only here, with the category a student would look it up under
CATEGORY_NAMES: Dict[str, str] = {
    "missing_indent": "syntax_error", "assign_in_condition": "syntax_error", "missing_bracket": "syntax_error", "missing_quote": "syntax_error",
    "undefined_name": "undefined_name", "text_and_number": "type_error", "len_of_number": "type_error", "index_too_big": "index_out_of_range",
    "missing_quotes": "undefined_name",
}


def category_of(mistake: str) -> str:
    return CATEGORY_NAMES[mistake] if mistake in CATEGORY_NAMES else MISTAKES[mistake].category.value


def error_examples(programs: List[Tuple[str, str]], seed: int) -> List[dict]:
    """Damage every program and keep the versions that really fail, with the error they give."""
    rng = random.Random(seed)
    runner = LocalSubprocessRunner(timeout_seconds=10)
    jobs = [(i, language, mistake, code) for i, (language, p) in enumerate(programs) for mistake, code in damages(language, p, rng)]

    def run(job: tuple):
        i, language, mistake, code = job
        if mistake == "loop_never_ends":  # known to run for ever: no need to wait for it
            text, late = "", True
        else:
            if language == "python":
                result = runner.run_python(code, stdin="6\n4\n", timeout_seconds=6.0)
            elif language == "java":
                result = runner.run_java(code=code, timeout_seconds=12.0)
            else:
                result = runner.run_cpp(code=code, timeout_seconds=12.0)
            text, late = result.stderr, result.timed_out
            if not late and (not text.strip() or "Internal runner error" in text):
                return None
        error = parse_error(language, code, text, timed_out=late)
        broken_syntax = error.error_type in ("SyntaxError", "IndentationError")
        if language == "python" and broken_syntax != (category_of(mistake) == "syntax_error") or (late and mistake != "loop_never_ends"):
            return None  # the damage caused another problem than intended, so its label would be wrong
        return {"program": i, "language": language, "mistake": mistake, "category": category_of(mistake), "code": code, "error_type": error.error_type, "message": error.message}

    with ThreadPoolExecutor(max_workers=5) as pool:
        return [example for example in pool.map(run, jobs) if example]


def wrong_result_examples(programs: List[Tuple[str, str]], broken: List[List[Tuple[str, str]]]) -> List[dict]:
    """Programs with a damaged calculation, treated as a wrong result (not run to confirm it). `broken` holds (mistake, code) pairs per program."""
    return [
        {"program": i, "language": language, "mistake": mistake, "category": category_of(mistake), "code": code, "error_type": WRONG_OUTPUT, "message": ""}
        for i, (language, _) in enumerate(programs) for mistake, code in broken[i]
    ]
