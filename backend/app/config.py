import os
from dataclasses import dataclass, field
from typing import List


@dataclass
class Settings:
    """Application settings with environment variable fallbacks."""

    host: str = os.getenv("SOCRA_HOST", "127.0.0.1")
    port: int = int(os.getenv("SOCRA_PORT", "8000"))
    environment: str = os.getenv("SOCRA_ENV", "development")

    # Allowed CORS origins
    cors_origins: List[str] = field(
        default_factory=lambda: [
            origin.strip()
            for origin in os.getenv(
                "SOCRA_CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
            ).split(",")
            if origin.strip()
        ]
    )

    # Runner settings
    # "docker" is the sandbox. "local" runs student code directly on this computer, so it must be chosen on purpose.
    runner_type: str = os.getenv("RUNNER_TYPE", "docker").lower().strip()
    sandbox_image: str = os.getenv("SOCRA_SANDBOX_IMAGE", "socracode-sandbox:latest")
    runner_timeout_seconds: float = float(os.getenv("RUNNER_TIMEOUT_SECONDS", "5.0"))
    # Programs that run at the same time. Each may use 256 MB of memory, so a small server needs a small number.
    max_programs: int = int(os.getenv("SOCRA_MAX_PROGRAMS", "40"))
    runner_max_output_bytes: int = int(os.getenv("RUNNER_MAX_OUTPUT_BYTES", "65536"))

    # Database settings
    db_path: str = os.getenv(
        "SOCRA_DB_PATH",
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "socracode.db"),
    )

    # Auth / session settings
    # Empty: a random key is made for this computer (see app/auth/security.py).
    auth_secret_key: str = os.getenv("SOCRA_AUTH_SECRET", os.getenv("JWT_SECRET_KEY", ""))
    # Empty: anyone can register as an instructor, because the role alone shows nobody's work.
    # Set: registering as an instructor needs this code.
    instructor_code: str = os.getenv("SOCRA_INSTRUCTOR_CODE", "").strip()
    # Only behind a proxy of our own. Otherwise anyone can invent an address and avoid the rate limits.
    trust_proxy: bool = os.getenv("SOCRA_TRUST_PROXY", "") == "1"
    session_expire_minutes: int = int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))
    cookie_name: str = os.getenv("SOCRA_SESSION_COOKIE", "socracode_session")


settings = Settings()
