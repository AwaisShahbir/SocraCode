"""
Entry points of the code-aware diagnosis engine.

diagnose()  -> the exact mistake and the facts that prove it
repair()    -> a complete corrected program that was really run (or compiled) before it is shown
"""

import ast
import re
import time
from dataclasses import replace
from functools import lru_cache
from typing import Any, List, Optional, Tuple

from app.diagnosis import candidates, tracing
from app.diagnosis.c_family_candidates import list_c_family_candidates
from app.diagnosis.labels import apply_labels, find_label_mismatches
from app.diagnosis.certainty import ALWAYS_REAL, agreement, certainty, evidence, other_inputs, with_input
from app.diagnosis.c_family_detector import clean_lines, detect_c_family, forgotten_counter
from app.diagnosis.models import Diagnosis, Failure, Repair
from app.diagnosis.python_detector import detect_python
from app.diagnosis.ranking import ranker
from app.diagnosis.repairs import propose
from app.diagnosis.slips import SURE, find_slips, refine
from app.parser import parse_error
from app.runner import get_runner
from app.rules.fixer import RuleBasedFixer
from app.text import unix_lines

MAX_REPAIR_STEPS = 6
MAX_REPAIR_SECONDS = 8.0
WRONG_OUTPUT = "WrongOutput"
WRONG_LABEL = "WrongLabel"  # the program finished, but a calculation contradicts its own label
_fixer = RuleBasedFixer()


def normalise(output: str) -> str:
    return "\n".join(line.rstrip() for line in output.strip().splitlines())


def right_rows(actual: str, expected: str) -> int:
    """How many lines of the output are right before the first wrong one."""
    pairs = list(zip(normalise(actual).splitlines(), normalise(expected).splitlines()))
    return next((i for i, (a, b) in enumerate(pairs) if a != b), len(pairs))


def _short(output: str, start: int = 0) -> str:
    """A compact form of printed output for use inside a sentence. `start`: the first line worth showing."""
    rows = normalise(output).splitlines()
    if not rows:
        return "nothing"
    start = start if 3 <= start < len(rows) else 0  # the first three lines are shown anyway
    joined = ("... / " if start else "") + " / ".join(rows[start : start + 3]) + (" / ..." if len(rows) > start + 3 else "")
    return f"`{joined[:60]}`"


def make_failure(attempt: dict) -> Failure:
    """Build a Failure from a stored attempt."""
    return Failure(
        language=attempt.get("language", "python"),
        code=unix_lines(attempt["code"]),  # programs saved before line endings were made equal
        error_text=attempt.get("error_text", ""),
        timed_out="timed out" in attempt.get("error_text", "").lower(),
        stdin=attempt.get("stdin"),
        expected_output=attempt.get("expected_output"),
        may_run=attempt.get("source") != "extension",
    )


# ---------------------------------------------------------------- wrong output

SAMPLE_INPUT = "1\n" * 20  # answers for trying out a program that asks questions
MAX_TRIED = {"python": 240, "java": 60, "cpp": 16}  # how many versions of a program may be run


@lru_cache(maxsize=64)
def _ranked(language: str, code: str) -> List[Tuple[float, candidates.Candidate]]:
    """Every small edit of this program with the probability our trained model gives it, best first."""
    edits = candidates.list_candidates(code) if language == "python" else list_c_family_candidates(code, language)
    return ranker.rank(code, edits)


def _pairs(ranked: List[Tuple[float, candidates.Candidate]]) -> List[candidates.Candidate]:
    """Two edits together, for programs with two mistakes. Only the most likely ones are combined."""
    both = []
    # Every first edit means reading the whole program again, so a long program gets fewer of them.
    # Without this limit the student of a 150-line program waited for minutes.
    lines = ranked[0][1].code.count("\n") + 1 if ranked else 1
    for chance, first in ranked[: max(4, min(30, 1200 // lines))]:
        for other, second in _ranked("python", first.code)[:14]:
            both.append((chance * other, replace(second, first=first)))
    both.sort(key=lambda p: -p[0])
    return [edit for _, edit in both]


def _printing(language: str, programs: List[str], expected: str, stdin: Optional[str]) -> List[int]:
    """Which of these programs print the expected output?"""
    find = {"java": tracing.matching_java, "cpp": tracing.matching_cpp}.get(language, tracing.matching_programs)
    return find(programs, expected, stdin) if programs else []


@lru_cache(maxsize=128)
def _slip_repair(language: str, code: str, expected: str, stdin: Optional[str]) -> Optional[Repair]:
    """Correct slips that the code itself shows. Accepted only when the program then prints the expected output."""
    fixes = [(d, propose(d, code, language)) for d in find_slips(language, code)]
    fixes = [(d, edit) for d, edit in fixes if edit]
    hits = _printing(language, [edit.code for _, edit in fixes], expected, stdin)
    if hits:
        found, edit = fixes[hits[0]]
        return Repair(edit.code, [edit.summary], [found], [edit.assumption] if edit.assumption else [], "output", expected)
    if sum(d.mistake in SURE for d, _ in fixes) < 2:
        return None
    # The same slip is often made more than once, so correct all sure ones together.
    result = Repair(code, checked="output", output=expected)
    for _ in range(MAX_REPAIR_STEPS):
        step = next(((d, e) for d in find_slips(language, result.code or "") if d.mistake in SURE for e in [propose(d, result.code or "", language)] if e), None)
        if step is None:
            break
        result.code = step[1].code
        result.mistakes.append(step[0])
        result.summaries.append(step[1].summary)
    return result if _printing(language, [result.code or ""], expected, stdin) else None


@lru_cache(maxsize=128)
def _matching_edits(language: str, code: str, expected: str, stdin: Optional[str]) -> tuple:
    """Edits, best first, whose program prints exactly what the student expects."""
    ranked = _ranked(language, code)
    edits = [edit for _, edit in ranked][: MAX_TRIED[language]]
    if not edits:
        return ()
    hits = _printing(language, [e.code for e in edits], expected, stdin)
    if not hits and language == "python":
        edits = _pairs(ranked)
        hits = tracing.matching_programs([e.code for e in edits], expected, stdin) if edits else []
    # Comparing texts with == is a mistake whatever the program prints, so that explanation comes first.
    return tuple(sorted((edits[i] for i in hits), key=lambda e: e.mistake != "compare_text"))


MAX_COMPARED = 12  # matching edits whose behaviour with other values is compared


def match_evidence(language: str, code: str, expected: str, stdin: Optional[str]) -> List[float]:
    """The facts from which the trained model tells a real correction from a lucky one. Also used to train it."""
    hits = _matching_edits(language, code, expected, stdin)
    chances = {edit.code: chance for chance, edit in _ranked(language, code)}
    agree = 1.0
    if language == "python" and len(hits) > 1:
        ways, compared = other_inputs(code), hits[:MAX_COMPARED]
        if ways:
            printed = tracing.outputs_of([with_input(h.code, way) for h in compared for way in ways], stdin)
            agree = agreement([printed[i : i + len(ways)] for i in range(0, len(printed), len(ways))])
    return evidence(code, expected, list(hits), chances, min(len(chances), MAX_TRIED[language]), agree)


@lru_cache(maxsize=128)
def _proven_edits(language: str, code: str, expected: str, stdin: Optional[str]) -> tuple:
    """The matching edits, but only when the best one is very probably no coincidence."""
    hits = _matching_edits(language, code, expected, stdin)
    if not hits or hits[0].mistake in ALWAYS_REAL:
        return hits
    return hits if certainty.is_certain(match_evidence(language, code, expected, stdin), language == "python") else ()


def _difference(actual: str, expected: str) -> str:
    """How the printed result differs from the expected one, in words."""
    got, want = normalise(actual).splitlines(), normalise(expected).splitlines()
    if not got:
        return "Your program printed nothing at all."
    if len(want) > 1 or len(got) > 1:
        at = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), None)
        if at is not None:
            return f"The first difference is in line {at + 1} of the output: it says `{got[at][:40]}` instead of `{want[at][:40]}`."
        return f"Your program printed {len(got)} line(s). You expected {len(want)}."
    try:
        a, b = float(got[0]), float(want[0])
    except ValueError:
        a = b = 0.0
        if got[0][:1] == want[0][:1] == "[":
            count = [len(re.findall(r"[^\[\],\s][^\[\],]*", text)) for text in (got[0], want[0])]
            if count[0] != count[1]:
                return f"Your list has {count[0]} item(s). You expected {count[1]}."
    if a == b or not all(abs(n) < 1e12 for n in (a, b)):  # also leaves out NaN and infinity
        return ""
    times = f", which is {a / b:g} times as much" if b and a / b > 1 and (a / b).is_integer() else ""
    return f"The result is {abs(a - b):.6g} too {'high' if a > b else 'low'}{times}."


def _seen(f: Failure, line: int) -> dict:
    """What really happened on one line of a Python program that finished with a wrong result."""
    trace = tracing.trace_line(f.code, line, f.stdin) if f.language == "python" and f.may_run else {}
    values = [f"`{name}` was {shown['value']}" for name, shown in trace.get("last", {}).items() if "value" in shown][:4]
    if not trace.get("times"):
        return {}
    times = trace["times"]
    often = "This line ran once" if times == 1 else f"This line ran {times} times"
    if not values:
        return {"seen": f"{often}."}
    listed = values[0] if len(values) == 1 else ", ".join(values[:-1]) + " and " + values[-1]
    return {"seen": f"{often}. {'At that moment' if times == 1 else 'The last time'}, {listed}."}


def _diagnose_output(f: Failure) -> Optional[Diagnosis]:
    found = _find_output_mistake(f)
    return replace(found, facts={**found.facts, **_seen(f, found.line)}) if found else None


def _find_output_mistake(f: Failure) -> Optional[Diagnosis]:
    actual = f.error_text.split("\n", 1)[1] if "\n" in f.error_text else ""
    same = right_rows(actual, f.expected_output or "")
    facts = {"actual": _short(actual, same), "expected": _short(f.expected_output or "", same)}
    difference = _difference(actual, f.expected_output or "")
    if difference:
        facts["difference"] = difference
    if f.may_run:
        slip = _slip_repair(f.language, f.code, f.expected_output or "", f.stdin)
        if slip:
            first = slip.mistakes[0]
            return replace(first, facts={**facts, **first.facts}, confidence=0.95)
        hits = _proven_edits(f.language, f.code, f.expected_output or "", f.stdin)
        if hits:
            found = hits[0].first or hits[0]
            return Diagnosis(found.mistake, found.line, {**facts, **found.facts}, confidence=0.85 if hits[0].first else 0.95)
        if _matching_edits(f.language, f.code, f.expected_output or "", f.stdin):
            facts["unproven"] = "yes"
    sure = next((d for d in find_slips(f.language, f.code) if d.mistake in SURE), None)
    if sure:  # a real mistake, but perhaps not the only one, so level 5 shows no program
        return replace(sure, facts={**{k: v for k, v in facts.items() if k != "unproven"}, **sure.facts}, confidence=0.85)
    if f.language != "python" and re.search(r"\b(?:infinity|inf|nan)\b", actual, re.IGNORECASE):
        lines = clean_lines(f.code)  # dividing decimals by 0 prints Infinity or NaN instead of an error
        counter = next(filter(None, (forgotten_counter(lines, n) for n, row in enumerate(lines, 1) if "/" in row)), None)
        if counter:
            return replace(counter, facts={**facts, **counter.facts})
    ranked = _ranked(f.language, f.code)
    if not f.may_run and ranked and ranker.is_loaded and ranked[0][0] >= 0.65:
        return Diagnosis(ranked[0][1].mistake, ranked[0][1].line, {**facts, **ranked[0][1].facts}, confidence=round(ranked[0][0], 2))
    by_label = _diagnose_label(f.code)
    if by_label:
        return by_label
    # No small edit explains the result, so only state what is known.
    return Diagnosis("wrong_output", ranked[0][1].line if ranked else 1, facts, confidence=0.7)


# ---------------------------------------------------------------- diagnosis

@lru_cache(maxsize=256)
def _diagnose(language: str, code: str, error_text: str, timed_out: bool, stdin: Optional[str], expected: Optional[str], may_run: bool) -> Optional[Diagnosis]:
    f = Failure(language, code, error_text, timed_out, stdin, expected, may_run)
    if error_text.startswith(WRONG_OUTPUT) and expected is not None:
        return _diagnose_output(f)
    if error_text.startswith(WRONG_LABEL):
        return _diagnose_label(code)
    err = parse_error(language, code, error_text, timed_out=timed_out)
    if language != "python":
        return refine(f, detect_c_family(f, err)) or _open_ended(err)
    trace: Any = {}
    if may_run and err.error_type not in ("SyntaxError", "IndentationError", "TabError", ""):
        trace = tracing.trace_loops(code, stdin) if err.error_type == "TimeoutError" else tracing.trace_crash(code, stdin)
    return refine(f, detect_python(f, err, trace)) or _open_ended(err)


def _diagnose_label(code: str) -> Optional[Diagnosis]:
    found = find_label_mismatches(code)
    if not found:
        return None
    first = found[0]
    return Diagnosis("label_mismatch", first.line, {"label": first.label, "code": first.before, "others": len(found) - 1 or None}, confidence=0.95)


def _open_ended(err: Any) -> Optional[Diagnosis]:
    """An error outside the catalogue: report what the language said and claim nothing more."""
    if not err.has_error or " " not in err.message.strip() or _tool_missing(err.message):
        return None
    return Diagnosis("other_error", max(1, err.line_number), {"error": err.error_type, "message": err.message[:200]}, confidence=0.6)


def diagnose(f: Failure) -> Optional[Diagnosis]:
    """Find the exact mistake. Results are cached, because one attempt asks for up to five hints."""
    return _diagnose(f.language, f.code, f.error_text, f.timed_out, f.stdin, f.expected_output, f.may_run)


# ---------------------------------------------------------------- repair

def _run(f: Failure, code: str) -> Any:
    runner = get_runner()
    run = {"java": runner.run_java, "cpp": runner.run_cpp}.get(f.language, runner.run_python)
    return run(code=code, stdin=f.stdin, timeout_seconds=3.0)


def _tool_missing(stderr: str) -> bool:
    return bool(re.search(r"Internal runner error|not found on host|Docker CLI was not found|Docker execution failed|could not be executed|Unable to find image|Cannot connect to the Docker|error during connect", stderr))


def _static_check(f: Failure, code: str) -> str:
    """For code that must not run here: parse Python, compile Java/C++."""
    if f.language == "python":
        return "compiled" if _fixer._verify_python_ast(code) else "none"
    return "compiled" if _fixer._verify_c_family(code, f.language) else "none"


def _reading_error(f: Failure, code: str) -> str:
    """The next syntax error of a Python program, found by reading it. Nothing is run."""
    if f.language != "python":
        return ""
    try:
        ast.parse(code)
    except SyntaxError as err:
        return f'  File "solution.py", line {err.lineno}\n    {(err.text or "").rstrip()}\n{type(err).__name__}: {err.msg}\n'
    except ValueError:  # for example a character that no program may contain
        pass
    return ""


def _wants_input(error: str) -> bool:
    return bool(re.search(r"EOFError|NoSuchElementException", error))


def repair(f: Failure, one_mistake: bool = False) -> Repair:
    """Correct the program until it runs without an error, then compare its calculations with its own labels.

    With `one_mistake` only the mistake that stops the program now is corrected. The others are
    left for their own hints, and `more_problems` tells that there are some.
    """
    if f.error_text.startswith(WRONG_LABEL):
        return _repair_labels(f)
    result = _repair_errors(f, one_mistake)
    mismatches = find_label_mismatches(result.code) if result.code else []
    if one_mistake:
        if mismatches and result.checked in ("ran", "compiled"):
            result.more_problems, result.label_line = True, mismatches[0].line
        return result
    if mismatches and result.checked != "output":
        code = apply_labels(result.code, mismatches)
        if result.checked == "ran":
            run = _run(replace(f, stdin=(f.stdin or "") + SAMPLE_INPUT) if result.needs_input else f, code)
            if run.exit_code != 0 or run.timed_out:
                return result
            result.output = run.stdout
        result.code = code
        result.noticed = [f"Line {m.line}: '{m.before}' -> '{m.after}', because your label says '{m.label}'" for m in mismatches]
    return result


def _repair_labels(f: Failure) -> Repair:
    found = find_label_mismatches(f.code)
    if not found:
        return Repair()
    result = Repair(
        apply_labels(f.code, found), [f"Line {m.line}: '{m.before}' -> '{m.after}'" for m in found],
        [Diagnosis("label_mismatch", m.line, {"label": m.label, "code": m.before}) for m in found],
        ["If the calculation is what you want, keep it and change the label instead."],
    )
    if not f.may_run:
        result.checked = _static_check(f, result.code or "")
        return result
    run = _run(f, result.code or "")
    if _tool_missing(run.stderr):
        result.checked = _static_check(f, result.code or "")
    elif run.exit_code == 0 and not run.timed_out:
        result.checked, result.output = "ran", run.stdout
    return result


def _repair_errors(f: Failure, one_mistake: bool = False) -> Repair:
    result = Repair()
    if f.error_text.startswith(WRONG_OUTPUT) and f.expected_output is not None:
        return _repair_output(f)

    current, started = f, time.perf_counter()
    for _ in range(MAX_REPAIR_STEPS):
        diagnosis = diagnose(current)
        edit = propose(diagnosis, current.code, f.language) if diagnosis else None
        if diagnosis is None or edit is None:
            break
        if not f.may_run:
            checked = _static_check(f, edit.code)
            outcome_ok, stderr, timed_out, output = checked != "none", _reading_error(f, edit.code), False, ""
        else:
            run = _run(f, edit.code)
            if _tool_missing(run.stderr):
                checked = _static_check(f, edit.code)
                outcome_ok, stderr, timed_out, output = checked != "none", "", False, ""
            else:
                checked = "ran"
                outcome_ok, stderr, timed_out, output = run.exit_code == 0 and not run.timed_out, run.stderr or "Execution failed", run.timed_out, run.stdout
        if not outcome_ok and _wants_input(stderr) and not _wants_input(f.error_text):
            # Not a mistake: the program asks questions that have no answer yet. Try it with sample answers.
            result.needs_input = True
            result.questions = re.findall(r"input\(\s*[\"']([^\"']+?)[:?\s]*[\"']\s*\)", edit.code)[:6]
            sample = _run(replace(f, stdin=(f.stdin or "") + SAMPLE_INPUT), edit.code)
            result.code, result.checked, result.output = edit.code, "ran" if sample.exit_code == 0 and not sample.timed_out else "input", sample.stdout
            result.summaries.append(edit.summary)
            result.mistakes.append(diagnosis)
            if edit.assumption:
                result.assumptions.append(edit.assumption)
            result.remaining_error = None
            return result
        if not outcome_ok and not stderr:
            break
        following = Failure(f.language, edit.code, stderr, timed_out, f.stdin, None, f.may_run)
        if not outcome_ok:
            after = diagnose(following)
            if after and (after.mistake, after.line, after.facts) == (diagnosis.mistake, diagnosis.line, diagnosis.facts):
                break  # the change did not help, so it is not shown
        result.code = edit.code
        result.summaries.append(edit.summary)
        result.mistakes.append(diagnosis)
        if edit.assumption:
            result.assumptions.append(edit.assumption)
        if outcome_ok:
            result.checked, result.output, result.remaining_error = checked, output, None
            return result
        err = parse_error(f.language, edit.code, stderr, timed_out=timed_out)
        result.remaining_error = f"{err.error_type} on line {err.line_number}: {err.message}"
        if one_mistake and err.line_number != diagnosis.line:
            # The program now stops somewhere else, so this mistake is solved. An error that is still on
            # the same line belongs to it: the line has to be right before it can be shown.
            result.checked, result.more_problems = "next", True
            return result
        current = following
        if time.perf_counter() - started > MAX_REPAIR_SECONDS:
            break
    if result.code and result.remaining_error:
        result.checked = "partly"
    return result


def _repair_output(f: Failure) -> Repair:
    diagnosis = diagnose(f)
    if not f.may_run or diagnosis is None:
        return Repair()
    slip = _slip_repair(f.language, f.code, f.expected_output or "", f.stdin)
    if slip:
        return replace(slip)
    hits: List[candidates.Candidate] = list(_proven_edits(f.language, f.code, f.expected_output or "", f.stdin))
    if not hits and diagnosis.mistake == "counter_stays_zero":
        edit = propose(diagnosis, f.code, f.language)
        run = _run(f, edit.code) if edit else None
        if edit and run and run.exit_code == 0 and not run.timed_out:
            checked = "output" if normalise(run.stdout) == normalise(f.expected_output or "") else "ran"
            return Repair(edit.code, [edit.summary], [diagnosis], [edit.assumption] if edit.assumption else [], checked, run.stdout)
    if not hits:
        return _repair_labels(f)
    best = hits[0]
    steps = [best.first, best] if best.first else [best]
    summaries = []
    for step in steps:
        if step.summary:
            summaries.append(step.summary)
        elif step.mistake == "reset_in_loop":
            summaries.append(f"Moved '{step.before}' from line {step.line} to just before the loop")
        elif step.before == step.after:  # only the indentation changed, which would not be visible in the text
            summaries.append(f"Line {step.line} ('{step.before}') now stands after the loop instead of inside it")
        else:
            summaries.append(f"Line {step.line}: '{step.before}' -> '{step.after}'")
    mistakes = [Diagnosis(step.mistake, step.line, {**diagnosis.facts, **step.facts}) for step in steps]
    notes = ["Two changes were needed to reach your expected output. Test the program with other values too."] if best.first else []
    others = sum(1 for h in hits[1:] if not h.first)
    if others and not best.first:
        notes.append(f"{others} other small change(s) would print the same result. This is the one our model rates most likely.")
    return Repair(best.code, summaries, mistakes, notes, "output", f.expected_output or "")
