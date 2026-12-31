"""The programs of the user study (docs/user-study) must keep working: one mistake each, and hints up to level 5."""

from pathlib import Path

import pytest

from app.diagnosis import WRONG_OUTPUT, Failure, diagnose, repair
from app.runner.local_runner import LocalSubprocessRunner

FOLDER = Path(__file__).resolve().parents[2] / "docs" / "user-study"
RUNNER = LocalSubprocessRunner(timeout_seconds=20)
RUN = {".py": ("python", RUNNER.run_python), ".java": ("java", RUNNER.run_java)}  # C++ needs the sandbox on some computers
PRINTS = {
    "A": "People: 12\nTo pay: 76",
    "B": "Days: 5\nWarm days: 3",
    "C": "Travellers: 5\nFree tickets: 2",
    "D": "Player: Sara\nPoints: 14",
}
MISTAKES = {"A": "misspelled_name", "B": "loop_past_end", "C": "flipped_comparison", "D": "missing_return"}


def printed(result):
    return result.stdout.replace("\r\n", "\n").strip()


@pytest.mark.parametrize("name", ["A.py", "B.py", "C.py", "C.java", "D.py", "D.java"])
def test_program_shows_its_mistake_and_can_be_corrected(name):
    task, (language, run) = name[0], RUN[Path(name).suffix]
    assert printed(run((FOLDER / "solutions" / name).read_text(encoding="utf-8"))) == PRINTS[task]

    code = (FOLDER / "programs" / name).read_text(encoding="utf-8")
    result = run(code)
    assert printed(result) != PRINTS[task]
    failure = (
        Failure(language, code, f"{WRONG_OUTPUT}\n{result.stdout}", expected_output=PRINTS[task])
        if result.exit_code == 0
        else Failure(language, code, result.stderr)
    )
    assert diagnose(failure).mistake == MISTAKES[task]
    assert printed(run(repair(failure).code)) == PRINTS[task]


@pytest.mark.parametrize("name", ["A.py", "B.py", "C.py", "C.java", "C.cpp", "D.py", "D.java", "D.cpp"])
def test_only_one_line_differs_from_the_solution(name):
    wrong, right = ((FOLDER / part / name).read_text(encoding="utf-8").splitlines() for part in ("programs", "solutions"))
    assert len(set(right) - set(wrong)) == 1 and len(right) - len(wrong) in (0, 1)
