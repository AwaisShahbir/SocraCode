from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.api import api_router
from app.auth.security import check_production_settings
from app.db.database import init_db
from app.runner import SandboxBusy
from app.runner.live import live_programs


@asynccontextmanager
async def lifespan(app: FastAPI):
    check_production_settings()
    # Initialize SQLite database schema
    init_db()
    yield
    live_programs.stop_all()


app = FastAPI(
    title="SocraCode Analysis Backend",
    description="Socratic tutoring analysis engine and sandboxed code execution backend",
    version="0.1.0",
    lifespan=lifespan,
)

# Enable CORS for the web portal and local extension dev
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.exception_handler(SandboxBusy)
def sandbox_busy(request: Request, exc: SandboxBusy) -> JSONResponse:
    return JSONResponse({"detail": "Many programs are running now. Try again in a minute."}, status_code=503)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=True)
