from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.api.routes_auth import require_current_user, require_instructor
from app.db.repository import AssignmentRepository, ClassRepository
from app.text import ProgramText

router = APIRouter(tags=["Assignments"])
assignment_repo = AssignmentRepository()
class_repo = ClassRepository()


class CreateAssignmentRequest(BaseModel):
    class_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1, max_length=120)
    language: str = Field(default="python")
    description: str = Field(..., min_length=1, max_length=4000)
    starter_code: ProgramText = Field(default="")
    reference_solution: Optional[ProgramText] = Field(
        default=None,
        description="Server-only hidden reference solution; never sent to clients",
    )
    constraints: str = Field(default="")
    max_level_allowed: int = Field(default=4, ge=1, le=5)


class AssignmentPublic(BaseModel):
    id: str
    class_id: str
    class_name: Optional[str] = None
    title: str
    language: str
    description: str
    starter_code: str
    constraints: str
    max_level_allowed: int
    has_reference_solution: bool = False
    created_at: str


def _normalize_language(lang: str) -> str:
    norm = lang.lower().strip()
    if norm in ("cpp", "c++"):
        norm = "cpp"
    if norm not in ("python", "java", "cpp"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported language '{lang}'. Choose python, java, or cpp.",
        )
    return norm


def _assert_can_access_class(class_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
    cls = class_repo.get_class(class_id)
    if not cls:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Class not found.",
        )
    if user["role"] == "instructor":
        if cls["instructor_id"] != user["id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this class.",
            )
    else:
        enrolled = class_repo.list_classes_for_student(user["id"])
        if not any(item["id"] == class_id for item in enrolled):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not enrolled in this class.",
            )
    return cls


@router.post("/assignments", response_model=AssignmentPublic, status_code=status.HTTP_201_CREATED)
def create_assignment(
    req: CreateAssignmentRequest,
    instructor: Dict[str, Any] = Depends(require_instructor),
) -> AssignmentPublic:
    """Create an assignment inside an instructor's class. Reference solution stays server-only."""
    cls = class_repo.get_class(req.class_id)
    if not cls:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found.")
    if cls["instructor_id"] != instructor["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the class instructor can add assignments.",
        )

    norm_lang = _normalize_language(req.language)
    created = assignment_repo.create_assignment(
        class_id=req.class_id,
        title=req.title,
        language=norm_lang,
        description=req.description,
        starter_code=req.starter_code,
        reference_solution=req.reference_solution,
        constraints=req.constraints,
        max_level_allowed=req.max_level_allowed,
    )
    created["class_name"] = cls["name"]
    return AssignmentPublic(**created)


@router.get("/assignments", response_model=List[AssignmentPublic])
def list_assignments(
    class_id: Optional[str] = Query(default=None),
    user: Dict[str, Any] = Depends(require_current_user),
) -> List[AssignmentPublic]:
    """List assignments visible to the signed-in user without reference solutions."""
    if class_id:
        cls = _assert_can_access_class(class_id, user)
        items = assignment_repo.list_public_assignments_for_class(class_id)
        for item in items:
            item["class_name"] = cls["name"]
        return [AssignmentPublic(**item) for item in items]

    items = assignment_repo.list_public_assignments_for_user(user["id"], user["role"])
    return [AssignmentPublic(**item) for item in items]


@router.get("/assignments/{assignment_id}", response_model=AssignmentPublic)
def get_assignment(
    assignment_id: str,
    user: Dict[str, Any] = Depends(require_current_user),
) -> AssignmentPublic:
    """Return a single assignment's public fields (reference solution never leaves the server)."""
    item = assignment_repo.get_public_assignment(assignment_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found.")
    cls = _assert_can_access_class(item["class_id"], user)
    item["class_name"] = cls["name"]
    return AssignmentPublic(**item)
