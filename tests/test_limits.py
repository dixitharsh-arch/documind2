from app.auth.limits import RateLimiter


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_allows_up_to_the_limit_then_blocks():
    limiter = RateLimiter(limit=3, window=60, clock=Clock())
    for _ in range(3):
        assert limiter.retry_after("a") == 0
        limiter.record("a")

    assert limiter.retry_after("a") > 0


def test_the_wait_shrinks_and_ends_when_the_window_passes():
    clock = Clock()
    limiter = RateLimiter(limit=2, window=60, clock=clock)
    limiter.record("a")
    limiter.record("a")
    assert limiter.retry_after("a") == 61

    clock.now = 30
    assert 0 < limiter.retry_after("a") < 61

    clock.now = 61
    assert limiter.retry_after("a") == 0


def test_keys_are_independent():
    limiter = RateLimiter(limit=1, window=60, clock=Clock())
    limiter.record("a")

    assert limiter.retry_after("a") > 0
    assert limiter.retry_after("b") == 0


def test_reset_forgets_a_key():
    limiter = RateLimiter(limit=1, window=60, clock=Clock())
    limiter.record("a")
    limiter.reset("a")

    assert limiter.retry_after("a") == 0