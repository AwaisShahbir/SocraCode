
from app.api import rate_limit
from app.main import app
from helpers import signed_in_client


client = signed_in_client(app)


def test_sliding_window_rate_limiter_blocks_over_limit():
    limiter = rate_limit.SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    assert limiter.check("ip-1")[0] is True
    assert limiter.check("ip-1")[0] is True
    allowed, retry_after = limiter.check("ip-1")
    assert allowed is False
    assert retry_after >= 1
    assert limiter.check("ip-2")[0] is True


def test_runs_and_hints_return_429_when_rate_limited():
    orig_run_max = rate_limit.run_rate_limiter.max_requests
    orig_hint_max = rate_limit.hint_rate_limiter.max_requests
    rate_limit.run_rate_limiter.reset()
    rate_limit.hint_rate_limiter.reset()

    try:
        rate_limit.run_rate_limiter.max_requests = 1
        r1 = client.post("/runs", json={"language": "python", "code": "print(1)"})
        assert r1.status_code == 200
        r2 = client.post("/runs", json={"language": "python", "code": "print(2)"})
        assert r2.status_code == 429
        assert "Retry-After" in r2.headers

        att = client.post(
            "/attempts",
            json={
                "language": "python",
                "source": "web",
                "code": "def f()\n    pass\n",
                "error_text": "SyntaxError: expected ':'",
            },
        )
        assert att.status_code == 201
        attempt_id = att.json()["id"]

        rate_limit.hint_rate_limiter.max_requests = 1
        h1 = client.post(f"/attempts/{attempt_id}/hint")
        assert h1.status_code == 200
        h2 = client.post(f"/attempts/{attempt_id}/hint")
        assert h2.status_code == 429
        assert "Retry-After" in h2.headers
    finally:
        rate_limit.run_rate_limiter.max_requests = orig_run_max
        rate_limit.hint_rate_limiter.max_requests = orig_hint_max
        rate_limit.run_rate_limiter.reset()
        rate_limit.hint_rate_limiter.reset()
