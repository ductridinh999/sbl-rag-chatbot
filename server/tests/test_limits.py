from limits import DAY, RateLimiter, visitor_address


def test_limits_reset_with_time():
    now = [0.0]
    limiter = RateLimiter(per_minute=1, per_day=2, clock=lambda: now[0])
    assert limiter.check("a") is None
    assert limiter.check("a") == "minute"
    assert limiter.check("b") is None
    assert limiter.check("c") == "day"
    now[0] = DAY
    assert limiter.check("a") is None
    assert list(limiter.visitors) == ["a"]


def test_visitor_address_ignores_faked_entries():
    assert visitor_address("proxy", "fake, real", 1) == "real"
    assert visitor_address("proxy", "fake, real, cdn", 2) == "real"
    assert visitor_address("peer", "fake", 0) == "peer"
    assert visitor_address("peer", None, 1) == "peer"
