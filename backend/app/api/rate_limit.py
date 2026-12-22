import os
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from fastapi import HTTPException, Request, status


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

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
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


def enforce_attempt_rate_limit(request: Request) -> None:
    allowed, retry_after = attempt_rate_limiter.check(f"attempt:{_client_key(request)}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many programs were analysed in a short time. Wait a few seconds and try again.",
            headers={"Retry-After": str(retry_after)},
        )


def enforce_run_rate_limit(request: Request) -> None:
    allowed, retry_after = run_rate_limiter.check(f"run:{_client_key(request)}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many code runs in a short time. Wait a few seconds and try again.",
            headers={"Retry-After": str(retry_after)},
        )


def enforce_hint_rate_limit(request: Request) -> None:
    allowed, retry_after = hint_rate_limiter.check(f"hint:{_client_key(request)}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many hint requests in a short time. Take a moment to review the current hint.",
            headers={"Retry-After": str(retry_after)},
        )
