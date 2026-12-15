import asyncio
import base64
import copy
import hashlib
import hmac
import json
import os
import re
import secrets
import struct
import threading
import time

from fastapi import HTTPException

from config import PANEL_DIR, PANEL_DB, logger

# Re-entrant: several call sites legitimately nest load/save inside an
# update_panel_db() transaction. A plain Lock deadlocks there.
_panel_lock = threading.RLock()
_panel_cache = None
_panel_mtime = 0.0

# Written when panel.json turns out to be unreadable. While it exists we refuse
# to treat the panel as "unconfigured", so a corrupted DB cannot be used to
# re-run /api/setup and take the panel over.
PANEL_CORRUPT_FLAG = PANEL_DIR / "panel.corrupt"

_default_panel = {"admin_password_hash": "", "sessions": {}, "panel_settings": {"session_ttl": 86400}}

_login_attempts = {}
_login_lock = threading.Lock()
LOGIN_MAX_ATTEMPTS = 5
LOGIN_WINDOW = 300
MIN_PASSWORD_LEN = 12

# The panel is reachable from the internet, so a fixed 5-per-5-minutes window is
# not enough on its own: an attacker simply waits it out. Each further batch of
# failures from the same IP escalates the lockout, and bans survive a restart.
LOCKOUT_STEPS = (300, 900, 3600, 21600, 86400)
FAILED_LOG_MAX = 100
BAN_STORE_MAX = 500

# ip -> {"fails": int, "until": ts, "level": int}
_login_state = {}
_bans_loaded = False

PBKDF2_ITERATIONS = 200_000

# Behind the endpoint's reverse proxy every visitor arrives from 127.0.0.1: the
# proxy does not forward the client address. Per-IP lockouts would then lock
# out everyone at once, the owner included. Instead:
#   * a browser that has logged in before carries a "trusted device" cookie and
#     is never throttled by strangers' failures;
#   * everyone else shares a small budget of failed attempts per minute, so a
#     brute force is slowed to a crawl but can lock the owner out for at most a
#     minute, never for a day.
DEVICE_COOKIE = "tt_dev"
DEVICE_TTL = 90 * 86400
DEVICE_MAX = 20
DEVICE_MAX_FAILS = 10
GLOBAL_FAIL_BUDGET = 10          # failed attempts ...
GLOBAL_FAIL_PERIOD = 60          # ... per this many seconds, for unknown browsers
BRUTEFORCE_ALERT_AT = 30         # failures within BRUTEFORCE_WINDOW -> Telegram
BRUTEFORCE_WINDOW = 900

# Sessions slide: each request within session_ttl of the last one keeps the
# session alive, up to SESSION_ABSOLUTE_MAX after login.
SESSION_ABSOLUTE_MAX = 7 * 86400
SESSION_TOUCH_EVERY = 60
SESSION_MAX = 50

_global_fails = []               # timestamps of recent failures from unknown browsers
_global_lock = threading.Lock()


def _deep_copy_panel(d):
    return copy.deepcopy(d) if isinstance(d, dict) else dict(d)


def _atomic_write_json(path, data):
    """Write JSON 0600, durably (fsync + atomic rename), never leaving a partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(str(path.parent), 0o700)
    except OSError:
        pass
    tmp = path.with_suffix(".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    os.replace(str(tmp), str(path))
    try:
        os.chmod(str(path), 0o600)
    except OSError:
        pass
    try:
        dfd = os.open(str(path.parent), os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except OSError:
        pass


def setup_locked() -> bool:
    """True when panel.json was lost/corrupted and setup must not be re-run blindly."""
    return PANEL_CORRUPT_FLAG.exists()


def _mark_corrupt(reason: str):
    ts = time.strftime("%Y%m%d-%H%M%S")
    backup = PANEL_DB.with_name("panel.json.corrupt-%s" % ts)
    try:
        PANEL_DB.rename(backup)
    except OSError as e:
        logger.error("Could not back up corrupted %s: %s", PANEL_DB, e)
        backup = None
    logger.error(
        "%s is unreadable (%s). Admin authentication is LOCKED to prevent takeover. "
        "Restore a backup (%s) or delete %s to re-run setup.",
        PANEL_DB, reason, backup or "n/a", PANEL_CORRUPT_FLAG,
    )
    try:
        PANEL_DIR.mkdir(parents=True, exist_ok=True)
        PANEL_CORRUPT_FLAG.write_text(
            "panel.json was unreadable at %s (%s).\n"
            "Backup: %s\n"
            "Restore it, or delete this file to allow /api/setup to run again.\n"
            % (ts, reason, backup or "n/a")
        )
        os.chmod(str(PANEL_CORRUPT_FLAG), 0o600)
    except OSError:
        pass


def _load_unlocked():
    """Read the panel DB. Caller must hold _panel_lock. Returns the cached object."""
    global _panel_cache, _panel_mtime
    if PANEL_DB.exists():
        try:
            mt = PANEL_DB.stat().st_mtime
            if _panel_cache is not None and mt == _panel_mtime:
                return _panel_cache
            data = json.loads(PANEL_DB.read_text())
            if not isinstance(data, dict):
                raise ValueError("panel.json must be a JSON object")
            _panel_cache = data
            _panel_mtime = mt
            return data
        except OSError:
            # A read error (EMFILE, EIO) says nothing about the contents:
            # never mark the file corrupt and lock setup over it.
            if _panel_cache is not None:
                return _panel_cache
            raise
        except (json.JSONDecodeError, ValueError) as e:
            _mark_corrupt(type(e).__name__)
    return _default_panel


def _save_unlocked(data):
    global _panel_cache, _panel_mtime
    _atomic_write_json(PANEL_DB, data)
    _panel_cache = _deep_copy_panel(data)
    _panel_mtime = PANEL_DB.stat().st_mtime


def load_panel_db():
    with _panel_lock:
        return _deep_copy_panel(_load_unlocked())


def save_panel_db(data):
    with _panel_lock:
        _save_unlocked(data)


def update_panel_db(mutator):
    """Atomic read-modify-write.

    `mutator(db)` mutates the dict in place; its return value is passed back to
    the caller. Without this, concurrent callers each load their own copy and
    the last save silently discards the other's changes.
    """
    with _panel_lock:
        db = _deep_copy_panel(_load_unlocked())
        result = mutator(db)
        _save_unlocked(db)
        return result


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def hash_password(pw: str, salt: str = None, iterations: int = PBKDF2_ITERATIONS) -> str:
    if salt is None:
        salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac('sha256', pw.encode(), salt.encode(), iterations=iterations)
    return "%s$%d$%s" % (salt, iterations, h.hex())


def verify_password(pw: str, stored: str) -> bool:
    if not stored:
        return False
    parts = stored.split('$')
    if len(parts) == 3:
        salt, iters, expected = parts
        try:
            iterations = int(iters)
        except ValueError:
            return False
        h = hashlib.pbkdf2_hmac('sha256', pw.encode(), salt.encode(), iterations=iterations)
        return hmac.compare_digest(h.hex(), expected)
    if len(parts) == 2:
        # legacy: salt$hash at the old fixed 100k iterations
        salt, expected = parts
        h = hashlib.pbkdf2_hmac('sha256', pw.encode(), salt.encode(), iterations=100_000)
        return hmac.compare_digest(h.hex(), expected)
    # legacy: bare sha256
    return hmac.compare_digest(hashlib.sha256(pw.encode()).hexdigest(), stored)


def needs_rehash(stored: str) -> bool:
    parts = stored.split('$')
    if len(parts) != 3:
        return True
    try:
        return int(parts[1]) < PBKDF2_ITERATIONS
    except ValueError:
        return True


def request_is_secure(request) -> bool:
    """Whether this request reached us over TLS.

    X-Forwarded-Proto is only honoured when the operator has declared that the
    panel sits behind a trusted reverse proxy (TT_BEHIND_PROXY=1) — otherwise a
    client could simply send the header and downgrade its own cookie flags.
    """
    import config
    if config._ssl_configured:
        return True
    if getattr(config, "BEHIND_PROXY", False):
        # The operator asserts a TLS-terminating proxy in front. Honour an
        # explicit X-Forwarded-Proto when the proxy sends one; TrustTunnel's
        # reverse proxy does not, and there TLS is always on (port 443).
        proto = request.headers.get("x-forwarded-proto", "")
        if proto:
            return proto.split(",")[0].strip().lower() == "https"
        return True
    return request.url.scheme == "https"


def _session_alive(s: dict, ttl: int, now: float) -> bool:
    created = s.get("created", 0)
    last = s.get("last", created)
    return now - last <= ttl and now - created <= max(ttl, SESSION_ABSOLUTE_MAX)


def check_session(request) -> bool:
    token = request.cookies.get("tt_session")
    if not token:
        return False
    key = _hash_token(token)
    db = load_panel_db()
    s = db.get("sessions", {}).get(key)
    if not s:
        return False
    ttl = db.get("panel_settings", {}).get("session_ttl", 86400)
    now = time.time()
    if not _session_alive(s, ttl, now):
        return False
    # Slide the idle window, but write at most once a minute per session.
    if now - s.get("last", s.get("created", 0)) > SESSION_TOUCH_EVERY:
        def _touch(d):
            cur = d.get("sessions", {}).get(key)
            if cur is not None:
                cur["last"] = now
        try:
            update_panel_db(_touch)
        except Exception as e:
            logger.debug("session touch failed: %s", e)
    return True


def current_session_key(request):
    token = request.cookies.get("tt_session")
    return _hash_token(token) if token else None


def list_sessions(request):
    db = load_panel_db()
    ttl = db.get("panel_settings", {}).get("session_ttl", 86400)
    now = time.time()
    mine = current_session_key(request)
    out = []
    for k, s in (db.get("sessions") or {}).items():
        if not _session_alive(s, ttl, now):
            continue
        out.append({"id": k[:16], "created": int(s.get("created", 0)),
                    "last": int(s.get("last", s.get("created", 0))),
                    "ua": s.get("ua", ""), "current": k == mine})
    out.sort(key=lambda x: (not x["current"], -x["last"]))
    devices = [{"id": k[:16], "created": int(v.get("created", 0)), "last": int(v.get("last", 0)),
                "ua": v.get("ua", "")}
               for k, v in (db.get("devices") or {}).items()]
    devices.sort(key=lambda x: -x["last"])
    return {"sessions": out, "devices": devices}


def revoke_sessions(request, session_id=None, others=False, device_id=None):
    mine = current_session_key(request)

    def _mutate(d):
        sessions = d.setdefault("sessions", {})
        removed = 0
        for k in list(sessions):
            if (others and k != mine) or (session_id and k.startswith(session_id) and k != mine):
                del sessions[k]
                removed += 1
        if device_id:
            for k in list(d.get("devices") or {}):
                if k.startswith(device_id):
                    del d["devices"][k]
                    removed += 1
        if others:
            # "Sign out everywhere else" also forgets every other trusted device.
            mydev = getattr(request.state, "device_key", None)
            for k in list(d.get("devices") or {}):
                if k != mydev:
                    del d["devices"][k]
                    removed += 1
        return removed

    return update_panel_db(_mutate)


def new_session(token_hash: str, ua: str, d: dict) -> int:
    """Register a session inside an update_panel_db transaction; returns ttl."""
    sessions = d.setdefault("sessions", {})
    ttl = d.get("panel_settings", {}).get("session_ttl", 86400)
    now = time.time()
    for k in [k for k, v in sessions.items() if not _session_alive(v, ttl, now)]:
        del sessions[k]
    if len(sessions) >= SESSION_MAX:
        for k, _ in sorted(sessions.items(), key=lambda kv: kv[1].get("last", 0))[:len(sessions) - SESSION_MAX + 1]:
            del sessions[k]
    sessions[token_hash] = {"created": now, "last": now, "ua": (ua or "")[:160]}
    return ttl


# ── Trusted devices ─────────────────────────────────────────────

def device_key(request):
    """Hash of a valid trusted-device cookie, or None."""
    token = request.cookies.get(DEVICE_COOKIE)
    if not token or len(token) > 128:
        return None
    key = _hash_token(token)
    dev = (load_panel_db().get("devices") or {}).get(key)
    if not dev or time.time() - dev.get("created", 0) > DEVICE_TTL:
        return None
    return key


def issue_device(ua: str, d: dict) -> str:
    """Create a trusted device inside an update_panel_db transaction; returns the cookie."""
    token = secrets.token_urlsafe(32)
    devices = d.setdefault("devices", {})
    now = time.time()
    for k in [k for k, v in devices.items() if now - v.get("created", 0) > DEVICE_TTL]:
        del devices[k]
    if len(devices) >= DEVICE_MAX:
        for k, _ in sorted(devices.items(), key=lambda kv: kv[1].get("last", 0))[:len(devices) - DEVICE_MAX + 1]:
            del devices[k]
    devices[_hash_token(token)] = {"created": now, "last": now, "ua": (ua or "")[:160], "fails": 0}
    return token


def touch_device(key: str, d: dict):
    dev = (d.get("devices") or {}).get(key)
    if dev is not None:
        dev["last"] = time.time()
        dev["fails"] = 0


def device_failure(key: str):
    """Count a failure from a trusted device; too many revokes its trust."""
    def _mutate(d):
        dev = (d.get("devices") or {}).get(key)
        if dev is None:
            return
        dev["fails"] = dev.get("fails", 0) + 1
        if dev["fails"] >= DEVICE_MAX_FAILS:
            del d["devices"][key]
            logger.warning("Trusted device revoked after %d failed logins", DEVICE_MAX_FAILS)
    try:
        update_panel_db(_mutate)
    except Exception:
        pass


# ── Shared budget for browsers we cannot tell apart ────────────

def check_global_budget():
    now = time.time()
    with _global_lock:
        recent = [t for t in _global_fails if now - t < GLOBAL_FAIL_PERIOD]
        _global_fails[:] = [t for t in _global_fails if now - t < BRUTEFORCE_WINDOW]
        if len(recent) >= GLOBAL_FAIL_BUDGET:
            wait = int(GLOBAL_FAIL_PERIOD - (now - min(recent))) + 1
            raise HTTPException(429, "Too many attempts. Try again in %s." % _fmt_wait(wait))


def record_global_failure(user_agent: str = ""):
    now = time.time()
    with _global_lock:
        _global_fails.append(now)
        _global_fails[:] = [t for t in _global_fails if now - t < BRUTEFORCE_WINDOW]
        burst = len(_global_fails)
    logger.warning("Failed login via proxy (UA: %.80s)", user_agent or "-")

    def _mutate(db):
        log = db.get("failed_logins", [])
        log.insert(0, {"ts": int(now), "ip": "", "ua": (user_agent or "")[:120], "banned_for": 0})
        db["failed_logins"] = log[:FAILED_LOG_MAX]
    try:
        update_panel_db(_mutate)
    except Exception:
        pass
    if burst >= BRUTEFORCE_ALERT_AT:
        try:
            from services.notify import notify_bruteforce
            notify_bruteforce(burst, BRUTEFORCE_WINDOW)
        except Exception:
            pass


def global_budget_status():
    now = time.time()
    with _global_lock:
        recent = [t for t in _global_fails if now - t < GLOBAL_FAIL_PERIOD]
        window = [t for t in _global_fails if now - t < BRUTEFORCE_WINDOW]
    return {"recent": len(recent), "budget": GLOBAL_FAIL_BUDGET, "period": GLOBAL_FAIL_PERIOD,
            "window_failures": len(window), "window": BRUTEFORCE_WINDOW}


def client_ip_known(request) -> bool:
    """False when the request came through the endpoint's reverse proxy."""
    import config
    ip = request.client.host if request.client else ""
    return not (config.BEHIND_PROXY and ip in ("127.0.0.1", "::1", ""))


# ── TOTP (RFC 6238) ─────────────────────────────────────────────

TOTP_STEP = 30
TOTP_DIGITS = 6


def totp_new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _hotp(key: bytes, counter: int) -> int:
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    off = digest[-1] & 0x0F
    return (struct.unpack(">I", digest[off:off + 4])[0] & 0x7FFFFFFF) % (10 ** TOTP_DIGITS)


def totp_code(secret: str, at: float = None) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    return "%0*d" % (TOTP_DIGITS, _hotp(key, int((at if at is not None else time.time()) // TOTP_STEP)))


def totp_match(secret: str, code, last_step=None, at: float = None, window: int = 1):
    """Return the matched time step, or None. Steps at or before last_step are
    refused so an observed code cannot be replayed."""
    code = re.sub(r"\s", "", str(code or ""))
    if not secret or len(code) != TOTP_DIGITS or not code.isdigit():
        return None
    try:
        key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    except Exception:
        return None
    step = int((at if at is not None else time.time()) // TOTP_STEP)
    for s in range(step - window, step + window + 1):
        if last_step is not None and s <= last_step:
            continue
        if hmac.compare_digest("%0*d" % (TOTP_DIGITS, _hotp(key, s)), code):
            return s
    return None


def totp_enabled(db=None) -> bool:
    db = db if db is not None else load_panel_db()
    t = db.get("totp") or {}
    return bool(t.get("enabled") and t.get("secret"))


async def require_auth(request):
    ok = await asyncio.to_thread(check_session, request)
    if not ok:
        raise HTTPException(401, "Unauthorized")


def _fmt_wait(seconds: int) -> str:
    seconds = max(1, int(seconds))
    if seconds < 60:
        return "%ds" % seconds
    if seconds < 3600:
        return "%dm" % ((seconds + 59) // 60)
    return "%dh" % ((seconds + 3599) // 3600)


def _load_bans():
    """Restore active lockouts written by a previous process."""
    global _bans_loaded
    if _bans_loaded:
        return
    _bans_loaded = True
    try:
        db = load_panel_db()
        now = time.time()
        for ip, rec in (db.get("login_bans") or {}).items():
            if isinstance(rec, dict) and rec.get("until", 0) > now:
                _login_state[ip] = {"fails": int(rec.get("fails", 0)),
                                    "until": float(rec["until"]),
                                    "level": int(rec.get("level", 0))}
        if _login_state:
            logger.info("Restored %d active login lockout(s)", len(_login_state))
    except Exception as e:
        logger.warning("Could not restore login lockouts: %s", e)


def _persist_bans():
    def _mutate(db):
        now = time.time()
        active = {ip: {"until": st["until"], "fails": st["fails"], "level": st["level"]}
                  for ip, st in _login_state.items() if st.get("until", 0) > now}
        if len(active) > BAN_STORE_MAX:
            keep = sorted(active.items(), key=lambda kv: -kv[1]["until"])[:BAN_STORE_MAX]
            active = dict(keep)
        db["login_bans"] = active

    try:
        update_panel_db(_mutate)
    except Exception as e:
        logger.warning("Could not persist login lockouts: %s", e)


def check_rate_limit(ip: str):
    """Raise 429 while `ip` is locked out. Call before verifying a password."""
    _load_bans()
    now = time.time()
    with _login_lock:
        st = _login_state.get(ip)
        if st and st.get("until", 0) > now:
            raise HTTPException(429, "Too many attempts. Try again in %s."
                                % _fmt_wait(st["until"] - now))


def record_login_failure(ip: str, user_agent: str = ""):
    """Count a failed login and escalate the lockout when the window is exceeded."""
    now = time.time()
    with _login_lock:
        st = _login_state.setdefault(ip, {"fails": 0, "until": 0.0, "level": 0, "first": now})
        if now - st.get("first", now) > LOGIN_WINDOW and st["until"] <= now:
            st["fails"] = 0
            st["first"] = now
        st["fails"] += 1
        banned_for = 0
        if st["fails"] >= LOGIN_MAX_ATTEMPTS:
            step = min(st["level"], len(LOCKOUT_STEPS) - 1)
            banned_for = LOCKOUT_STEPS[step]
            st["until"] = now + banned_for
            st["level"] = min(st["level"] + 1, len(LOCKOUT_STEPS) - 1)
            st["fails"] = 0
            st["first"] = now

    if banned_for:
        logger.warning("Login lockout: %s blocked for %s after %d failed attempts (UA: %.80s)",
                       ip, _fmt_wait(banned_for), LOGIN_MAX_ATTEMPTS, user_agent or "-")
        _persist_bans()
        try:
            from services.notify import notify_login_lockout
            notify_login_lockout(ip, banned_for)
        except Exception:
            pass
    else:
        logger.warning("Failed login from %s (UA: %.80s)", ip, user_agent or "-")

    def _mutate(db):
        log = db.get("failed_logins", [])
        log.insert(0, {"ts": int(now), "ip": ip, "ua": (user_agent or "")[:120],
                       "banned_for": banned_for})
        db["failed_logins"] = log[:FAILED_LOG_MAX]

    try:
        update_panel_db(_mutate)
    except Exception:
        pass
    return banned_for


def clear_login_failures(ip: str):
    with _login_lock:
        had_ban = bool(_login_state.pop(ip, None))
    if had_ban:
        _persist_bans()


def login_security_status():
    now = time.time()
    with _login_lock:
        active = [{"ip": ip, "until": int(st["until"]), "level": st["level"]}
                  for ip, st in _login_state.items() if st.get("until", 0) > now]
    db = load_panel_db()
    return {"locked_out": sorted(active, key=lambda x: -x["until"]),
            "recent_failures": db.get("failed_logins", [])[:50]}


def cleanup_stale_rate_limits():
    """Drop expired lockouts so the table cannot grow without bound."""
    now = time.time()
    removed = False
    with _login_lock:
        for ip in [ip for ip, st in _login_state.items()
                   if st.get("until", 0) <= now and now - st.get("first", 0) > LOGIN_WINDOW * 4]:
            _login_state.pop(ip, None)
            removed = True
    if removed:
        _persist_bans()


def cleanup_expired_sessions():
    """Drop timed-out sessions. Runs on the collector thread, not on request paths."""
    def _prune(db):
        sessions = db.get("sessions", {})
        if not sessions:
            return 0
        ttl = db.get("panel_settings", {}).get("session_ttl", 86400)
        now = time.time()
        alive = {k: v for k, v in sessions.items() if _session_alive(v, ttl, now)}
        removed = len(sessions) - len(alive)
        if removed:
            db["sessions"] = alive
        return removed

    try:
        removed = update_panel_db(_prune)
        if removed:
            logger.info("Reaped %d expired session(s)", removed)
    except Exception as e:
        logger.warning("Session cleanup failed: %s", e)
