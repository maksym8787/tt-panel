import asyncio
import time
import secrets

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

import config
from auth import (
    load_panel_db, update_panel_db, hash_password, verify_password,
    check_session, require_auth, check_rate_limit, _hash_token, needs_rehash,
    setup_locked, request_is_secure, MIN_PASSWORD_LEN,
    record_login_failure, clear_login_failures, login_security_status, _fmt_wait,
    client_ip_known, device_key, issue_device, touch_device, device_failure,
    check_global_budget, record_global_failure, global_budget_status,
    new_session, list_sessions, revoke_sessions, SESSION_ABSOLUTE_MAX,
    DEVICE_COOKIE, DEVICE_TTL, totp_enabled, totp_match, totp_new_secret,
)
from routes import app


def _set_session_cookie(resp, token, ttl, secure):
    # The server enforces the idle timeout; the cookie only has to outlive it.
    resp.set_cookie(
        "tt_session", token,
        httponly=True,
        secure=secure,
        max_age=max(ttl, SESSION_ABSOLUTE_MAX),
        samesite="strict" if secure else "lax",
        path="/",
    )


def _set_device_cookie(resp, token, secure):
    resp.set_cookie(
        DEVICE_COOKIE, token,
        httponly=True,
        secure=secure,
        max_age=DEVICE_TTL,
        samesite="strict" if secure else "lax",
        path="/",
    )


@app.post("/api/setup")
async def setup_admin(request: Request):
    if setup_locked():
        raise HTTPException(
            409,
            "Panel database was lost or corrupted. Setup is locked to prevent takeover. "
            "Restore panel.json from a backup, or remove panel.corrupt on the server to re-run setup.",
        )
    db = await asyncio.to_thread(load_panel_db)
    if db.get("admin_password_hash"):
        raise HTTPException(400, "Already configured. Use change-password instead.")
    body = await request.json()
    pw = body.get("password", "")
    if len(pw) < MIN_PASSWORD_LEN:
        raise HTTPException(400, "Password must be at least %d characters" % MIN_PASSWORD_LEN)
    new_hash = await asyncio.to_thread(hash_password, pw)

    def _mutate(d):
        if d.get("admin_password_hash"):
            raise HTTPException(400, "Already configured. Use change-password instead.")
        d["admin_password_hash"] = new_hash
        d["sessions"] = {}

    await asyncio.to_thread(update_panel_db, _mutate)
    return {"ok": True}


@app.post("/api/login")
async def login(request: Request):
    ip_known = client_ip_known(request)
    client_ip = request.client.host if request.client else "unknown"
    dev = await asyncio.to_thread(device_key, request)
    ua = request.headers.get("user-agent", "")

    if ip_known:
        check_rate_limit(client_ip)
    elif not dev:
        check_global_budget()

    body = await request.json()
    pw = str(body.get("password", ""))
    code = str(body.get("code", "") or "")
    db = await asyncio.to_thread(load_panel_db)
    stored = db.get("admin_password_hash", "")
    if not stored:
        raise HTTPException(400, "Setup required")

    ok = await asyncio.to_thread(verify_password, pw, stored)
    totp = db.get("totp") or {}
    step = None
    if ok and totp_enabled(db):
        step = totp_match(totp.get("secret", ""), code, totp.get("last_step"))
        ok = step is not None

    if not ok:
        # One message for both factors, so a guess reveals nothing about which was wrong.
        if dev:
            await asyncio.to_thread(device_failure, dev)
            raise HTTPException(401, "Wrong password or code")
        if ip_known:
            banned = await asyncio.to_thread(record_login_failure, client_ip, ua)
            if banned:
                raise HTTPException(429, "Too many attempts. Try again in %s." % _fmt_wait(banned))
        else:
            await asyncio.to_thread(record_global_failure, ua)
        raise HTTPException(401, "Wrong password or code")

    token = secrets.token_hex(32)
    token_hash = _hash_token(token)
    new_hash = await asyncio.to_thread(hash_password, pw) if needs_rehash(stored) else None
    holder = {}

    def _mutate(d):
        ttl = new_session(token_hash, ua, d)
        if new_hash:
            d["admin_password_hash"] = new_hash
        if step is not None:
            d.setdefault("totp", {})["last_step"] = step
        if dev:
            touch_device(dev, d)
        else:
            holder["device"] = issue_device(ua, d)
        return ttl

    session_ttl = await asyncio.to_thread(update_panel_db, _mutate)
    if ip_known:
        await asyncio.to_thread(clear_login_failures, client_ip)

    secure = request_is_secure(request)
    resp = JSONResponse({"ok": True})
    _set_session_cookie(resp, token, session_ttl, secure)
    if holder.get("device"):
        _set_device_cookie(resp, holder["device"], secure)
    return resp


@app.post("/api/logout")
async def logout(request: Request):
    token = request.cookies.get("tt_session")
    if token:
        def _mutate(d):
            d.get("sessions", {}).pop(_hash_token(token), None)

        await asyncio.to_thread(update_panel_db, _mutate)
    resp = JSONResponse({"ok": True})
    resp.delete_cookie("tt_session", path="/")
    return resp


@app.get("/api/auth-status")
async def auth_status(request: Request):
    db = await asyncio.to_thread(load_panel_db)
    authed = await asyncio.to_thread(check_session, request)
    return {
        "authenticated": authed,
        "setup_required": not db.get("admin_password_hash") and not setup_locked(),
        "setup_locked": setup_locked(),
        "min_password_len": MIN_PASSWORD_LEN,
        # Needed before login so the form can ask for the code up front.
        "totp": totp_enabled(db),
    }


@app.get("/api/security/logins")
async def security_logins(request: Request):
    """Lockouts, recent failed logins and the shared attempt budget."""
    await require_auth(request)
    data = await asyncio.to_thread(login_security_status)
    data["behind_proxy"] = not client_ip_known(request)
    data["budget"] = global_budget_status()
    return data


@app.get("/api/sessions")
async def get_sessions(request: Request):
    await require_auth(request)
    request.state.device_key = await asyncio.to_thread(device_key, request)
    data = await asyncio.to_thread(list_sessions, request)
    mine = request.state.device_key
    for d in data["devices"]:
        d["current"] = bool(mine and mine.startswith(d["id"]))
    return data


@app.post("/api/sessions/revoke")
async def revoke(request: Request):
    await require_auth(request)
    body = await request.json()
    request.state.device_key = await asyncio.to_thread(device_key, request)
    removed = await asyncio.to_thread(
        revoke_sessions, request,
        str(body.get("session") or "") or None,
        bool(body.get("others")),
        str(body.get("device") or "") or None)
    return {"ok": True, "removed": removed}


# Signed-in actions that re-check the admin password. A stolen session must not
# turn into an unlimited password oracle: 5 wrong answers per 5 minutes.
_reauth_failures = []
REAUTH_MAX, REAUTH_WINDOW = 5, 300


def _reauth_check():
    now = time.time()
    _reauth_failures[:] = [t for t in _reauth_failures if now - t < REAUTH_WINDOW]
    if len(_reauth_failures) >= REAUTH_MAX:
        raise HTTPException(429, "Too many wrong attempts, try again in a few minutes")


def _reauth_failed(msg):
    _reauth_failures.append(time.time())
    raise HTTPException(401, msg)


@app.post("/api/change-password")
async def change_admin_password(request: Request):
    await require_auth(request)
    body = await request.json()
    current = body.get("current_password", "")
    pw = body.get("password", "")
    if len(pw) < MIN_PASSWORD_LEN:
        raise HTTPException(400, "Password must be at least %d characters" % MIN_PASSWORD_LEN)
    _reauth_check()
    db = await asyncio.to_thread(load_panel_db)
    stored = db.get("admin_password_hash", "")
    # Always required: a stolen session must not be enough to lock the owner out.
    if not stored or not await asyncio.to_thread(verify_password, current, stored):
        _reauth_failed("Current password is wrong")
    new_hash = await asyncio.to_thread(hash_password, pw)

    def _mutate(d):
        d["admin_password_hash"] = new_hash
        d["sessions"] = {}

    await asyncio.to_thread(update_panel_db, _mutate)
    resp = JSONResponse({"ok": True})
    resp.delete_cookie("tt_session", path="/")
    return resp


# ── Two-factor authentication ───────────────────────────────────

@app.get("/api/totp")
async def totp_status(request: Request):
    await require_auth(request)
    db = await asyncio.to_thread(load_panel_db)
    return {"enabled": totp_enabled(db)}


@app.post("/api/totp/setup")
async def totp_setup(request: Request):
    """Start enrolment: a fresh secret that becomes active only once confirmed."""
    await require_auth(request)
    from services import get_domain
    secret = totp_new_secret()

    def _mutate(d):
        if totp_enabled(d):
            raise HTTPException(400, "Two-factor authentication is already on")
        d["totp_pending"] = secret

    await asyncio.to_thread(update_panel_db, _mutate)
    label = "TrustTunnel:%s" % get_domain()
    uri = "otpauth://totp/%s?secret=%s&issuer=TrustTunnel&digits=6&period=30" % (
        label.replace(" ", "%20"), secret)
    return {"secret": secret, "uri": uri}


@app.post("/api/totp/enable")
async def totp_enable(request: Request):
    await require_auth(request)
    body = await request.json()
    code = body.get("code", "")

    def _mutate(d):
        secret = d.get("totp_pending")
        if not secret:
            raise HTTPException(400, "Start the setup first")
        step = totp_match(secret, code)
        if step is None:
            raise HTTPException(400, "The code does not match. Check the time on your phone and try again.")
        d["totp"] = {"enabled": True, "secret": secret, "last_step": step}
        d.pop("totp_pending", None)

    await asyncio.to_thread(update_panel_db, _mutate)
    return {"ok": True}


@app.post("/api/totp/disable")
async def totp_disable(request: Request):
    await require_auth(request)
    body = await request.json()
    _reauth_check()
    db = await asyncio.to_thread(load_panel_db)
    if not await asyncio.to_thread(verify_password, str(body.get("password", "")), db.get("admin_password_hash", "")):
        _reauth_failed("Wrong password or code")
    t = db.get("totp") or {}
    if totp_enabled(db) and totp_match(t.get("secret", ""), body.get("code", ""), t.get("last_step")) is None:
        _reauth_failed("Wrong password or code")

    def _mutate(d):
        d.pop("totp", None)
        d.pop("totp_pending", None)

    await asyncio.to_thread(update_panel_db, _mutate)
    return {"ok": True}
