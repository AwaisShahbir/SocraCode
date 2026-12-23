"""
Password hashing (scrypt) and signed session token helpers using Python stdlib.
Avoids external runtime dependencies while enforcing memory-hard password hashing
and constant-time HMAC verification (Section 8).
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from functools import lru_cache
from typing import Any, Dict, Optional

from app.config import settings


# Values from this public repository. Anyone could sign a session with them.
_PUBLIC_KEYS = {"socracode-local-dev-secret-change-in-production", "change_this_to_a_secure_random_key_in_production"}


@lru_cache(maxsize=1)
def signing_key() -> str:
    """The key from the settings, or a random one that is kept in a private file beside the database."""
    chosen = settings.auth_secret_key.strip()
    if chosen and chosen not in _PUBLIC_KEYS:
        return chosen
    path = os.path.join(os.path.dirname(os.path.abspath(settings.db_path)), ".auth_secret")
    try:
        # O_EXCL: when two processes start together, only one of them makes the key.
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as f:
            f.write(secrets.token_urlsafe(48))
    except FileExistsError:
        pass
    with open(path, encoding="ascii") as f:
        key = f.read().strip()
    if len(key) < 32:
        raise RuntimeError(f"The key in {path} is damaged. Delete the file and start again.")
    return key


def check_production_settings() -> None:
    """A public server must not start with settings that are only safe on a developer's own computer."""
    if settings.environment != "production":
        return
    chosen = settings.auth_secret_key.strip()
    if chosen in _PUBLIC_KEYS or len(chosen) < 32:
        raise RuntimeError("Set SOCRA_AUTH_SECRET to a random value of at least 32 characters.")
    if settings.runner_type == "local":
        raise RuntimeError("RUNNER_TYPE=local runs student code outside the sandbox. Use RUNNER_TYPE=docker.")


def hash_password(password: str) -> str:
    """Hash a plaintext password using scrypt with a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=16384,
        r=8,
        p=1,
        dklen=32,
    )
    return f"scrypt$16384$8$1${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored scrypt hash in constant time."""
    try:
        parts = stored_hash.split("$")
        if len(parts) != 6 or parts[0] != "scrypt":
            return False
        n_val, r_val, p_val = int(parts[1]), int(parts[2]), int(parts[3])
        salt = bytes.fromhex(parts[4])
        expected = bytes.fromhex(parts[5])
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n_val,
            r=r_val,
            p=p_val,
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_session_token(
    user_id: str,
    role: str,
    secret_key: Optional[str] = None,
    expire_minutes: Optional[int] = None,
) -> str:
    """Issue a signed short-lived session token (HMAC-SHA256)."""
    key = (secret_key or signing_key()).encode("utf-8")
    ttl_minutes = expire_minutes if expire_minutes is not None else settings.session_expire_minutes
    now = int(time.time())
    payload = {
        "sub": user_id,
        "role": role,
        "iat": now,
        "exp": now + ttl_minutes * 60,
    }
    payload_b64 = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    sig = hmac.new(key, payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}"


def verify_session_token(
    token: str,
    secret_key: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Validate token signature and expiration; return payload dict or None."""
    try:
        parts = token.split(".")
        if len(parts) != 2:
            return None
        payload_b64, sig_b64 = parts
        key = (secret_key or signing_key()).encode("utf-8")
        expected_sig = hmac.new(key, payload_b64.encode("ascii"), hashlib.sha256).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        if not payload.get("sub"):
            return None
        return payload
    except Exception:
        return None
