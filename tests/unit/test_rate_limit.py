from app.api.rate_limit import RunRateLimiter


def test_run_limiter_expires_entries_at_the_window_boundary():
    now = [100.0]
    limiter = RunRateLimiter(2, window_seconds=60, clock=lambda: now[0])

    assert limiter.acquire() is None
    assert limiter.acquire() is None
    assert limiter.acquire() == 60

    now[0] += 60
    assert limiter.acquire() is None
