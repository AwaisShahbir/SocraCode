import difflib
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.rate_limit import enforce_attempt_rate_limit, enforce_hint_rate_limit
from app.api.routes_assignments import assert_can_access_class
from app.api.routes_auth import require_current_user
from app.categories import get_category_metadata
from app.parser import parse_error
from app.rules import match_rules
from app.ml.classifier import classify_bug
from app.hints import LevelGate, LevelGateError, UnlockedHint
from app.hints.level_gate import WholeProgram
from app.db.repository import AssignmentRepository, AttemptRepository
from app.diagnosis import MISTAKES, OPEN_ENDED, WRONG_LABEL, WRONG_OUTPUT, Diagnosis, diagnose, make_failure, normalise, right_rows
from app.diagnosis.labels import find_label_mismatches
from app.student_model import StudentModelTracker
from app.text import ProgramText

router = APIRouter(tags=["Attempts & Hints"])
repo = AttemptRepository()
assignment_repo = AssignmentRepository()
tracker = StudentModelTracker()
gate = LevelGate(repository=repo, tracker=tracker)


class CreateAttemptRequest(BaseModel):
    language: str = Field(default="python", description="Language of snippet")
    source: str = Field(default="web", description="Origin client ('web' or 'extension')")
    code: ProgramText = Field(..., description="Student code snippet")
    error_text: ProgramText = Field(..., description="Captured error traceback or stderr")
    timed_out: bool = Field(default=False, description="Whether execution timed out")
    assignment_id: Optional[str] = Field(default=None, description="Optional assignment ID")
    stdin: Optional[ProgramText] = Field(default=None, description="Program input used for the failing run")
    expected_output: Optional[ProgramText] = Field(
        default=None,
        description="What the student expected a clean run to print; error_text then holds what it printed",
    )
    contradicts_label: bool = Field(
        default=False,
        description="The run was clean, but a calculation contradicts its own label; error_text then holds what it printed",
    )


class AttemptResponse(BaseModel):
    id: str
    language: str
    source: str
    category: str
    concept: str
    buggy_line: int
    confidence: float
    current_level: int
    max_level_allowed: int
    started_at: str


class ResolveAttemptRequest(BaseModel):
    reflection: Optional[str] = Field(
        default=None,
        description="Optional student reflection on what caused the bug and how it was fixed",
    )


class FeedbackRequest(BaseModel):
    helpful: bool = Field(..., description="True if hint was helpful, False otherwise")


def _own_attempt(attempt_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
    """The attempt, if it belongs to this student. Other students' attempts look like missing ones."""
    attempt = repo.get_attempt(attempt_id)
    if not attempt or attempt.get("user_id") != user["id"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Attempt '{attempt_id}' not found.")
    return attempt


def _described_error(req: CreateAttemptRequest) -> str:
    """The error text as it is stored, with a first line that tells wrong results from errors."""
    if req.timed_out:
        return req.error_text if "timed out" in req.error_text.lower() else f"{req.error_text}\nExecution timed out.".strip()
    if req.expected_output is not None:
        return f"{WRONG_OUTPUT}\n{req.error_text}"
    return f"{WRONG_LABEL}\n{req.error_text}" if req.contradicts_label else req.error_text


def _refuse_correct_program(req: CreateAttemptRequest) -> None:
    """A client that says "the result is wrong" must be right about it, or a working program would get hints."""
    if req.expected_output is not None and not req.timed_out:
        if normalise(req.expected_output) == normalise(req.error_text):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The program already prints the expected output.",
            )
    elif req.contradicts_label and not find_label_mismatches(req.code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Every calculation matches its label.")


@router.post(
    "/attempts",
    response_model=AttemptResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_attempt_rate_limit)],
)
def create_attempt(
    req: CreateAttemptRequest,
    current_user: Dict[str, Any] = Depends(require_current_user),
) -> AttemptResponse:
    """Analyze code failure using rules and ML classifier, and initialize a student attempt."""
    norm_lang = req.language.lower().strip()
    if norm_lang in ("cpp", "c++"):
        norm_lang = "cpp"

    supported = ["python", "java", "cpp"]
    if norm_lang not in supported:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Language '{req.language}' not supported. Supported: {supported}",
        )

    max_level_allowed = 5
    if req.assignment_id:
        assignment = assignment_repo.get_public_assignment(req.assignment_id)
        if not assignment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Assignment '{req.assignment_id}' not found.",
            )
        # Level 5 can show the instructor's solution, so outsiders must not get hints here.
        assert_can_access_class(assignment["class_id"], current_user)
        max_level_allowed = int(assignment["max_level_allowed"])

    _refuse_correct_program(req)

    # Always the signed-in account, never an ID sent by the client.
    effective_user_id = current_user["id"]

    error_text = _described_error(req)

    # 0. Exact mistake in this code, found from its AST, its error and its real values
    exact = diagnose(
        make_failure(
            {
                "language": norm_lang, "source": req.source, "code": req.code, "error_text": error_text,
                "stdin": req.stdin, "expected_output": req.expected_output,
            }
        )
    )

    # 1. Parse error
    parsed = parse_error(norm_lang, req.code, req.error_text, timed_out=req.timed_out)

    # 2. Rule matching
    rule_match = match_rules(norm_lang, req.code, parsed)

    # 3. Custom ML Classifier inference
    wrong_output = error_text.startswith(WRONG_OUTPUT)
    ml_category, ml_conf, is_low_conf = classify_bug(
        req.code, WRONG_OUTPUT if wrong_output else parsed.error_type, "" if wrong_output else parsed.message
    )

    # Combine: deterministic high-certainty rules take priority; when rules are uncertain (< 0.85),
    # defer to our custom-trained ML model unless its confidence is below threshold (Constraint 8).
    buggy_line = rule_match.line_number
    if exact and exact.mistake in OPEN_ENDED:
        # No exact mistake can be proved, so our trained classifier names the most likely topic.
        topic = MISTAKES[exact.mistake].category if is_low_conf else ml_category
        topic_meta = get_category_metadata(topic)
        final_category, final_confidence, buggy_line = topic.value, min(exact.confidence, ml_conf), exact.line
        final_concept = topic_meta.concept if topic_meta else rule_match.concept
    elif exact:
        final_category = MISTAKES[exact.mistake].category.value
        exact_meta = get_category_metadata(MISTAKES[exact.mistake].category)
        final_concept = exact_meta.concept if exact_meta else rule_match.concept
        final_confidence = exact.confidence
        buggy_line = exact.line
    elif rule_match.confidence >= 0.85:
        final_category = rule_match.category.value
        final_concept = rule_match.concept
        final_confidence = rule_match.confidence
    elif not is_low_conf:
        final_category = ml_category.value
        ml_meta = get_category_metadata(ml_category)
        final_concept = ml_meta.concept if ml_meta else rule_match.concept
        final_confidence = ml_conf
    else:
        final_category = rule_match.category.value
        final_concept = "general_debugging"
        final_confidence = min(rule_match.confidence, ml_conf)

    # 4. Create persistent record and update student concept statistics
    attempt = repo.create_attempt(
        language=norm_lang,
        source=req.source,
        code=req.code,
        error_text=error_text,
        category=final_category,
        concept=final_concept,
        buggy_line=buggy_line,
        confidence=final_confidence,
        user_id=effective_user_id,
        assignment_id=req.assignment_id,
        max_level_allowed=max_level_allowed,
        stdin=req.stdin,
        expected_output=req.expected_output,
    )
    tracker.record_attempt_started(effective_user_id, final_concept)

    return AttemptResponse(**attempt)


def _same_problem(old: Optional[Diagnosis], old_code: str, new: Optional[Diagnosis], new_code: str) -> bool:
    """Is the edited program still showing the bug the student is already getting hints for?"""
    if old is None or new is None or old.mistake != new.mistake:
        return False
    # The same kind of mistake on another line is a new one. That is certain when the line of the new
    # mistake was already in the old program, unchanged, but was not the line the hints were about.
    matcher = difflib.SequenceMatcher(None, old_code.splitlines(), new_code.splitlines(), autojunk=False)
    for block in matcher.get_matching_blocks():
        if block.b < new.line <= block.b + block.size and new.line - block.b + block.a != old.line:
            return False

    def line_of(code: str, d: Diagnosis) -> str:
        rows = code.splitlines()
        return rows[d.line - 1].strip() if 0 < d.line <= len(rows) else ""

    return difflib.SequenceMatcher(None, line_of(old_code, old), line_of(new_code, new)).ratio() >= 0.6


def _got_further(old: Dict[str, Any], new: Dict[str, Any]) -> bool:
    """A wrong result with more right lines at its start than before. The expected output must be the same."""
    if not all(a["error_text"].startswith(WRONG_OUTPUT) and a["expected_output"] for a in (old, new)):
        return False
    if normalise(old["expected_output"]) != normalise(new["expected_output"]):
        return False
    before, after = (right_rows(a["error_text"].partition("\n")[2], a["expected_output"]) for a in (old, new))
    return after > before


@router.post(
    "/attempts/{attempt_id}/code",
    response_model=AttemptResponse,
    dependencies=[Depends(enforce_attempt_rate_limit)],
)
def update_attempt_code(
    attempt_id: str,
    req: CreateAttemptRequest,
    current_user: Dict[str, Any] = Depends(require_current_user),
) -> AttemptResponse:
    """
    The student changed the program and it still fails.
    Same mistake: the attempt keeps its hint level and later hints use the new code.
    Different mistake: a new attempt starts at level 0, so no level is ever skipped.
    """
    attempt = _own_attempt(attempt_id, current_user)
    _refuse_correct_program(req)

    changed = dict(attempt)
    changed.update(code=req.code, stdin=req.stdin, expected_output=req.expected_output, error_text=_described_error(req))

    same_place = (
        attempt["language"] == ("cpp" if req.language.lower().strip() == "c++" else req.language.lower().strip())
        and attempt.get("assignment_id") == req.assignment_id
        and not attempt.get("resolved_at")
    )
    if same_place and _got_further(attempt, changed):
        same_place = False  # one mistake is corrected and the next one shows, so its hints start at level 1
    before = diagnose(make_failure(attempt)) if same_place else None
    after = diagnose(make_failure(changed)) if same_place else None
    if after and _same_problem(before, attempt["code"], after, req.code):
        repo.update_attempt_code(
            attempt_id, req.code, changed["error_text"], after.line, req.stdin, req.expected_output
        )
        return AttemptResponse(**repo.get_attempt(attempt_id))  # type: ignore[arg-type]
    return create_attempt(req, current_user)


@router.post(
    "/attempts/{attempt_id}/hint",
    response_model=UnlockedHint,
    dependencies=[Depends(enforce_hint_rate_limit)],
)
def get_next_hint(
    attempt_id: str, current_user: Dict[str, Any] = Depends(require_current_user)
) -> UnlockedHint:
    """Unlock the next sequential hint level. Level gate enforces strict progression."""
    _own_attempt(attempt_id, current_user)
    try:
        return gate.unlock_next_hint(attempt_id)
    except LevelGateError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        )


@router.post(
    "/attempts/{attempt_id}/whole-program",
    response_model=WholeProgram,
    dependencies=[Depends(enforce_hint_rate_limit)],
)
def get_whole_program(
    attempt_id: str, current_user: Dict[str, Any] = Depends(require_current_user)
) -> WholeProgram:
    """Every mistake corrected at once. Only after level 5 was opened for this attempt."""
    _own_attempt(attempt_id, current_user)
    try:
        return gate.show_whole_program(attempt_id)
    except LevelGateError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.post("/attempts/{attempt_id}/resolve")
def resolve_attempt(
    attempt_id: str,
    req: Optional[ResolveAttemptRequest] = None,
    current_user: Dict[str, Any] = Depends(require_current_user),
) -> Dict[str, Any]:
    """Mark an attempt resolved after the student successfully fixes the bug."""
    attempt = _own_attempt(attempt_id, current_user)
    reflection = req.reflection if req else None
    repo.resolve_attempt(attempt_id, reflection=reflection)
    if not attempt.get("resolved_at"):
        tracker.record_attempt_resolved(attempt.get("user_id"), attempt["concept"])
    return {"status": "resolved", "attempt_id": attempt_id}


@router.post("/hints/{hint_id}/feedback")
def submit_hint_feedback(
    hint_id: str, req: FeedbackRequest, current_user: Dict[str, Any] = Depends(require_current_user)
) -> Dict[str, Any]:
    """Record helpfulness rating for a hint shown to this student."""
    success = repo.record_hint_feedback(hint_id, helpful=req.helpful, user_id=current_user["id"])
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Hint event '{hint_id}' not found.",
        )
    return {"status": "recorded", "hint_id": hint_id, "helpful": req.helpful}
