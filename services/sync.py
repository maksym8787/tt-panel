"""Keeping VPN accounts identical across servers.

Every server lists its neighbours and shares one cluster key with them. Each
account is kept as a record with the time of its last change; between two
versions of the same account the newer one wins, and a deletion travels as a
"tombstone" so a deleted account is not resurrected by a server that still has
it. Servers pull each other's records every minute, and a change made in a
panel nudges the neighbours to pull at once.

Nothing here talks to the endpoint directly: merged accounts are written with
the panel's own credentials code and applied with schedule_reload(), so each
server still restarts according to its own "Applying changes" mode.

Requests between panels go through the endpoint's reverse proxy like any
browser request (it forwards headers and response bodies, not request bodies),
so they are GETs authenticated by an HMAC of the cluster key in a header.
"""
import base64
import hashlib
import hmac
import json
import math
import re
import secrets
import ssl
import threading
import time
import urllib.error
import urllib.request

import config
from config import logger

SYNC_INTERVAL = 60
TOMBSTONE_TTL = 30 * 86400
SIG_WINDOW = 120
MASS_DELETE_MIN = 3
MASS_DELETE_SHARE = 0.5
# What makes two versions of an account different. created_at ("c") travels
# along but is informational, and is never a reason to rewrite anything.
FIELDS = ("p", "e", "n")
_USER_RE = re.compile(r"^[a-zA-Z0-9_\-]{1,64}$")
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")

_nonces = {}
_nonce_lock = threading.Lock()
_peer_sync = {}           # host -> {"ok", "checked", "error", "changed", "accounts"}
_pull_lock = threading.Lock()
_last_tick = 0.0
_nudge_timer = None
_nudge_lock = threading.Lock()


# ── settings ──────────────────────────────────────────────────

def cluster_settings(db=None):
    if db is None:
        from auth import load_panel_db
        db = load_panel_db()
    c = dict(db.get("cluster") or {})
    c.setdefault("peers", [])
    c.setdefault("sync_enabled", False)
    c.setdefault("key", "")
    return c


def me() -> str:
    from services.credentials import get_domain
    return get_domain()


def peer_url(peer: str, path: str) -> str:
    """'host' uses this panel's own secret path; 'host/path' overrides it."""
    host, _, base = peer.partition("/")
    base = ("/" + base.strip("/")) if base else config.PANEL_BASE_PATH
    return "https://%s%s%s" % (host, base.rstrip("/"), path)


def peer_host(peer: str) -> str:
    return peer.split("/", 1)[0]


def new_key() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")


def _key_bytes(key: str) -> bytes:
    return base64.urlsafe_b64decode(key + "=" * (-len(key) % 4))


# ── signatures ────────────────────────────────────────────────

def _sig(key: str, method: str, path: str, ts: str, nonce: str, sender: str) -> str:
    msg = "\n".join((method, path, ts, nonce, sender)).encode()
    return hmac.new(_key_bytes(key), msg, hashlib.sha256).hexdigest()


def sign_headers(key: str, path: str) -> dict:
    ts, nonce = str(int(time.time())), secrets.token_hex(12)
    sender = me()
    return {"X-Tt-Sync": "%s.%s.%s" % (ts, nonce, _sig(key, "GET", path, ts, nonce, sender)),
            "X-Tt-From": sender}


def verify_request(request, path: str):
    """The sender's name when the signature is valid and fresh, else None."""
    c = cluster_settings()
    if not c.get("sync_enabled") or not c.get("key"):
        return None
    raw = request.headers.get("x-tt-sync", "")
    sender = request.headers.get("x-tt-from", "")[:253]
    parts = raw.split(".")
    if len(parts) != 3 or not sender:
        return None
    ts, nonce, sig = parts
    try:
        if abs(time.time() - int(ts)) > SIG_WINDOW:
            return None
    except ValueError:
        return None
    if not hmac.compare_digest(sig, _sig(c["key"], "GET", path, ts, nonce, sender)):
        return None
    now = time.time()
    with _nonce_lock:
        for k in [k for k, v in _nonces.items() if now - v > SIG_WINDOW * 2]:
            del _nonces[k]
        if nonce in _nonces:
            return None
        _nonces[nonce] = now
    return sender


# ── local state ───────────────────────────────────────────────

def _local_view(clients, notes):
    return {c["username"]: {"p": c.get("password", ""), "e": bool(c.get("enabled", True)),
                            "c": c.get("created_at", ""), "n": notes.get(c["username"], "")}
            for c in clients if c.get("username")}


def _same(a, b):
    return all(a.get(f) == b.get(f) for f in FIELDS)


def _newer(a, b) -> bool:
    if b is None:
        return True
    return (a.get("t", 0), a.get("by", "")) > (b.get("t", 0), b.get("by", ""))


def _set_paused(reason):
    from auth import update_panel_db

    def _m(db):
        db.setdefault("cluster", {})["paused"] = reason
    update_panel_db(_m)


def pause_for_rollback():
    """A rollback put back an older credentials.toml. Accounts missing from it
    must not be pushed to peers as deletions, so sync stops until the admin
    resumes it. Resuming starts over from the peers' copies, which brings the
    lost accounts back."""
    if cluster_settings().get("sync_enabled"):
        _set_paused("rollback")
        logger.warning("Sync paused: credentials were rolled back")


def _reconcile(db, clients, now):
    """Bring the records in line with the accounts on disk (changes made here,
    in the panel or by hand). Returns the updated records, or None when a mass
    deletion was detected and sync paused."""
    st = dict((db.get("sync_state") or {}).get("accounts") or {})
    view = _local_view(clients, db.get("user_notes") or {})
    mine = me()
    if not db.get("sync_state"):
        # First run: what is here is the starting point, dated 0 so that any
        # real change elsewhere wins over it.
        return {u: dict(v, t=0, by=mine, d=False) for u, v in view.items()}
    for u, v in view.items():
        r = st.get(u)
        if r is None or r.get("d") or not _same(r, v):
            st[u] = dict(v, t=now, by=mine, d=False)
    active = [u for u, r in st.items() if not r.get("d")]
    gone = [u for u in active if u not in view]
    if len(gone) >= MASS_DELETE_MIN and len(gone) > MASS_DELETE_SHARE * len(active):
        logger.error("Sync paused: %d of %d accounts vanished locally at once", len(gone), len(active))
        return None
    for u in gone:
        st[u] = {"d": True, "t": now, "by": mine}
    for u in [u for u, r in st.items() if r.get("d") and now - r.get("t", 0) > TOMBSTONE_TTL]:
        del st[u]
    return st


def _save_state(st):
    from auth import update_panel_db

    def _m(db):
        db["sync_state"] = {"accounts": st, "updated": time.time()}
    update_panel_db(_m)


def local_changed():
    """Call after the panel changed accounts or notes: record and tell peers.

    Returns at once; the work runs on a thread so request handlers never wait
    on the network.
    """
    if not cluster_settings().get("sync_enabled"):
        return

    def _bg():
        try:
            export_state()
        except Exception as e:
            logger.warning("sync: could not record local change: %s", e)
        _nudge_peers()

    threading.Thread(target=_bg, daemon=True).start()


def export_state():
    from auth import load_panel_db
    from services.credentials import _creds_lock, parse_credentials
    with _creds_lock:
        db = load_panel_db()
        if (db.get("cluster") or {}).get("paused"):
            st = (db.get("sync_state") or {}).get("accounts") or {}
        else:
            st = _reconcile(db, parse_credentials(), time.time())
            if st is None:
                _set_paused("local_mass_delete")
                st = (db.get("sync_state") or {}).get("accounts") or {}
            else:
                _save_state(st)
    return {"server": me(), "accounts": st, "ts": time.time()}


def _valid_record(u, r):
    if not isinstance(u, str) or not _USER_RE.match(u) or u == config.PLACEHOLDER_USER:
        return False
    if not isinstance(r, dict):
        return False
    t = r.get("t", 0)
    if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t) \
            or t < 0 or t > time.time() + SIG_WINDOW:
        return False
    if r.get("d"):
        return True
    if isinstance(r.get("p"), str) and _CTRL_RE.search(r["p"]):
        return False
    return isinstance(r.get("p"), str) and 0 < len(r["p"]) <= 128 and isinstance(r.get("e", True), bool) \
        and isinstance(r.get("c", ""), str) and isinstance(r.get("n", ""), str) and len(r.get("n", "")) <= 200


def merge(remote: dict, source: str):
    """Apply newer records from a peer. Returns the usernames that changed."""
    from auth import load_panel_db, update_panel_db
    from services.credentials import _creds_lock, parse_credentials, write_credentials
    from services.reload import schedule_reload
    incoming = {u: r for u, r in (remote or {}).items() if _valid_record(u, r)}
    with _creds_lock:
        db = load_panel_db()
        if (db.get("cluster") or {}).get("paused"):
            return []
        clients = parse_credentials()
        st = _reconcile(db, clients, time.time())
        if st is None:
            _set_paused("local_mass_delete")
            return []
        def _eff(r):
            return None if (r is None or r.get("d")) else tuple(r.get(f) for f in FIELDS)
        before = {u: _eff(r) for u, r in st.items()}
        before_full = {u: dict(r) for u, r in st.items()}
        for u, r in incoming.items():
            if _newer(r, st.get(u)):
                st[u] = {k: r[k] for k in ("p", "e", "c", "n", "t", "by", "d") if k in r}
        changed = [u for u in incoming if _eff(st.get(u)) != before.get(u)]
        if not changed:
            _save_state(st)
            return []
        active_before = {c["username"] for c in clients}
        to_delete = [u for u in changed if st[u].get("d") and u in active_before]
        if len(to_delete) >= MASS_DELETE_MIN and len(to_delete) > MASS_DELETE_SHARE * len(active_before):
            logger.error("Sync paused: %s wants to delete %d of %d accounts", source, len(to_delete), len(active_before))
            _set_paused("remote_mass_delete:" + source)
            return []
        def _cred(r):
            return None if (r is None or r.get("d")) else (r.get("p"), r.get("e", True))
        creds_changed = [u for u in changed if _cred(st.get(u)) != _cred(before_full.get(u))]
        order = [c["username"] for c in clients]
        rows = []
        for u in order + sorted(u for u in st if u not in order):
            r = st.get(u)
            if r and not r.get("d"):
                rows.append({"username": u, "password": r["p"], "enabled": r.get("e", True),
                             "created_at": r.get("c", "")})
        # Credentials first: if writing fails, the saved state must not claim
        # accounts that are not on disk, or the next reconcile tombstones them.
        if creds_changed:
            write_credentials(rows)
        _save_state(st)

        def _notes(d):
            notes = d.setdefault("user_notes", {})
            for u in changed:
                r = st.get(u) or {}
                if r.get("d") or not r.get("n"):
                    notes.pop(u, None)
                else:
                    notes[u] = r["n"]
        update_panel_db(_notes)
    logger.info("sync: %d account(s) updated from %s: %s", len(changed), source, ", ".join(changed[:10]))
    if creds_changed:  # a changed note alone needs no restart
        schedule_reload("sync:%s" % source)
    return changed


# ── talking to peers ──────────────────────────────────────────

def _get(peer: str, path: str, key: str, timeout=15):
    req = urllib.request.Request(peer_url(peer, path), headers=dict(sign_headers(key, path), **{
        "User-Agent": "Mozilla/5.0", "Accept": "application/json"}))
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return json.loads(resp.read().decode() or "{}")


def pull(peer: str):
    c = cluster_settings()
    st = _peer_sync.setdefault(peer, {})
    st["checked"] = int(time.time())
    try:
        data = _get(peer, "/api/sync/state", c["key"])
        accounts = data.get("accounts") or {}
        changed = merge(accounts, peer_host(peer))
        st.update(ok=True, error="", accounts=sum(1 for r in accounts.values() if not r.get("d")),
                  changed=len(changed), last_ok=int(time.time()))
        if changed:
            st["last_change"] = int(time.time())
    except urllib.error.HTTPError as e:
        st.update(ok=False, error="key mismatch or sync off on that server" if e.code in (401, 403, 404)
                  else "HTTP %d" % e.code)
    except ssl.SSLCertVerificationError as e:
        st.update(ok=False, error="certificate: %s" % (e.verify_message or e))
    except Exception as e:
        st.update(ok=False, error="%s: %s" % (type(e).__name__, str(e)[:120]))
    return st


def sync_all():
    c = cluster_settings()
    if not c.get("sync_enabled") or not c.get("key") or not c.get("peers"):
        return
    if not _pull_lock.acquire(blocking=False):
        return
    try:
        export_state()
        for p in c["peers"]:
            pull(p)
        for p in list(_peer_sync):
            if p not in c["peers"]:
                _peer_sync.pop(p, None)
    finally:
        _pull_lock.release()


def _nudge_peers():
    c = cluster_settings()
    for p in c.get("peers") or []:
        try:
            _get(p, "/api/sync/nudge", c["key"], timeout=8)
        except Exception as e:
            logger.debug("sync nudge to %s failed: %s", p, e)


def nudged(sender: str):
    """A peer changed something: pull from everyone shortly (debounced)."""
    global _nudge_timer
    with _nudge_lock:
        if _nudge_timer is not None:
            _nudge_timer.cancel()
        _nudge_timer = threading.Timer(2.0, sync_all)
        _nudge_timer.daemon = True
        _nudge_timer.start()


def tick():
    """Collector hook: a background pull every SYNC_INTERVAL."""
    global _last_tick
    if time.time() - _last_tick < SYNC_INTERVAL:
        return
    _last_tick = time.time()
    threading.Thread(target=sync_all, daemon=True).start()


def status():
    from auth import load_panel_db
    db = load_panel_db()
    c = cluster_settings(db)
    st = (db.get("sync_state") or {}).get("accounts") or {}
    return {"me": me(), "sync_enabled": bool(c.get("sync_enabled")), "key_set": bool(c.get("key")),
            "peers": c.get("peers") or [], "paused": c.get("paused") or "",
            "accounts": sum(1 for r in st.values() if not r.get("d")),
            "tombstones": sum(1 for r in st.values() if r.get("d")),
            "peer_sync": {p: dict(v) for p, v in _peer_sync.items()}}
