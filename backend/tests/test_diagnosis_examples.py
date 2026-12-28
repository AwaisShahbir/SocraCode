"""Every level 4 example is executed: the wrong version must show its mistake, the right one must work."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from app.diagnosis import MISTAKES, WRONG_LABEL, WRONG_OUTPUT, Failure, diagnose, engine, normalise, tracing
from app.diagnosis.examples import EXAMPLES
from app.runner.docker_runner import DockerRunner
from app.runner.local_runner import LocalSubprocessRunner

RUNNER = LocalSubprocessRunner(timeout_seconds=10)


def _cpp_runner():
    """Docker first: Windows may allow one freshly compiled program and block the next."""
    for runner in (DockerRunner(), RUNNER):
        if runner.run_cpp("int main() { return 0; }", timeout_seconds=20).exit_code == 0:
            return runner
    return None


CPP = {}


def _run(example, code):
    run = {"python": RUNNER.run_python, "java": RUNNER.run_java, "cpp": getattr(CPP.get("runner"), "run_cpp", None)}[example.language]
    endless = MISTAKES[example.mistake].category.value == "loop_boundary" and code == example.wrong
    return run(code, stdin="2001\n", timeout_seconds=4 if endless else 20)


def _check(example):
    """Return a description of what is wrong with this example, or None."""
    name = f"{example.language}/{example.mistake}/{example.title}"
    right = _run(example, example.right)
    if right.exit_code != 0 or right.timed_out:
        return f"{name}: corrected version fails: {right.stderr[:200]}"
    if example.expected is not None and normalise(right.stdout) != example.expected:
        return f"{name}: corrected version prints {right.stdout!r}"
    wrong = _run(example, example.wrong)
    error = wrong.stderr or "Execution failed"
    if example.expected is not None:
        error = f"{WRONG_OUTPUT}\n{wrong.stdout}"
    elif example.mistake == "label_mismatch":
        error = f"{WRONG_LABEL}\n{wrong.stdout}"
    elif wrong.exit_code == 0:
        return f"{name}: wrong version runs cleanly"
    found = diagnose(Failure(example.language, example.wrong, error, wrong.timed_out, "2001\n", example.expected))
    if found and "unproven" in found.facts:
        # One small result does not prove the correction, so the tutor holds it back. It must still be its best match.
        best = engine._matching_edits(example.language, example.wrong, example.expected, "2001\n")[0]
        found = replace(found, mistake=(best.first or best).mistake)
    if found is None or found.mistake != example.mistake:
        return f"{name}: diagnosed as {found.mistake if found else None}: {error[:300]}"
    return None


@pytest.mark.parametrize("language", ["python", "java", "cpp"])
def test_examples_show_their_mistake_and_the_correction_works(language, monkeypatch):
    if language == "java" and not LocalSubprocessRunner._find_java_binaries()[0]:
        pytest.skip("javac not installed")
    if language == "cpp":
        CPP["runner"] = _cpp_runner()
        if CPP["runner"] is None:
            pytest.skip("C++ programs cannot run here (no compiler, or blocked, and no Docker)")
        monkeypatch.setattr(tracing, "get_runner", lambda: CPP["runner"])
    chosen = [e for e in EXAMPLES if e.language == language]
    with ThreadPoolExecutor(max_workers=4) as pool:
        problems = [p for p in pool.map(_check, chosen) if p]
    assert not problems, "\n".join(problems)


def test_every_python_mistake_has_an_example():
    not_python = {"missing_semicolon", "stream_gap", "unmatched_brace", "name_in_other_block", "missing_std", "missing_type", "wrong_value_type", "loses_decimals", "empty_loop_body",
                  "needs_static", "changes_constant", "declared_twice", "quote_kind", "integer_division", "compare_text",
                  "stray_semicolon", "missing_break"}
    no_example_possible = {"too_slow", "wrong_output", "other_error"}
    have = {e.mistake for e in EXAMPLES if e.language == "python"}
    assert set(MISTAKES) - have == not_python | no_example_possible
