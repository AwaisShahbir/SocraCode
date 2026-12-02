from fastapi import APIRouter
from app.api.routes_health import router as health_router
from app.api.routes_run import router as run_router
from app.api.routes_attempts import router as attempts_router
from app.api.routes_auth import router as auth_router
from app.api.routes_progress import router as progress_router
from app.api.routes_classes import router as classes_router
from app.api.routes_assignments import router as assignments_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(run_router)
api_router.include_router(attempts_router)
api_router.include_router(progress_router)
api_router.include_router(classes_router)
api_router.include_router(assignments_router)

__all__ = ["api_router"]
