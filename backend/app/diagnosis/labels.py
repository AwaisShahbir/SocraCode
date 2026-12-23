"""
Finds calculations that contradict the program's own words, such as

    result = a - b
    print("Addition =", result)

or print("Addition =", a - b) in one line. The program runs without an error, so only the student's label shows that something is wrong.
Nothing is reported unless the label is just the name of a calculation.
"""

import re
from typing import List, NamedTuple, Optional

SIGNS = {
    "addition": "+", "add": "+", "sum": "+", "subtraction": "-", "subtract": "-", "difference": "-",
    "multiplication": "*", "multiply": "*", "product": "*", "division": "/", "divide": "/", "quotient": "/",
    "modulus": "%", "modulo": "%", "remainder": "%",
}
_PRINT = re.compile(r"\bprint(?:ln|f)?\s*\(|\bcout\s*<<")
_FILLER = re.compile(r"\b(the|result|answer|is|of|two|numbers|n)\b|[^a-z]+")
_CALCULATION = r"([A-Za-z_]\w*)\s*(//|[-+*/%])\s*([A-Za-z_]\w*)"
_ASSIGN = re.compile(rf"^\s*(?:(?:int|double|float|long|auto)\s+)?([A-Za-z_]\w*)\s*=\s*{_CALCULATION}\s*;?\s*$")
# A calculation that is printed as it is: after a comma or <<, in {braces} or in its own (brackets).
_PRINTED = re.compile(rf"(?:[,{{]|<<|(?<!\w)\()\s*{_CALCULATION}\s*(?=[)}},;:]|<<)")
_RETURN = re.compile(rf"^\s*return\s+{_CALCULATION}\s*;?\s*$")
_FUNCTION = re.compile(r"^\s*(?:def|(?:(?:public|private|static)\s+)*(?:int|double|float|long))\s+(\w+)\s*\(")


class LabelMismatch(NamedTuple):
    line: int
    label: str
    before: str
    after: str


def _sign_for(text: str) -> Optional[tuple]:
    words = _FILLER.sub(" ", text.lower()).split()
    return (words[0], SIGNS[words[0]]) if len(words) == 1 and words[0] in SIGNS else None


def _printed_calculation(row: str) -> Optional[re.Match]:
    """The only calculation in a print line. With another call, such as round(...), nothing is certain."""
    # The words of the label are blanked, not removed, so that positions stay right.
    bare = re.sub(r"\"[^\"]*\"|'[^']*'", lambda t: re.sub(r"[^{}]+(?![^{]*\})", lambda w: " " * len(w[0]), t[0]), row)
    found = list(_PRINTED.finditer(bare))
    return found[0] if len(found) == 1 and len(re.findall(r"\w\s*\(", bare)) <= 1 else None


def find_label_mismatches(code: str) -> List[LabelMismatch]:
    rows, found = code.split("\n"), []

    def check(i: int, name: tuple, start: int, end: int) -> None:
        label, sign = name
        row, now = rows[i], rows[i][start:end]
        if now != sign and not (now == "//" and sign == "/"):
            found.append(LabelMismatch(i + 1, label, row.strip(), (row[:start] + sign + row[end:]).strip()))

    for i, row in enumerate(rows):
        above = next((k for k in range(i - 1, -1, -1) if rows[k].strip()), None)
        texts = re.findall(r"\"([^\"]*)\"|'([^']*)'", row)
        if _PRINT.search(row) and len(texts) == 1:
            name = _sign_for(re.sub(r"\{.*?\}", "", texts[0][0] or texts[0][1]))
            made = _ASSIGN.match(rows[above]) if above is not None else None
            if name and made and re.search(rf"\b{made.group(1)}\b", re.sub(r"^.*?(\(|<<)", "", row, count=1)):
                check(above, name, *made.span(3))
            elif name and (printed := _printed_calculation(row)):
                check(i, name, *printed.span(2))
        back = _RETURN.match(row)
        head = _FUNCTION.match(rows[above]) if back and above is not None else None
        if head and head.group(1).lower() in SIGNS:
            check(i, (head.group(1), SIGNS[head.group(1).lower()]), *back.span(2))
    return found


def apply_labels(code: str, mismatches: List[LabelMismatch]) -> str:
    rows = code.split("\n")
    for m in mismatches:
        rows[m.line - 1] = rows[m.line - 1].replace(m.before, m.after)
    return "\n".join(rows)
