from typing import Any, Dict, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.auth.security import (
    create_session_token,
    hash_password,
    verify_password,
    verify_session_token,
)
from app.config import settings
from app.db.repository import ClassRepository, UserRepository

router = APIRouter(tags=["Authentication"])
user_repo = UserRepository()
class_repo = ClassRepository()


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    email: str = Field(..., min_length=3, max_length=160)
    password: str = Field(..., min_length=6, max_length=128)
    role: Literal["student", "instructor"] = Field(default="student")
    join_code: Optional[str] = Field(default=None, description="Optional class join code")


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)


class UserPublic(BaseModel):
    id: str
    name: str
    email: str
    role: str
    created_at: str


class AuthResponse(BaseModel):
    user: UserPublic
    access_token: str
    token_type: str = "bearer"
    joined_class_id: Optional[str] = None


def _extract_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    cookie_token = request.cookies.get(settings.cookie_name)
    return cookie_token.strip() if cookie_token else None


def get_optional_current_user(request: Request) -> Optional[Dict[str, Any]]:
    """Return authenticated user dict if a valid session cookie or bearer token is present."""
    token = _extract_token(request)
    if not token:
        return None
    payload = verify_session_token(token)
    if not payload:
        return None
    user = user_repo.get_by_id(payload["sub"])
    if not user:
        return None
    return UserRepository.to_public_dict(user)


def require_current_user(
    user: Optional[Dict[str, Any]] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    """Enforce valid authentication."""
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Sign in to access this resource.",
        )
    return user


def require_instructor(
    user: Dict[str, Any] = Depends(require_current_user),
) -> Dict[str, Any]:
    """Enforce instructor role."""
    if user.get("role") != "instructor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructor role is required for this action.",
        )
    return user


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.environment == "production",
        max_age=settings.session_expire_minutes * 60,
        path="/",
    )


@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(req: RegisterRequest, response: Response) -> AuthResponse:
    """Register a student or instructor account and open a session."""
    if "@" not in req.email or "." not in req.email.split("@")[-1]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Enter a valid email address.",
        )

    if user_repo.get_by_email(req.email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    joined_class_id: Optional[str] = None
    target_class = None
    if req.join_code and req.join_code.strip():
        target_class = class_repo.get_class_by_join_code(req.join_code)
        if not target_class:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Class join code was not found. Check the code with your instructor.",
            )

    user = user_repo.create_user(
        name=req.name,
        email=req.email,
        password_hash=hash_password(req.password),
        role=req.role,
    )

    if target_class and req.role == "student":
        class_repo.enroll_student(target_class["id"], user["id"])
        joined_class_id = target_class["id"]

    token = create_session_token(user_id=user["id"], role=user["role"])
    _set_session_cookie(response, token)
    return AuthResponse(
        user=UserPublic(**UserRepository.to_public_dict(user)),
        access_token=token,
        joined_class_id=joined_class_id,
    )


@router.post("/auth/login", response_model=AuthResponse)
def login(req: LoginRequest, response: Response) -> AuthResponse:
    """Authenticate an existing account and issue an HTTP-only session cookie + token."""
    user = user_repo.get_by_email(req.email)
    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_session_token(user_id=user["id"], role=user["role"])
    _set_session_cookie(response, token)
    return AuthResponse(
        user=UserPublic(**UserRepository.to_public_dict(user)),
        access_token=token,
    )


@router.post("/auth/logout")
def logout(response: Response) -> Dict[str, str]:
    """Clear the active session cookie."""
    response.delete_cookie(key=settings.cookie_name, path="/")
    return {"status": "logged_out"}


@router.get("/me", response_model=UserPublic)
def get_me(user: Dict[str, Any] = Depends(require_current_user)) -> UserPublic:
    """Return the authenticated user's profile."""
    return UserPublic(**user)
