import time

import auth


RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # "12345678901234567890"


def test_totp_rfc6238_vectors():
    # RFC 6238 appendix B (SHA-1), truncated to 6 digits.
    for at, code in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (2000000000, "279037")):
        assert auth.totp_code(RFC_SECRET, at) == code
        assert auth.totp_match(RFC_SECRET, code, at=at) == int(at // 30)


def test_totp_window_and_replay():
    at = 1234567890
    prev = auth.totp_code(RFC_SECRET, at - 30)
    assert auth.totp_match(RFC_SECRET, prev, at=at) is not None          # one step of clock drift
    assert auth.totp_match(RFC_SECRET, auth.totp_code(RFC_SECRET, at - 90), at=at) is None
    step = auth.totp_match(RFC_SECRET, auth.totp_code(RFC_SECRET, at), at=at)
    assert auth.totp_match(RFC_SECRET, auth.totp_code(RFC_SECRET, at), last_step=step, at=at) is None
    assert auth.totp_match(RFC_SECRET, "12345", at=at) is None
    assert auth.totp_match(RFC_SECRET, "abcdef", at=at) is None


def test_session_slides_until_absolute_cap():
    now = 1_000_000.0
    ttl = 3600
    s = {"created": now - 100, "last": now - 10}
    assert auth._session_alive(s, ttl, now)
    assert not auth._session_alive({"created": now - 100, "last": now - 3700}, ttl, now)
    old = {"created": now - auth.SESSION_ABSOLUTE_MAX - 1, "last": now - 5}
    assert not auth._session_alive(old, ttl, now)


def test_global_budget_limits_unknown_browsers():
    import pytest
    from fastapi import HTTPException
    auth._global_fails.clear()
    for _ in range(auth.GLOBAL_FAIL_BUDGET):
        auth.check_global_budget()
        auth._global_fails.append(time.time())
    with pytest.raises(HTTPException) as e:
        auth.check_global_budget()
    assert e.value.status_code == 429
    # The wait is bounded by the budget period, never a long lockout.
    assert "1m" in e.value.detail or "s." in e.value.detail
    auth._global_fails.clear()
