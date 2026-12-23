import hmac
from typing import Any, Dict, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.api.rate_limit import address_failures, class_code_failures, client_key, refuse_if_blocked, registration_limiter, sign_in_failures
from app.auth.security import (
    create_session_token,
    hash_password,
    verify_password,
    verify_session_token,
)
from app.config import settings
from app.db.repository import ClassRepository, UserRepository

router = APIRouter(tags=["Authentication"])
_NO_ACCOUNT_HASH = hash_password("no account has this password")
user_repo = UserRepository()
class_repo = ClassRepository()


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    email: str = Field(..., min_length=3, max_length=160)
    password: str = Field(..., min_length=6, max_length=128)
    role: Literal["student", "instructor"] = Field(default="student")
    join_code: Optional[str] = Field(default=None, description="Optional class join code")
    instructor_code: Optional[str] = Field(default=None, max_length=128, description="Only needed when the server has one")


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
    # Only for the VS Code extension. A web page gets the session as a cookie that its scripts cannot read.
    access_token: Optional[str] = None
    token_type: str = "bearer"
    joined_class_id: Optional[str] = None


def _for_extension(request: Request) -> bool:
    return request.headers.get("X-SocraCode-Client", "") == "extension"


def _check_instructor_code(req: RegisterRequest, address: str) -> None:
    if not settings.instructor_code:
        return
    given = (req.instructor_code or "").strip()
    if not hmac.compare_digest(given.encode("utf-8"), settings.instructor_code.encode("utf-8")):
        address_failures.check(address)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="The instructor code is not correct.")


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


def _open_session(user: Dict[str, Any], request: Request, response: Response, joined_class_id: Optional[str] = None) -> AuthResponse:
    token = create_session_token(user_id=user["id"], role=user["role"])
    for_extension = _for_extension(request)
    if not for_extension:
        _set_session_cookie(response, token)
    return AuthResponse(
        user=UserPublic(**UserRepository.to_public_dict(user)),
        access_token=token if for_extension else None,
        joined_class_id=joined_class_id,
    )


@router.get("/auth/options")
def sign_up_options() -> Dict[str, bool]:
    """Tells the sign-up form whether this server asks instructors for a code."""
    return {"instructor_code_required": bool(settings.instructor_code)}


@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(req: RegisterRequest, request: Request, response: Response) -> AuthResponse:
    """Register a student or instructor account and open a session."""
    address = client_key(request)
    refuse_if_blocked(address_failures.wait_seconds(address))
    allowed, waits = registration_limiter.check(address)
    refuse_if_blocked(0 if allowed else waits)
    if req.role == "instructor":
        _check_instructor_code(req, address)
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
        refuse_if_blocked(class_code_failures.wait_seconds(address))
        target_class = class_repo.get_class_by_join_code(req.join_code)
        if not target_class:
            class_code_failures.check(address)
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

    return _open_session(user, request, response, joined_class_id)


@router.post("/auth/login", response_model=AuthResponse)
def login(req: LoginRequest, request: Request, response: Response) -> AuthResponse:
    """Authenticate an existing account and issue an HTTP-only session cookie + token."""
    address = client_key(request)
    pair = f"{address} {req.email.strip().lower()}"
    refuse_if_blocked(max(sign_in_failures.wait_seconds(pair), address_failures.wait_seconds(address)))
    user = user_repo.get_by_email(req.email)
    # An unknown email takes as long as a wrong password, so the time does not tell which emails exist.
    correct = verify_password(req.password, user["password_hash"] if user else _NO_ACCOUNT_HASH)
    if not user or not correct:
        sign_in_failures.check(pair)
        address_failures.check(address)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    sign_in_failures.forget(pair)

    return _open_session(user, request, response)


@router.post("/auth/logout")
def logout(response: Response) -> Dict[str, str]:
    """Clear the active session cookie."""
    response.delete_cookie(key=settings.cookie_name, path="/")
    return {"status": "logged_out"}


@router.get("/me", response_model=UserPublic)
def get_me(user: Dict[str, Any] = Depends(require_current_user)) -> UserPublic:
    """Return the authenticated user's profile."""
    return UserPublic(**user)


class DeleteAccountRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)


@router.delete("/me/history", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_history(user: Dict[str, Any] = Depends(require_current_user)) -> None:
    """Delete all programs, hints and progress of the signed-in person. The account stays."""
    user_repo.delete_history(user["id"])


@router.post("/me/delete", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_account(
    req: DeleteAccountRequest, request: Request, response: Response, user: Dict[str, Any] = Depends(require_current_user)
) -> None:
    """Delete the account and everything in it. The password proves that it is really the owner."""
    pair = f"{client_key(request)} {user['email']}"
    refuse_if_blocked(sign_in_failures.wait_seconds(pair))
    stored = user_repo.get_by_id(user["id"])
    if not stored or not verify_password(req.password, stored["password_hash"]):
        sign_in_failures.check(pair)
        # Not 401: the session itself is fine, so the page must not sign the person out.
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="The password is not correct. Nothing was deleted.")
    user_repo.delete_account(user["id"])
    response.delete_cookie(key=settings.cookie_name, path="/")
