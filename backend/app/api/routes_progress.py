from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.routes_auth import require_current_user
from app.student_model import StudentModelTracker

router = APIRouter(tags=["Student Progress"])
tracker = StudentModelTracker()


class ProgressSummary(BaseModel):
    bugs_fixed_this_week: int
    bugs_fixed_last_week: int
    bugs_fixed_delta_text: str
    avg_hints_per_bug: float
    avg_hints_last_week: Optional[float] = None
    avg_hints_delta_text: str
    avg_time_to_fix_seconds: Optional[float] = None
    avg_time_last_week_seconds: Optional[float] = None
    avg_time_delta_text: str
    total_attempts: int
    total_resolved: int


class ConceptPracticeItem(BaseModel):
    concept: str
    display_name: str
    recommended_category: str
    attempts: int
    hints_used: int
    resolved_count: int
    avg_hints: float
    practice_score: float
    status_label: str
    last_seen: str


class RecentAttemptItem(BaseModel):
    id: str
    started_at: str
    resolved_at: Optional[str] = None
    language: str
    category: str
    concept: str
    concept_label: str
    hints_used: int
    time_to_fix_seconds: Optional[int] = None
    status: str


class ProgressDashboardResponse(BaseModel):
    user_id: str
    summary: ProgressSummary
    concepts_to_practise: List[ConceptPracticeItem]
    recent_attempts: List[RecentAttemptItem]


@router.get("/me/progress", response_model=ProgressDashboardResponse)
def get_my_progress(
    current_user: Dict[str, Any] = Depends(require_current_user),
) -> ProgressDashboardResponse:
    """Return personal progress dashboard metrics, ranked concepts, and recent attempts."""
    data = tracker.get_student_progress(current_user["id"])
    return ProgressDashboardResponse(**data)
