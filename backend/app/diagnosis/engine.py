"""
Entry points of the code-aware diagnosis engine.

diagnose()  -> the exact mistake and the facts that prove it
repair()    -> a complete corrected program that was really run (or compiled) before it is shown
"""

import re
import time
from functools import lru_cache
from typing import Any, List, Optional

from app.diagnosis import candidates, tracing
from app.diagnosis.c_family_detector import detect_c_family
from app.diagnosis.models import Diagnosis, Failure, Repair
from app.diagnosis.python_detector import detect_python
from app.diagnosis.ranking import ranker
from app.diagnosis.repairs import propose
from app.parser import parse_error
from app.runner import get_runner
from app.rules.fixer import RuleBasedFixer

MAX_REPAIR_STEPS = 6
MAX_REPAIR_SECONDS = 8.0
WRONG_OUTPUT = "WrongOutput"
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
        code=attempt["code"],
        error_text=attempt.get("error_text", ""),
        timed_out="timed out" in attempt.get("error_text", "").lower(),
        stdin=attempt.get("stdin"),
        expected_output=attempt.get("expected_output"),
        may_run=attempt.get("source") != "extension",
    )


# ---------------------------------------------------------------- wrong output

@lru_cache(maxsize=128)
def _matching_edits(code: str, expected: str, stdin: Optional[str]) -> tuple:
    """Edits, best first, whose program prints exactly what the student expects."""
    ranked = ranker.rank(code, candidates.list_candidates(code))
    edits = [edit for _, edit in ranked]
    hits = tracing.matching_programs([e.code for e in edits], expected, stdin) if edits else []
    return tuple(edits[i] for i in hits)


def _diagnose_output(f: Failure) -> Optional[Diagnosis]:
    actual = f.error_text.split("\n", 1)[1] if "\n" in f.error_text else ""
    facts = {"actual": _short(actual), "expected": _short(f.expected_output or "")}
    if f.language != "python":
        return Diagnosis("wrong_output", 1, facts, confidence=0.7)
    if f.may_run:
        hits = _matching_edits(f.code, f.expected_output or "", f.stdin)
        if hits:
            return Diagnosis(hits[0].mistake, hits[0].line, facts, confidence=0.95)
    ranked = ranker.rank(f.code, candidates.list_candidates(f.code))
    if not f.may_run and ranked and ranker.is_loaded and ranked[0][0] >= 0.65:
        return Diagnosis(ranked[0][1].mistake, ranked[0][1].line, facts, confidence=round(ranked[0][0], 2))
    # No single edit explains the result, so only state what is known.
    return Diagnosis("wrong_output", ranked[0][1].line if ranked else 1, facts, confidence=0.7)


# ---------------------------------------------------------------- diagnosis

@lru_cache(maxsize=256)
def _diagnose(language: str, code: str, error_text: str, timed_out: bool, stdin: Optional[str], expected: Optional[str], may_run: bool) -> Optional[Diagnosis]:
    f = Failure(language, code, error_text, timed_out, stdin, expected, may_run)
    if error_text.startswith(WRONG_OUTPUT) and expected is not None:
        return _diagnose_output(f)
    err = parse_error(language, code, error_text, timed_out=timed_out)
    if language != "python":
        return detect_c_family(f, err)
    trace: Any = {}
    if may_run and err.error_type not in ("SyntaxError", "IndentationError", "TabError", ""):
        trace = tracing.trace_loops(code, stdin) if err.error_type == "TimeoutError" else tracing.trace_crash(code, stdin)
    return detect_python(f, err, trace)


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


def repair(f: Failure) -> Repair:
    """Correct the program step by step until it runs without an error."""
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
    if f.language != "python" or not f.may_run or diagnosis is None:
        return Repair()
    hits: List[candidates.Candidate] = list(_matching_edits(f.code, f.expected_output or "", f.stdin))
    if not hits:
        return Repair()
    best = hits[0]
    if best.mistake == "reset_in_loop":
        summary = f"Moved '{best.before}' from line {best.line} to just before the loop"
    elif best.mistake == "return_in_loop":
        summary = f"Line {best.line}: '{best.before}' now stands after the loop instead of inside it"
    else:
        summary = f"Line {best.line}: '{best.before}' -> '{best.after}'"
    notes = [f"{len(hits) - 1} other small change(s) would print the same result. This is the one our model rates most likely."] if len(hits) > 1 else []
    return Repair(best.code, [summary], [diagnosis], notes, "output", f.expected_output or "")
