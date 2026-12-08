from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.rate_limit import enforce_hint_rate_limit
from app.api.routes_auth import get_optional_current_user
from app.categories import get_category_metadata
from app.parser import parse_error
from app.rules import match_rules
from app.ml.classifier import classify_bug
from app.hints import LevelGate, LevelGateError, UnlockedHint
from app.db.repository import AssignmentRepository, AttemptRepository
from app.student_model import StudentModelTracker

router = APIRouter(tags=["Attempts & Hints"])
repo = AttemptRepository()
assignment_repo = AssignmentRepository()
tracker = StudentModelTracker()
gate = LevelGate(repository=repo, tracker=tracker)


class CreateAttemptRequest(BaseModel):
    language: str = Field(default="python", description="Language of snippet")
    source: str = Field(default="web", description="Origin client ('web' or 'extension')")
    code: str = Field(..., description="Student code snippet")
    error_text: str = Field(..., description="Captured error traceback or stderr")
    timed_out: bool = Field(default=False, description="Whether execution timed out")
    user_id: Optional[str] = Field(default=None, description="Optional student ID")
    assignment_id: Optional[str] = Field(default=None, description="Optional assignment ID")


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


@router.post("/attempts", response_model=AttemptResponse, status_code=status.HTTP_201_CREATED)
def create_attempt(
    req: CreateAttemptRequest,
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_current_user),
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
        max_level_allowed = int(assignment["max_level_allowed"])

    effective_user_id = current_user["id"] if current_user else req.user_id

    # 1. Parse error
    parsed = parse_error(norm_lang, req.code, req.error_text, timed_out=req.timed_out)

    # 2. Rule matching
    rule_match = match_rules(norm_lang, req.code, parsed)

    # 3. Custom ML Classifier inference
    ml_category, ml_conf, is_low_conf = classify_bug(req.code, parsed.error_type, parsed.message)

    # Combine: deterministic high-certainty rules take priority; when rules are uncertain (< 0.85),
    # defer to our custom-trained ML model unless its confidence is below threshold (Constraint 8).
    if rule_match.confidence >= 0.85:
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
        error_text=req.error_text,
        category=final_category,
        concept=final_concept,
        buggy_line=rule_match.line_number,
        confidence=final_confidence,
        user_id=effective_user_id,
        assignment_id=req.assignment_id,
        max_level_allowed=max_level_allowed,
    )
    tracker.record_attempt_started(effective_user_id, final_concept)

    return AttemptResponse(**attempt)


@router.post(
    "/attempts/{attempt_id}/hint",
    response_model=UnlockedHint,
    dependencies=[Depends(enforce_hint_rate_limit)],
)
def get_next_hint(attempt_id: str) -> UnlockedHint:
    """Unlock the next sequential hint level. Level gate enforces strict progression."""
    try:
        return gate.unlock_next_hint(attempt_id)
    except LevelGateError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        )


@router.post("/attempts/{attempt_id}/resolve")
def resolve_attempt(attempt_id: str, req: Optional[ResolveAttemptRequest] = None) -> Dict[str, Any]:
    """Mark an attempt resolved after the student successfully fixes the bug."""
    attempt = repo.get_attempt(attempt_id)
    if not attempt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Attempt '{attempt_id}' not found.",
        )
    reflection = req.reflection if req else None
    repo.resolve_attempt(attempt_id, reflection=reflection)
    if not attempt.get("resolved_at"):
        tracker.record_attempt_resolved(attempt.get("user_id"), attempt["concept"])
    return {"status": "resolved", "attempt_id": attempt_id}


@router.post("/hints/{hint_id}/feedback")
def submit_hint_feedback(hint_id: str, req: FeedbackRequest) -> Dict[str, Any]:
    """Record helpfulness rating for a displayed hint."""
    success = repo.record_hint_feedback(hint_id, helpful=req.helpful)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Hint event '{hint_id}' not found.",
        )
    return {"status": "recorded", "hint_id": hint_id, "helpful": req.helpful}
