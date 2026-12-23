import csv
import io
from collections import defaultdict
from datetime import datetime
from statistics import median
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.api.rate_limit import class_code_failures, client_key, refuse_if_blocked
from app.api.routes_auth import require_current_user, require_instructor
from app.db.repository import AttemptRepository, ClassRepository, UserRepository
from app.student_model.tracker import CONCEPT_DISPLAY_MAP

router = APIRouter(tags=["Classes & Instructor Views"])
class_repo = ClassRepository()
attempt_repo = AttemptRepository()
user_repo = UserRepository()


class CreateClassRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)


class JoinClassRequest(BaseModel):
    join_code: str = Field(..., min_length=3, max_length=24)


class ClassSummary(BaseModel):
    id: str
    instructor_id: str
    name: str
    join_code: str
    created_at: str
    student_count: int = 0
    instructor_name: Optional[str] = None


class ClassPreview(BaseModel):
    """What a student sees before joining, to notice a wrong or an invented class."""

    name: str
    instructor_name: str
    instructor_email: str


class ClassStudentRow(BaseModel):
    student_id: str
    name: str
    email: str
    attempts_count: int
    resolved_count: int
    avg_hints: float
    median_seconds_to_fix: Optional[int] = None
    last_active: Optional[str] = None


class ClassConceptHeat(BaseModel):
    concept: str
    display_name: str
    attempts: int
    hints_used: int
    resolved_count: int


class ClassAttemptSummary(BaseModel):
    """Attempt summary without source code; source code requires explicit drill-down."""

    id: str
    student_id: Optional[str] = None
    student_name: str
    assignment_id: Optional[str] = None
    assignment_title: Optional[str] = None
    language: str
    category: str
    concept: str
    concept_label: str
    current_level: int
    resolved_at: Optional[str] = None
    started_at: str
    seconds_to_fix: Optional[int] = None


class AssignmentResult(BaseModel):
    assignment_id: str
    students_started: int
    attempts: int
    resolved_count: int
    avg_hints: float
    median_seconds_to_fix: Optional[int] = None


class ClassDashboardResponse(BaseModel):
    class_info: ClassSummary
    students: List[ClassStudentRow]
    concept_heat: List[ClassConceptHeat]
    attempts: List[ClassAttemptSummary]
    assignment_results: List[AssignmentResult]


class AttemptDetailResponse(BaseModel):
    id: str
    student_name: str
    assignment_title: Optional[str] = None
    language: str
    category: str
    concept: str
    buggy_line: int
    current_level: int
    code: str
    error_text: str
    reflection: Optional[str] = None
    started_at: str
    resolved_at: Optional[str] = None
    hint_events: List[Dict[str, Any]]


def _seconds_to_fix(attempt: Dict[str, Any]) -> Optional[int]:
    if not attempt.get("resolved_at"):
        return None
    spent = datetime.fromisoformat(attempt["resolved_at"]) - datetime.fromisoformat(attempt["started_at"])
    return max(1, int(spent.total_seconds()))


def _results(attempts: List[Dict[str, Any]]) -> Dict[str, Any]:
    """The median, because one program that was left open overnight would spoil an average."""
    times = [t for t in map(_seconds_to_fix, attempts) if t is not None]
    return {
        "resolved_count": len(times),
        "avg_hints": round(sum(int(a.get("current_level", 0)) for a in attempts) / len(attempts), 1) if attempts else 0.0,
        "median_seconds_to_fix": int(median(times)) if times else None,
    }


def _spreadsheet_safe(text: str) -> str:
    """A name like "=1+1" must stay text when the file is opened in a spreadsheet."""
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _require_owned_class(class_id: str, instructor: Dict[str, Any]) -> Dict[str, Any]:
    cls = class_repo.get_class(class_id)
    if not cls:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found.")
    if cls["instructor_id"] != instructor["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view dashboards for classes you teach.",
        )
    return cls


@router.post("/classes", response_model=ClassSummary, status_code=status.HTTP_201_CREATED)
def create_class(
    req: CreateClassRequest,
    instructor: Dict[str, Any] = Depends(require_instructor),
) -> ClassSummary:
    """Create a class and generate a shareable join code for students."""
    cls = class_repo.create_class(instructor_id=instructor["id"], name=req.name)
    return ClassSummary(**cls, student_count=0, instructor_name=instructor["name"])


@router.get("/classes", response_model=List[ClassSummary])
def list_classes(user: Dict[str, Any] = Depends(require_current_user)) -> List[ClassSummary]:
    """List classes taught by an instructor or joined by a student."""
    if user["role"] == "instructor":
        items = class_repo.list_classes_for_instructor(user["id"])
        return [ClassSummary(**item, instructor_name=user["name"]) for item in items]

    items = class_repo.list_classes_for_student(user["id"])
    return [ClassSummary(**item) for item in items]


def _class_for_code(join_code: str, request: Request) -> Dict[str, Any]:
    """Wrong codes are counted, so that nobody can find classes by trying codes."""
    address = client_key(request)
    refuse_if_blocked(class_code_failures.wait_seconds(address))
    cls = class_repo.get_class_by_join_code(join_code)
    if not cls:
        class_code_failures.check(address)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No class has this code. Check it with your instructor.")
    return cls


@router.post("/classes/lookup", response_model=ClassPreview)
def look_up_class(req: JoinClassRequest, request: Request) -> ClassPreview:
    """Whose class is this? Works without an account, because new students join while they register."""
    cls = _class_for_code(req.join_code, request)
    instructor = user_repo.get_by_id(cls["instructor_id"])
    return ClassPreview(name=cls["name"], instructor_name=instructor["name"], instructor_email=instructor["email"])  # type: ignore[index]


@router.delete("/classes/{class_id}/membership", status_code=status.HTTP_204_NO_CONTENT)
def leave_class(class_id: str, user: Dict[str, Any] = Depends(require_current_user)) -> None:
    """The instructor then sees only what the student did in the assignments of this class."""
    if not class_repo.remove_student(class_id, user["id"]):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="You are not in this class.")


@router.post("/classes/join", response_model=ClassSummary)
def join_class(
    req: JoinClassRequest,
    request: Request,
    user: Dict[str, Any] = Depends(require_current_user),
) -> ClassSummary:
    """Enroll a student in a class using its join code."""
    cls = _class_for_code(req.join_code, request)
    class_repo.enroll_student(cls["id"], user["id"])
    students = class_repo.list_enrolled_students(cls["id"])
    return ClassSummary(**cls, student_count=len(students))


@router.get("/classes/{class_id}/dashboard", response_model=ClassDashboardResponse)
def get_class_dashboard(
    class_id: str,
    instructor: Dict[str, Any] = Depends(require_instructor),
) -> ClassDashboardResponse:
    """Return aggregated class progress, concept heat summary, and attempt headers without code."""
    cls = _require_owned_class(class_id, instructor)
    enrolled = class_repo.list_enrolled_students(class_id)
    raw_attempts = attempt_repo.list_attempts_for_class(class_id)

    student_buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    concept_agg: Dict[str, Dict[str, Any]] = {}
    attempt_summaries: List[ClassAttemptSummary] = []

    for att in raw_attempts:
        sid = att.get("user_id")
        if sid:
            student_buckets[sid].append(att)

        concept = att["concept"]
        info = CONCEPT_DISPLAY_MAP.get(concept, {})
        concept_label = info.get("display_name", concept.replace("_", " ").title())

        if concept not in concept_agg:
            concept_agg[concept] = {
                "concept": concept,
                "display_name": concept_label,
                "attempts": 0,
                "hints_used": 0,
                "resolved_count": 0,
            }
        concept_agg[concept]["attempts"] += 1
        concept_agg[concept]["hints_used"] += int(att.get("current_level", 0))
        if att.get("resolved_at"):
            concept_agg[concept]["resolved_count"] += 1

        attempt_summaries.append(
            ClassAttemptSummary(
                id=att["id"],
                student_id=sid,
                student_name=att.get("student_name") or "Student",
                assignment_id=att.get("assignment_id"),
                assignment_title=att.get("assignment_title"),
                language=att["language"],
                category=att["category"],
                concept=concept,
                concept_label=concept_label,
                current_level=int(att.get("current_level", 0)),
                resolved_at=att.get("resolved_at"),
                started_at=att["started_at"],
                seconds_to_fix=_seconds_to_fix(att),
            )
        )

    student_rows: List[ClassStudentRow] = []
    for stu in enrolled:
        s_attempts = student_buckets.get(stu["id"], [])
        last_active = s_attempts[0]["started_at"] if s_attempts else stu.get("enrolled_at")
        student_rows.append(
            ClassStudentRow(
                student_id=stu["id"],
                name=stu["name"],
                email=stu["email"],
                attempts_count=len(s_attempts),
                **_results(s_attempts),
                last_active=last_active,
            )
        )

    concept_heat = sorted(
        (ClassConceptHeat(**item) for item in concept_agg.values()),
        key=lambda c: (c.attempts, c.hints_used),
        reverse=True,
    )

    by_assignment: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for att in raw_attempts:
        if att.get("assignment_id"):
            by_assignment[att["assignment_id"]].append(att)

    return ClassDashboardResponse(
        assignment_results=[
            AssignmentResult(assignment_id=key, students_started=len({a["user_id"] for a in found}), attempts=len(found), **_results(found))
            for key, found in by_assignment.items()
        ],
        class_info=ClassSummary(
            **cls,
            student_count=len(enrolled),
            instructor_name=instructor["name"],
        ),
        students=student_rows,
        concept_heat=concept_heat,
        attempts=attempt_summaries,
    )


@router.get("/classes/{class_id}/attempts/{attempt_id}", response_model=AttemptDetailResponse)
def view_class_attempt_detail(
    class_id: str,
    attempt_id: str,
    instructor: Dict[str, Any] = Depends(require_instructor),
) -> AttemptDetailResponse:
    """Explicit instructor drill-down returning student source code for a single attempt."""
    _require_owned_class(class_id, instructor)
    raw_attempts = attempt_repo.list_attempts_for_class(class_id)
    match = next((a for a in raw_attempts if a["id"] == attempt_id), None)
    if not match:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Attempt not found in this class.",
        )

    hint_events = attempt_repo.get_hint_events(attempt_id)
    return AttemptDetailResponse(
        id=match["id"],
        student_name=match.get("student_name") or "Student",
        assignment_title=match.get("assignment_title"),
        language=match["language"],
        category=match["category"],
        concept=match["concept"],
        buggy_line=int(match["buggy_line"]),
        current_level=int(match.get("current_level", 0)),
        code=match["code"],
        error_text=match["error_text"],
        reflection=match.get("reflection"),
        started_at=match["started_at"],
        resolved_at=match.get("resolved_at"),
        hint_events=hint_events,
    )


@router.get("/classes/{class_id}/export")
def export_class_csv(
    class_id: str,
    instructor: Dict[str, Any] = Depends(require_instructor),
) -> Response:
    """Export class attempts and resolution metrics as downloadable CSV."""
    _require_owned_class(class_id, instructor)
    raw_attempts = attempt_repo.list_attempts_for_class(class_id)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "attempt_id",
            "student_name",
            "student_email",
            "assignment_title",
            "language",
            "category",
            "concept",
            "hints_used",
            "resolved",
            "started_at",
            "resolved_at",
            "seconds_to_fix",
        ]
    )
    for att in raw_attempts:
        writer.writerow(
            [
                att["id"],
                _spreadsheet_safe(att.get("student_name") or ""),
                _spreadsheet_safe(att.get("student_email") or ""),
                _spreadsheet_safe(att.get("assignment_title") or "Free Practice"),
                att["language"],
                att["category"],
                att["concept"],
                int(att.get("current_level", 0)),
                "yes" if att.get("resolved_at") else "no",
                att["started_at"],
                att.get("resolved_at") or "",
                _seconds_to_fix(att) or "",
            ]
        )

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="socracode_class_{class_id}.csv"'
        },
    )
