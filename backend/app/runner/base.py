import re
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple, Union
from pydantic import BaseModel, Field


class RunResult(BaseModel):
    """Result of running student code."""

    stdout: str = Field(default="", description="Captured standard output")
    stderr: str = Field(default="", description="Captured standard error or traceback")
    exit_code: int = Field(default=0, description="Process exit code (0 is success)")
    duration_ms: float = Field(default=0.0, description="Execution duration in milliseconds")
    timed_out: bool = Field(default=False, description="Whether execution exceeded time limit")
    stopped: bool = Field(default=False, description="Whether the student or the server ended a program that was still running")
    contradicts_label: bool = Field(default=False, description="Ran without an error, but a calculation does not match its own label")


class SandboxBusy(Exception):
    """Too many programs run at the same time. This is not a mistake in the student's program."""


def java_class_name(code: str) -> str:
    """The class whose name the Java file must have."""
    found = re.search(r"public\s+class\s+(\w+)", code) or re.search(r"\bclass\s+(\w+)", code)
    return found.group(1) if found else "Solution"


# Prompts must appear at once. C++ keeps printf() text back when it does not write to a real terminal.
UNBUFFERED_CPP = "#include <cstdio>\nstatic const int socra_unbuffered = std::setvbuf(stdout, nullptr, _IONBF, 0);\n"


@dataclass
class LiveCommand:
    """How to start a program that stays connected to the student."""

    command: List[str]
    env: Optional[Dict[str, str]]
    kill: Callable[[Any], None]
    measured: bool  # the processor time of this process is the program's own
    too_long_codes: Tuple[int, ...] = ()  # exit codes that mean: used up its processor time


class CodeRunner(ABC):
    """Abstract base runner interface for sandboxed execution."""

    max_output_bytes: int

    @abstractmethod
    def prepare_live(self, language: str, code: str, folder: str) -> Union[LiveCommand, RunResult]:
        """Write and compile a program. Returns how to start it, or the compiler's complaints."""
        pass

    def start_failure(self, exc: Exception) -> RunResult:
        """What to show when a program could not be started."""
        reason = str(exc)
        if getattr(exc, "winerror", None) == 4551:
            reason = (
                "Windows Application Control blocked the compiled program, so it could not run on this computer. "
                "This is not a mistake in your code. Start the backend with RUNNER_TYPE=docker to run C++ in the sandbox."
            )
        return RunResult(stderr=f"Internal runner error: {reason}", exit_code=-1)

    @abstractmethod
    def run_python(
        self,
        code: str,
        stdin: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> RunResult:
        """Execute a Python snippet and capture its output."""
        pass

    @abstractmethod
    def run_java(
        self,
        code: str,
        stdin: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> RunResult:
        """Compile and execute a Java program and capture its output."""
        pass

    @abstractmethod
    def run_cpp(
        self,
        code: str,
        stdin: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> RunResult:
        """Compile and execute a C++ program and capture its output."""
        pass
