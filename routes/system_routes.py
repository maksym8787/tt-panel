import asyncio
import re
import subprocess

from fastapi import HTTPException, Request

from auth import load_panel_db, update_panel_db, require_auth
import config
from config import VPN_TOML, RULES_TOML, HOSTS_TOML, LOG_FILE, logger
from services import (
    get_domain, _do_cert_renewal, apply_reload_now, schedule_reload, _log_restart,
)
from services.reload import (
    safe_sighup, validate_vpn_text, validate_rules_text, pending_info, apply_settings,
    APPLY_MODES,
)
from routes import app

# Server display name carried in exported client configs (deeplink tag 0x0C).
CLIENT_NAME_MAX = 64


@app.post("/api/apply-reload")
async def apply_reload(request: Request):
    await require_auth(request)
    result = await asyncio.to_thread(apply_reload_now)
    if result.get("rolled_back"):
        raise HTTPException(409, "The endpoint did not start with the new settings and was restored "
                                 "to the last working configuration: " + (result.get("error") or ""))
    if not result.get("ok"):
        raise HTTPException(500, "Not applied: " + (result.get("error") or "unknown"))
    return {"ok": True}


def endpoint_version() -> str:
    try:
        r = subprocess.run([str(config.ENDPOINT_BIN), "--version"], capture_output=True, text=True, timeout=5)
        return (r.stdout or "").strip().split()[-1] if r.returncode == 0 and r.stdout.strip() else ""
    except Exception:
        return ""


def _version_tuple(v):
    try:
        return tuple(int(x) for x in v.split("-")[0].split(".")[:3])
    except ValueError:
        return (0,)


@app.get("/api/version")
async def version(request: Request):
    await require_auth(request)
    return {"panel": config.PANEL_VERSION, "endpoint": await asyncio.to_thread(endpoint_version)}


@app.post("/api/cert/renew")
async def renew_certificate(request: Request):
    await require_auth(request)
    domain = get_domain()
    return await asyncio.to_thread(_do_cert_renewal, domain)


@app.get("/api/settings")
async def get_settings(request: Request):
    await require_auth(request)

    def _read():
        return {
            "vpn_toml": VPN_TOML.read_text() if VPN_TOML.exists() else "",
            "rules_toml": RULES_TOML.read_text() if RULES_TOML.exists() else "",
            "hosts_toml": HOSTS_TOML.read_text() if HOSTS_TOML.exists() else "",
        }

    return await asyncio.to_thread(_read)


@app.get("/api/settings/structured")
async def get_settings_structured(request: Request):
    await require_auth(request)
    from services.toml_settings import parse_vpn_structured, parse_hosts_structured, parse_rules_structured, get_schema

    def _read():
        return {
            "vpn": parse_vpn_structured(),
            "hosts": parse_hosts_structured(),
            "rules": parse_rules_structured(),
            "schema": get_schema(),
        }

    return await asyncio.to_thread(_read)


@app.put("/api/settings/vpn")
async def save_vpn_settings(request: Request):
    await require_auth(request)
    from services.toml_settings import save_vpn_structured
    body = await request.json()
    try:
        await asyncio.to_thread(save_vpn_structured, body)
    except ValueError as e:
        raise HTTPException(400, str(e))
    schedule_reload("config_change:vpn.toml")
    return {"ok": True}


@app.put("/api/settings/rules")
async def save_rules_settings(request: Request):
    await require_auth(request)
    from services.toml_settings import save_rules_structured
    body = await request.json()
    rules = body.get("rules", [])
    if not isinstance(rules, list):
        raise HTTPException(400, "rules must be a list")
    try:
        await asyncio.to_thread(save_rules_structured, rules)
    except ValueError as e:
        raise HTTPException(400, str(e))
    schedule_reload("config_change:rules.toml")
    return {"ok": True}


@app.put("/api/settings/{filename}")
async def update_settings(filename: str, request: Request):
    await require_auth(request)
    allowed = {"vpn_toml": VPN_TOML, "rules_toml": RULES_TOML}
    if filename not in allowed:
        raise HTTPException(400, "Cannot edit")
    body = await request.json()
    content = body.get("content", "")
    if not isinstance(content, str):
        raise HTTPException(400, "content must be a string")
    if len(content) > 1_000_000:
        raise HTTPException(400, "content too large")

    def _write():
        from services.toml_settings import _atomic_write_text, _backup
        target = allowed[filename]
        _backup(target)
        _atomic_write_text(target, content)

    # Check before writing: a file the endpoint cannot start with would take
    # the VPN, and with it this panel, down at the next restart.
    check = validate_vpn_text if filename == "vpn_toml" else validate_rules_text
    err = check(content)
    if err:
        raise HTTPException(400, err)
    await asyncio.to_thread(_write)
    schedule_reload("config_change:" + filename)
    return {"ok": True}


_LEVEL_RE = re.compile(r"\[(TRACE|DEBUG|INFO|WARN|WARNING|ERROR)\]|\b(TRACE|DEBUG|INFO|WARNING|WARN|ERROR|CRITICAL)\b")
_LEVEL_ORDER = {"TRACE": 0, "DEBUG": 1, "INFO": 2, "WARN": 3, "WARNING": 3, "ERROR": 4, "CRITICAL": 4}


@app.get("/api/logs")
async def get_logs(request: Request, lines: int = 200, source: str = "endpoint",
                   level: str = "", q: str = ""):
    """Recent log lines, optionally filtered by minimum level and a substring."""
    await require_auth(request)
    lines = max(1, min(lines, 2000))
    unit = "tt-admin" if source == "panel" else "trusttunnel"
    min_level = _LEVEL_ORDER.get(level.upper(), -1)
    needle = q.strip().lower()[:200]

    def _read():
        # Read more than asked when filtering, then keep the newest matches.
        scan = lines if (min_level < 0 and not needle) else min(lines * 20, 20000)
        try:
            r = subprocess.run(["journalctl", "-u", unit, "--no-pager", "-q", "-n", str(scan), "-o", "short-iso"],
                               capture_output=True, text=True, timeout=15)
            out = r.stdout.splitlines() if r.returncode == 0 else []
        except Exception as e:
            logger.error("Log read error: %s", e)
            return [], "Error reading logs"
        kept = []
        for line in out:
            if needle and needle not in line.lower():
                continue
            m = _LEVEL_RE.search(line)
            lvl = (m.group(1) or m.group(2)).upper() if m else ""
            if min_level >= 0 and _LEVEL_ORDER.get(lvl, 2) < min_level:
                continue
            kept.append({"t": line, "l": "WARN" if lvl == "WARNING" else ("ERROR" if lvl == "CRITICAL" else lvl)})
        return kept[-lines:], ""

    rows, err = await asyncio.to_thread(_read)
    return {"lines": rows, "error": err, "source": unit,
            # kept for older clients
            "logs": "\n".join(x["t"] for x in rows) or ("(no log data available)" if not err else err)}


@app.post("/api/service/{action}")
async def control_service(action: str, request: Request):
    await require_auth(request)
    if action not in ("restart", "stop", "start", "reload"):
        raise HTTPException(400)
    if action == "stop" and config.BEHIND_PROXY:
        # The panel lives behind the endpoint: stopping it would cut off the
        # panel too, and the only way back would be SSH.
        raise HTTPException(409, "Stopping the VPN would also cut off this panel (it is served through "
                                 "the VPN). Use Restart, or stop it over SSH.")
    if action == "restart":
        res = await asyncio.to_thread(apply_reload_now, "manual_restart")
        if res.get("rolled_back"):
            raise HTTPException(409, "Restart failed and the last working configuration was restored: "
                                + (res.get("error") or ""))
        if not res.get("ok"):
            raise HTTPException(500, "Restart failed: " + (res.get("error") or "unknown"))
        return {"ok": True, "output": "Service restarted"}
    if action == "reload":
        ok, err = await asyncio.to_thread(safe_sighup)
        if not ok:
            raise HTTPException(400, "Not reloaded: " + err)
        return {"ok": True, "output": "TLS hosts reloaded"}

    def _run():
        try:
            r = subprocess.run(["systemctl", action, "trusttunnel"], capture_output=True, text=True, timeout=15)
            if r.returncode == 0 and action == "start":
                _log_restart("manual_start")
            return {"ok": r.returncode == 0, "output": "Service action completed" if r.returncode == 0 else "Service action failed"}
        except Exception as e:
            logger.error("Service %s error: %s", action, e)
            raise HTTPException(500, "Service action failed")

    return await asyncio.to_thread(_run)


@app.get("/api/pending-reload")
async def pending_reload_status(request: Request):
    """What is waiting for a restart, and how many tunnels that would drop."""
    await require_auth(request)
    from collector import fetch_live_metrics
    pr = await asyncio.to_thread(pending_info)
    mode, hour = await asyncio.to_thread(apply_settings)
    sessions = 0
    if pr:
        live = await asyncio.to_thread(fetch_live_metrics)
        sessions = int(live.get("client_sessions", 0) or 0)
    return {"pending": bool(pr), "since": (pr or {}).get("since"), "detail": (pr or {}).get("detail", ""),
            "mode": mode, "night_hour": hour, "sessions": sessions}


@app.get("/api/restart-history")
async def restart_history(request: Request):
    await require_auth(request)
    db = await asyncio.to_thread(load_panel_db)
    return {"history": db.get("restart_history", [])}


@app.get("/api/panel-settings")
async def get_panel_settings(request: Request):
    await require_auth(request)
    db = await asyncio.to_thread(load_panel_db)
    defaults = {
        "session_ttl": 86400,
        "auto_renew_enabled": True,
        "auto_renew_days": 10,
        "max_history_days": 30,
        "max_log_mb": 50,
        # Shown as the server's name in the client app; empty means the domain.
        "client_name": "",
        "apply_mode": "auto",
        "night_hour": 4,
        "conn_retention_days": 7,
    }
    settings = db.get("panel_settings", {})
    for k, v in defaults.items():
        settings.setdefault(k, v)
    from services.loglevel import current_level
    settings["detailed_log"] = (await asyncio.to_thread(current_level)) == "debug"
    settings["behind_proxy"] = bool(config.BEHIND_PROXY)
    return {"settings": settings}


def _clamped_int(body, key, lo, hi):
    try:
        return max(lo, min(int(body[key]), hi))
    except (ValueError, TypeError):
        raise HTTPException(400, "%s must be an integer between %d and %d" % (key, lo, hi))


@app.put("/api/panel-settings")
async def update_panel_settings(request: Request):
    await require_auth(request)
    body = await request.json()
    updates = {}
    if "session_ttl" in body:
        updates["session_ttl"] = _clamped_int(body, "session_ttl", 300, 604800)
    if "auto_renew_enabled" in body:
        updates["auto_renew_enabled"] = bool(body["auto_renew_enabled"])
    if "auto_renew_days" in body:
        updates["auto_renew_days"] = _clamped_int(body, "auto_renew_days", 1, 60)
    if "max_history_days" in body:
        updates["max_history_days"] = _clamped_int(body, "max_history_days", 1, 365)
    if "max_log_mb" in body:
        updates["max_log_mb"] = _clamped_int(body, "max_log_mb", 5, 500)
    if "apply_mode" in body:
        if body["apply_mode"] not in APPLY_MODES:
            raise HTTPException(400, "apply_mode must be one of: " + ", ".join(APPLY_MODES))
        updates["apply_mode"] = body["apply_mode"]
    if "night_hour" in body:
        updates["night_hour"] = _clamped_int(body, "night_hour", 0, 23)
    if "conn_retention_days" in body:
        updates["conn_retention_days"] = _clamped_int(body, "conn_retention_days", 1, 365)
    if "client_name" in body:
        name = str(body["client_name"] or "").strip()
        if len(name) > CLIENT_NAME_MAX:
            raise HTTPException(400, "client_name must be at most %d characters" % CLIENT_NAME_MAX)
        if any(ord(ch) < 32 for ch in name):
            raise HTTPException(400, "client_name must not contain control characters")
        updates["client_name"] = name

    def _mutate(d):
        settings = d.setdefault("panel_settings", {})
        settings.update(updates)
        return dict(settings)

    settings = await asyncio.to_thread(update_panel_db, _mutate)
    # Only touch journald/logrotate when the log limit itself was edited — every
    # other setting change should have no side effects on /etc.
    if "max_log_mb" in body:
        await asyncio.to_thread(_apply_log_rotation, settings)
    if "detailed_log" in body:
        from services.loglevel import set_level, current_level
        want = "debug" if body["detailed_log"] else "info"
        if await asyncio.to_thread(current_level) != want:
            err = await asyncio.to_thread(set_level, want)
            if err:
                raise HTTPException(500, "Could not change the log level: " + err)
            schedule_reload("log_level:" + want)
        settings["detailed_log"] = want == "debug"
    if "apply_mode" in body and body["apply_mode"] == "auto":
        # Switching back to automatic applies whatever was waiting.
        from services.reload import is_reload_pending
        if await asyncio.to_thread(is_reload_pending):
            schedule_reload("")
    return {"ok": True, "settings": settings}


def _apply_log_rotation(settings):
    import os
    max_mb = settings.get("max_log_mb", 50)
    try:
        if LOG_FILE.exists() and LOG_FILE.stat().st_size > max_mb * 1024 * 1024:
            rotated = LOG_FILE.with_suffix(".log.old")
            if rotated.exists():
                rotated.unlink()
            LOG_FILE.rename(rotated)
            from services.reload import safe_sighup
            safe_sighup()
    except Exception as e:
        logger.error("Log rotation error: %s", e)
    try:
        conf_dir = "/etc/systemd/journald.conf.d"
        os.makedirs(conf_dir, exist_ok=True)
        with open(os.path.join(conf_dir, "tt-panel.conf"), "w") as f:
            f.write("[Journal]\nSystemMaxUse=%dM\n" % max_mb)
    except Exception:
        pass


@app.get("/api/telegram")
async def get_telegram(request: Request):
    await require_auth(request)
    from services.notify import get_settings, DEFAULTS
    cfg = await asyncio.to_thread(get_settings)
    # never hand the token back to the browser, only whether one is stored
    safe = {k: v for k, v in cfg.items() if k != "bot_token"}
    safe["bot_token_set"] = bool(cfg.get("bot_token"))
    safe["defaults"] = {k: v for k, v in DEFAULTS.items() if k != "bot_token"}
    from services.notify import peer_status
    safe["peer_status"] = peer_status()
    return {"telegram": safe}


@app.put("/api/telegram")
async def update_telegram(request: Request):
    await require_auth(request)
    from services.notify import DEFAULTS
    body = await request.json()
    updates = {}
    for key in ("enabled", "alert_service_down", "alert_cert_expiring",
                "alert_disk_full", "alert_login_lockout"):
        if key in body:
            updates[key] = bool(body[key])
    if "chat_id" in body:
        updates["chat_id"] = str(body["chat_id"]).strip()[:64]
    if "alert_peer_down" in body:
        updates["alert_peer_down"] = bool(body["alert_peer_down"])
    # an empty token means "keep the stored one"; "-" clears it
    if body.get("bot_token"):
        token = str(body["bot_token"]).strip()
        updates["bot_token"] = "" if token == "-" else token[:200]
    if "cert_days_threshold" in body:
        updates["cert_days_threshold"] = _clamped_int(body, "cert_days_threshold", 1, 90)
    if "disk_percent_threshold" in body:
        updates["disk_percent_threshold"] = _clamped_int(body, "disk_percent_threshold", 50, 99)

    def _mutate(db):
        cfg = db.setdefault("telegram", dict(DEFAULTS))
        cfg.update(updates)
        return {k: v for k, v in cfg.items() if k != "bot_token"}

    saved = await asyncio.to_thread(update_panel_db, _mutate)
    return {"ok": True, "telegram": saved}


@app.post("/api/telegram/test")
async def test_telegram(request: Request):
    await require_auth(request)
    from services.notify import send_message
    import socket
    ok, err = await asyncio.to_thread(
        send_message,
        "✅ <b>TrustTunnel panel</b>\nTest message — alerts are configured correctly.\n\n<i>%s</i>"
        % socket.gethostname())
    if not ok:
        raise HTTPException(400, "Telegram rejected the message: " + err)
    return {"ok": True}


@app.get("/api/disk-info")
async def disk_info(request: Request):
    await require_auth(request)

    def _query():
        import os
        result = {"items": []}
        try:
            st = os.statvfs("/")
            total = st.f_frsize * st.f_blocks
            free = st.f_frsize * st.f_bfree
            result["disk_total_gb"] = round(total / 1073741824, 1)
            result["disk_free_gb"] = round(free / 1073741824, 1)
            result["disk_pct"] = round(100 * (total - free) / total, 1) if total > 0 else 0
        except Exception:
            pass
        paths = [
            ("/var/log/journal", "journald"),
            (str(LOG_FILE), "trusttunnel log"),
            (str(LOG_FILE) + ".1", "trusttunnel log.1"),
        ]
        from config import STATS_DB
        paths.append((str(STATS_DB), "stats.db"))
        for p, label in paths:
            try:
                from pathlib import Path
                pp = Path(p)
                if pp.is_dir():
                    size = sum(f.stat().st_size for f in pp.rglob("*") if f.is_file())
                elif pp.exists():
                    size = pp.stat().st_size
                else:
                    continue
                result["items"].append({"path": p, "label": label, "size_mb": round(size / 1048576, 1)})
            except Exception:
                pass
        return result

    return await asyncio.to_thread(_query)


@app.post("/api/cleanup-logs")
async def cleanup_logs(request: Request):
    await require_auth(request)

    def _run():
        cleaned = []
        try:
            r = subprocess.run(
                ["journalctl", "--vacuum-size=50M"],
                capture_output=True, text=True, timeout=30
            )
            if "freed" in r.stdout:
                cleaned.append("journald: " + r.stdout.strip().split("\n")[-1])
        except Exception:
            pass
        try:
            for suffix in [".2.gz", ".3.gz", ".4.gz", ".1"]:
                old = LOG_FILE.with_name(LOG_FILE.name + suffix)
                if old.exists():
                    size = old.stat().st_size
                    old.unlink()
                    cleaned.append("removed %s (%.1f MB)" % (old.name, size / 1048576))
        except Exception as e:
            logger.error("Log cleanup error: %s", e)
        return {"ok": True, "cleaned": cleaned}

    return await asyncio.to_thread(_run)


@app.post("/api/telegram/check-peers")
async def check_peers_now(request: Request):
    await require_auth(request)
    from services.notify import check_peers, peer_status
    await asyncio.to_thread(check_peers)
    return {"peer_status": peer_status()}


# ── Subscription (endpoint 1.3.1+) ───────────────────────────────

@app.get("/api/subscription")
async def get_subscription(request: Request):
    await require_auth(request)
    from services.toml_settings import parse_subscription
    ver = await asyncio.to_thread(endpoint_version)
    sub = await asyncio.to_thread(parse_subscription) or {}
    domain = get_domain()
    return {
        "supported": _version_tuple(ver) >= (1, 3, 1),
        "endpoint_version": ver,
        "enabled": bool(sub.get("enabled")),
        "path": sub.get("path", "/subscription"),
        "name": sub.get("name", ""),
        "hostname": sub.get("hostname", domain),
        "url": "https://%s%s" % (sub.get("hostname", domain), sub.get("path", "/subscription")),
    }


@app.put("/api/subscription")
async def put_subscription(request: Request):
    await require_auth(request)
    from services.toml_settings import save_subscription
    ver = await asyncio.to_thread(endpoint_version)
    if _version_tuple(ver) < (1, 3, 1):
        raise HTTPException(400, "Subscriptions need endpoint 1.3.1 or newer (this one is %s)" % (ver or "unknown"))
    body = await request.json()
    domain = get_domain()
    path = "/" + str(body.get("path") or "/subscription").strip().strip("/")
    if config.PANEL_BASE_PATH and (path == config.PANEL_BASE_PATH or path.startswith(config.PANEL_BASE_PATH + "/")):
        raise HTTPException(400, "The subscription path must not overlap the panel's path")
    try:
        await asyncio.to_thread(save_subscription, bool(body.get("enabled")), path,
                                str(body.get("name") or ""), domain, "%s:443" % domain)
    except ValueError as e:
        raise HTTPException(400, str(e))
    # The endpoint re-reads [subscription] on SIGHUP: no tunnel is dropped.
    ok, err = await asyncio.to_thread(safe_sighup)
    if not ok:
        raise HTTPException(500, "Saved, but the endpoint did not reload it: " + err)
    return {"ok": True}


@app.get("/api/geo-status")
async def geo_status_route(request: Request):
    await require_auth(request)
    from network import geo_status
    return geo_status()
