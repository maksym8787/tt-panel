"""Neighbouring servers: monitoring and account sync (see services/sync.py)."""
import asyncio
import re

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from auth import require_auth, update_panel_db
from routes import app
from services import sync
from services.credentials import get_domain

_HOST_RE = re.compile(r"^(?=.{1,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+(/[A-Za-z0-9._~-]{1,64})?$")
# Looks like any other unknown path to someone without the key.
_NOT_FOUND = {"error": "not_found", "message": "The requested resource does not exist."}


def _clean_peers(raw):
    items = raw if isinstance(raw, list) else str(raw or "").replace(",", " ").split()
    out = []
    mine = get_domain()
    for p in items:
        p = str(p).strip().lower().removeprefix("https://").rstrip("/")
        if not p:
            continue
        if not _HOST_RE.match(p):
            raise HTTPException(400, "Not a server address: %s" % p)
        if sync.peer_host(p) != mine and p not in out:
            out.append(p)
    return out[:10]


@app.get("/api/cluster")
async def get_cluster(request: Request):
    await require_auth(request)
    from services.notify import peer_status
    data = await asyncio.to_thread(sync.status)
    data["health"] = peer_status()
    return data


@app.put("/api/cluster")
async def put_cluster(request: Request):
    await require_auth(request)
    body = await request.json()
    updates = {}
    if "peers" in body:
        updates["peers"] = _clean_peers(body["peers"])
    if "key" in body:
        key = str(body["key"] or "").strip()
        if key and not re.match(r"^[A-Za-z0-9_-]{40,64}$", key):
            raise HTTPException(400, "That does not look like a cluster key")
        updates["key"] = key
    if "sync_enabled" in body:
        updates["sync_enabled"] = bool(body["sync_enabled"])

    def _m(db):
        c = db.setdefault("cluster", {})
        c.update(updates)
        if c.get("sync_enabled") and not c.get("key"):
            raise HTTPException(400, "Create or paste the cluster key first")
        return dict(c)

    c = await asyncio.to_thread(update_panel_db, _m)
    if c.get("sync_enabled"):
        asyncio.get_running_loop().run_in_executor(None, sync.sync_all)
    return {"ok": True}


@app.post("/api/cluster/key")
async def new_cluster_key(request: Request):
    """A fresh key. Every server in the cluster needs the same one."""
    await require_auth(request)
    key = sync.new_key()

    def _m(db):
        db.setdefault("cluster", {})["key"] = key

    await asyncio.to_thread(update_panel_db, _m)
    return {"key": key}


@app.get("/api/cluster/key")
async def reveal_cluster_key(request: Request):
    await require_auth(request)
    return JSONResponse({"key": sync.cluster_settings().get("key", "")}, headers={"Cache-Control": "no-store"})


@app.post("/api/cluster/sync")
async def sync_now(request: Request):
    await require_auth(request)
    await asyncio.to_thread(sync.sync_all)
    return await asyncio.to_thread(sync.status)


@app.post("/api/cluster/resume")
async def resume_sync(request: Request):
    """Lift a pause caused by a suspected mass deletion, after the operator checked."""
    await require_auth(request)

    def _m(db):
        db.setdefault("cluster", {}).pop("paused", None)
        # Start from what is on disk now, so the vanished accounts are not
        # pushed to the others as deletions.
        db.pop("sync_state", None)

    await asyncio.to_thread(update_panel_db, _m)
    await asyncio.to_thread(sync.sync_all)
    return {"ok": True}


# ── Server-to-server (HMAC, no session) ─────────────────────────

@app.get("/api/sync/state")
async def sync_state(request: Request):
    sender = await asyncio.to_thread(sync.verify_request, request, "/api/sync/state")
    if not sender:
        return JSONResponse(_NOT_FOUND, status_code=404)
    data = await asyncio.to_thread(sync.export_state)
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


@app.get("/api/sync/nudge")
async def sync_nudge(request: Request):
    sender = await asyncio.to_thread(sync.verify_request, request, "/api/sync/nudge")
    if not sender:
        return JSONResponse(_NOT_FOUND, status_code=404)
    sync.nudged(sender)
    return {"ok": True}
