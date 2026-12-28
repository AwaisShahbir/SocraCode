"""Shared data shapes for the code-aware diagnosis engine."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Diagnosis:
    """The exact mistake found in the student's code, plus the facts that prove it."""

    mistake: str  # key into catalogue.MISTAKES, e.g. "loop_past_end"
    line: int  # 1-based line the student should look at
    facts: Dict[str, Any] = field(default_factory=dict)  # values used to fill hint templates
    confidence: float = 1.0


@dataclass
class Failure:
    """One observed failure of a program: everything the detectors may look at."""

    language: str
    code: str
    error_text: str
    timed_out: bool = False
    stdin: Optional[str] = None
    expected_output: Optional[str] = None
    # False for code sent by the VS Code extension: it must only run on the student's machine.
    may_run: bool = True


@dataclass
class Edit:
    """A proposed change to the program."""

    code: str
    summary: str
    assumption: Optional[str] = None  # set when the fix had to choose a behaviour for the student


@dataclass
class Repair:
    """Result of the Level 5 repair loop."""

    code: Optional[str] = None
    summaries: List[str] = field(default_factory=list)
    mistakes: List[Diagnosis] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    checked: str = "none"  # "ran", "output", "compiled", "partly", "next", "input" or "none"
    output: str = ""
    remaining_error: Optional[str] = None
    noticed: List[str] = field(default_factory=list)  # changes for lines that contradict the program's own labels
    needs_input: bool = False  # the program works, but reads more lines than the student typed in
    questions: List[str] = field(default_factory=list)
    more_problems: bool = False  # only this mistake was corrected; the program still has another one
    label_line: Optional[int] = None  # where a result still contradicts its own label
