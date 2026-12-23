import asyncio
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.api.rate_limit import client_key, enforce_run_rate_limit
from app.diagnosis.labels import find_label_mismatches
from app.runner import get_runner, RunResult, sandbox_problem
from app.runner.live import LiveRun, live_programs
from app.text import ProgramText

router = APIRouter(tags=["Code Execution"])


class RunRequest(BaseModel):
    language: str = Field(
        default="python",
        description="Programming language identifier (e.g. 'python')",
    )
    code: ProgramText = Field(
        ...,
        description="Source code to execute",
    )
    stdin: Optional[ProgramText] = Field(
        default=None,
        description="Optional standard input string",
    )


def _language(name: str) -> str:
    normalized_lang = name.lower().strip()
    if normalized_lang in ("cpp", "c++"):
        normalized_lang = "cpp"

    supported_languages = ["python", "java", "cpp"]
    if normalized_lang not in supported_languages:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Language '{name}' is not yet supported. Supported: {supported_languages}",
        )
    return normalized_lang


def require_sandbox() -> None:
    problem = sandbox_problem()
    if problem:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=problem)


def _with_label_check(code: str, result: RunResult) -> RunResult:
    """A program can finish and still calculate something other than what it says."""
    if result.exit_code == 0 and not result.timed_out:
        result.contradicts_label = bool(find_label_mismatches(code))
    return result


@router.post(
    "/runs",
    response_model=RunResult,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(enforce_run_rate_limit), Depends(require_sandbox)],
)
def run_code(req: RunRequest) -> RunResult:
    """
    Executes student code within the sandboxed environment.
    Captures stdout, stderr, execution duration, and exit status.
    """
    normalized_lang = _language(req.language)
    runner = get_runner()
    if normalized_lang == "java":
        result = runner.run_java(code=req.code, stdin=req.stdin)
    elif normalized_lang == "cpp":
        result = runner.run_cpp(code=req.code, stdin=req.stdin)
    else:
        result = runner.run_python(code=req.code, stdin=req.stdin)
    return _with_label_check(req.code, result)


# ---------------------------------------------------------------- programs the student talks to

class LiveState(BaseModel):
    """What happened since the page last asked."""

    id: str
    events: List[Dict[str, str]] = Field(description="Pieces of text in order: 'out', 'err', 'in' (typed) or 'note'")
    next: int = Field(description="Send this as `after` to get only newer pieces")
    waiting: bool = Field(description="The program does nothing until an answer is typed")
    result: Optional[RunResult] = Field(default=None, description="Set when the program has ended")


class TypedInput(BaseModel):
    text: ProgramText = Field(..., max_length=20000)


def _live(run_id: str) -> LiveRun:
    # The ID is random and only its own page knows it.
    run = live_programs.get(run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This program is no longer running.")
    run.last_read = time.monotonic()
    return run


def _state(run: LiveRun, after: int) -> LiveState:
    result = run.result  # read before the events, so that a finished program never misses its last lines
    events = run.events[max(0, after) :]
    return LiveState(id=run.id, events=events, next=max(0, after) + len(events), waiting=run.waiting, result=_with_label_check(run.code, result) if result else None)


@router.post("/runs/live", response_model=LiveState, status_code=status.HTTP_201_CREATED, dependencies=[Depends(enforce_run_rate_limit), Depends(require_sandbox)])
def start_live_run(req: RunRequest, request: Request) -> LiveState:
    """Start a program that asks for input. Follow it with GET, answer it with POST .../input."""
    run = live_programs.start(get_runner(), _language(req.language), req.code, client_key(request), req.stdin or "")
    if not run:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Too many programs are running now. Try again in a minute.")
    return _state(run, 0)


@router.get("/runs/live/{run_id}", response_model=LiveState)
async def follow_live_run(run_id: str, after: int = 0, waiting: bool = False) -> LiveState:
    """Answers as soon as there is news, or after a few seconds without any."""
    run = _live(run_id)
    until: Any = time.monotonic() + 8
    while len(run.events) <= after and run.waiting == waiting and not run.result and time.monotonic() < until:
        await asyncio.sleep(0.04)
    return _state(run, after)


@router.post("/runs/live/{run_id}/input", status_code=status.HTTP_204_NO_CONTENT)
def type_into_live_run(run_id: str, typed: TypedInput) -> None:
    if not _live(run_id).type(typed.text):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The program is not reading input now.")


@router.post("/runs/live/{run_id}/end-input", status_code=status.HTTP_204_NO_CONTENT)
def end_live_input(run_id: str) -> None:
    """Like Ctrl+D in a terminal: there are no more answers."""
    _live(run_id).end_input()


@router.delete("/runs/live/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
def stop_live_run(run_id: str) -> None:
    _live(run_id).stop()
