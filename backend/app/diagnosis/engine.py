"""
Entry points of the code-aware diagnosis engine.

diagnose()  -> the exact mistake and the facts that prove it
repair()    -> a complete corrected program that was really run (or compiled) before it is shown
"""

import re
import time
from dataclasses import replace
from functools import lru_cache
from typing import Any, List, Optional, Tuple

from app.diagnosis import candidates, tracing
from app.diagnosis.c_family_candidates import list_c_family_candidates
from app.diagnosis.labels import apply_labels, find_label_mismatches
from app.diagnosis.c_family_detector import clean_lines, detect_c_family, forgotten_counter
from app.diagnosis.models import Diagnosis, Failure, Repair
from app.diagnosis.python_detector import detect_python
from app.diagnosis.ranking import ranker
from app.diagnosis.repairs import propose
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


def _short(output: str) -> str:
    """A compact form of printed output for use inside a sentence."""
    rows = normalise(output).splitlines()
    if not rows:
        return "nothing"
    joined = " / ".join(rows[:3]) + (" / ..." if len(rows) > 3 else "")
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


def _ranked(language: str, code: str) -> List[Tuple[float, candidates.Candidate]]:
    """Every small edit of this program with the probability our trained model gives it, best first."""
    edits = candidates.list_candidates(code) if language == "python" else list_c_family_candidates(code, language)
    return ranker.rank(code, edits)


def _pairs(ranked: List[Tuple[float, candidates.Candidate]]) -> List[candidates.Candidate]:
    """Two edits together, for programs with two mistakes. Only the most likely ones are combined."""
    both = []
    for chance, first in ranked[:30]:
        for other, second in _ranked("python", first.code)[:14]:
            both.append((chance * other, replace(second, first=first)))
    both.sort(key=lambda p: -p[0])
    return [edit for _, edit in both]


@lru_cache(maxsize=128)
def _matching_edits(language: str, code: str, expected: str, stdin: Optional[str]) -> tuple:
    """Edits, best first, whose program prints exactly what the student expects."""
    ranked = _ranked(language, code)
    edits = [edit for _, edit in ranked][: MAX_TRIED[language]]
    if not edits:
        return ()
    find = {"java": tracing.matching_java, "cpp": tracing.matching_cpp}.get(language, tracing.matching_programs)
    hits = find([e.code for e in edits], expected, stdin)
    if not hits and language == "python":
        edits = _pairs(ranked)
        hits = tracing.matching_programs([e.code for e in edits], expected, stdin) if edits else []
    # Comparing texts with == is a mistake whatever the program prints, so that explanation comes first.
    return tuple(sorted((edits[i] for i in hits), key=lambda e: e.mistake != "compare_text"))


def _diagnose_output(f: Failure) -> Optional[Diagnosis]:
    actual = f.error_text.split("\n", 1)[1] if "\n" in f.error_text else ""
    facts = {"actual": _short(actual), "expected": _short(f.expected_output or "")}
    if f.may_run:
        hits = _matching_edits(f.language, f.code, f.expected_output or "", f.stdin)
        if hits:
            found = hits[0].first or hits[0]
            return Diagnosis(found.mistake, found.line, {**facts, **found.facts}, confidence=0.85 if hits[0].first else 0.95)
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
        return detect_c_family(f, err) or _open_ended(err)
    trace: Any = {}
    if may_run and err.error_type not in ("SyntaxError", "IndentationError", "TabError", ""):
        trace = tracing.trace_loops(code, stdin) if err.error_type == "TimeoutError" else tracing.trace_crash(code, stdin)
    return detect_python(f, err, trace) or _open_ended(err)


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


def _wants_input(error: str) -> bool:
    return bool(re.search(r"EOFError|NoSuchElementException", error))


def repair(f: Failure) -> Repair:
    """Correct the program until it runs without an error, then compare its calculations with its own labels."""
    if f.error_text.startswith(WRONG_LABEL):
        return _repair_labels(f)
    result = _repair_errors(f)
    mismatches = find_label_mismatches(result.code) if result.code else []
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


def _repair_errors(f: Failure) -> Repair:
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
            outcome_ok, stderr, timed_out, output = checked != "none", "", False, ""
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
    hits: List[candidates.Candidate] = list(_matching_edits(f.language, f.code, f.expected_output or "", f.stdin))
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
        else:
            summaries.append(f"Line {step.line}: '{step.before}' -> '{step.after}'")
    mistakes = [Diagnosis(step.mistake, step.line, {**diagnosis.facts, **step.facts}) for step in steps]
    notes = ["Two changes were needed to reach your expected output. Test the program with other values too."] if best.first else []
    others = sum(1 for h in hits[1:] if not h.first)
    if others and not best.first:
        notes.append(f"{others} other small change(s) would print the same result. This is the one our model rates most likely.")
    return Repair(best.code, summaries, mistakes, notes, "output", f.expected_output or "")
