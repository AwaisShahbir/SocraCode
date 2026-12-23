import os
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from fastapi import HTTPException, Request, status

from app.config import settings


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by client identifier."""

    def __init__(self, max_requests: int, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> Tuple[bool, int]:
        """Record a request if under limit. Returns (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.max_requests:
                oldest = bucket[0]
                retry_after = max(1, int(self.window_seconds - (now - oldest)) + 1)
                return False, retry_after

            bucket.append(now)
            return True, 0

    def wait_seconds(self, key: str) -> int:
        """How long this key is blocked, without counting a request. 0 means it is not."""
        now = time.monotonic()
        with self._lock:
            recent = [t for t in self._buckets.get(key, ()) if t > now - self.window_seconds]
            return int(self.window_seconds - (now - recent[0])) + 1 if len(recent) >= self.max_requests else 0

    def forget(self, key: str) -> None:
        with self._lock:
            self._buckets.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


def client_key(request: Request) -> str:
    if settings.trust_proxy:
        # The last address is the one our own proxy added; the ones before it can be invented.
        forwarded = request.headers.get("X-Forwarded-For", "").split(",")[-1].strip()
        if forwarded:
            return forwarded
    return request.client.host if request.client else "unknown"


run_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("SOCRA_RATE_LIMIT_RUNS", "30")),
    window_seconds=60,
)
hint_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("SOCRA_RATE_LIMIT_HINTS", "60")),
    window_seconds=60,
)
# Creating an attempt may re-run the program to read its values, so it is limited like a run.
attempt_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("SOCRA_RATE_LIMIT_ATTEMPTS", "60")),
    window_seconds=60,
)


# Only wrong answers count, so a whole class behind one address can still sign in.
sign_in_failures = SlidingWindowRateLimiter(max_requests=int(os.getenv("SOCRA_SIGN_IN_FAILURES", "8")), window_seconds=900)
address_failures = SlidingWindowRateLimiter(max_requests=60, window_seconds=900)
class_code_failures = SlidingWindowRateLimiter(max_requests=60, window_seconds=900)
registration_limiter = SlidingWindowRateLimiter(max_requests=int(os.getenv("SOCRA_RATE_LIMIT_SIGNUPS", "60")), window_seconds=3600)


def refuse_if_blocked(waits: int) -> None:
    if waits:
        minutes = max(1, round(waits / 60))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many attempts. Try again in {minutes} minute{'' if minutes == 1 else 's'}.",
            headers={"Retry-After": str(waits)},
        )


def enforce_attempt_rate_limit(request: Request) -> None:
    allowed, retry_after = attempt_rate_limiter.check(f"attempt:{client_key(request)}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many programs were analysed in a short time. Wait a few seconds and try again.",
            headers={"Retry-After": str(retry_after)},
        )


def enforce_run_rate_limit(request: Request) -> None:
    allowed, retry_after = run_rate_limiter.check(f"run:{client_key(request)}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many code runs in a short time. Wait a few seconds and try again.",
            headers={"Retry-After": str(retry_after)},
        )


def enforce_hint_rate_limit(request: Request) -> None:
    allowed, retry_after = hint_rate_limiter.check(f"hint:{client_key(request)}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many hint requests in a short time. Take a moment to review the current hint.",
            headers={"Retry-After": str(retry_after)},
        )
