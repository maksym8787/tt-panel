"""Applying configuration to the endpoint without ever leaving it down.

The panel is reachable only through the endpoint's reverse proxy, so a restart
that fails takes the panel away with the VPN. Every restart here therefore:

  1. refuses to start when a config file does not parse (the running endpoint
     keeps its old, working config);
  2. waits until the new process is up and stays up;
  3. otherwise puts back the files from the last healthy start and restarts
     again, so the server comes back exactly as it was.

Most changes (users, passwords, vpn.toml) only take effect on a restart, which
drops every tunnel: TrustTunnel 1.3 re-reads TLS hosts and the subscription on
SIGHUP, but not credentials. When that happens is the operator's choice:
"auto" (a few seconds after the change), "manual" (a button) or "night" (at a
quiet hour). Pending changes survive a panel restart.
"""
import os
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

from config import (
    logger, VPN_TOML, HOSTS_TOML, RULES_TOML, CREDS_TOML, TT_DIR, LAST_GOOD_DIR,
)

RELOAD_DEBOUNCE = 5.0
APPLY_MODES = ("auto", "manual", "night")
DEFAULT_NIGHT_HOUR = 4
HEALTH_WAIT = 6
CONFIG_FILES = (VPN_TOML, HOSTS_TOML, RULES_TOML, CREDS_TOML)

_reload_timer = None
_timer_lock = threading.Lock()
# One restart at a time, whoever asks: a timer, a button or the night window.
_apply_lock = threading.Lock()
_last_reload_ok = True
_last_reload_error = ""
_last_night_apply = None
_last_failed_apply = 0.0
RETRY_FAILED_AFTER = 600


# ── settings & persisted state ─────────────────────────────────

def _panel():
    from auth import load_panel_db
    return load_panel_db()


def apply_settings():
    ps = _panel().get("panel_settings", {}) or {}
    mode = ps.get("apply_mode", "auto")
    if mode not in APPLY_MODES:
        mode = "auto"
    try:
        hour = int(ps.get("night_hour", DEFAULT_NIGHT_HOUR)) % 24
    except (TypeError, ValueError):
        hour = DEFAULT_NIGHT_HOUR
    return mode, hour


def pending_info():
    return _panel().get("pending_reload") or None


def is_reload_pending():
    return bool(pending_info())


def _set_pending(detail):
    from auth import update_panel_db

    def _mutate(db):
        pr = db.get("pending_reload") or {"since": int(time.time()), "detail": ""}
        if detail:
            parts = [p for p in pr.get("detail", "").split(", ") if p]
            if detail not in parts:
                parts.append(detail)
            pr["detail"] = ", ".join(parts[-20:])
        db["pending_reload"] = pr

    update_panel_db(_mutate)


def _take_pending():
    from auth import update_panel_db

    def _mutate(db):
        return db.pop("pending_reload", None)

    return update_panel_db(_mutate) or {}


def _log_restart(reason, detail=""):
    from auth import update_panel_db
    try:
        entry = {"ts": datetime.now().strftime("%d.%m.%Y %H:%M:%S"), "reason": reason}
        if detail:
            entry["detail"] = detail[:300]

        def _mutate(panel):
            history = panel.get("restart_history", [])
            history.insert(0, entry)
            panel["restart_history"] = history[:100]

        update_panel_db(_mutate)
    except Exception as e:
        logger.error("Failed to log restart: %s", e)


# ── validation ────────────────────────────────────────────────

def _parse_toml(path: Path):
    import tomllib
    with open(path, "rb") as f:
        return tomllib.load(f)


def _resolve(p: str) -> Path:
    q = Path(p)
    return q if q.is_absolute() else TT_DIR / q


def _cert_matches_key(cert: Path, key: Path) -> str:
    """'' when cert parses and belongs to key, else the reason."""
    try:
        a = subprocess.run(["openssl", "x509", "-in", str(cert), "-noout", "-pubkey"],
                           capture_output=True, text=True, timeout=10)
        if a.returncode != 0 or "BEGIN PUBLIC KEY" not in a.stdout:
            return "%s is not a valid certificate" % cert.name
        b = subprocess.run(["openssl", "pkey", "-in", str(key), "-pubout"],
                           capture_output=True, text=True, timeout=10)
        if b.returncode != 0 or "BEGIN PUBLIC KEY" not in b.stdout:
            return "%s is not a valid private key" % key.name
        if a.stdout.strip() != b.stdout.strip():
            return "%s does not belong to %s" % (key.name, cert.name)
    except Exception as e:
        return "certificate check failed: %s" % e
    return ""


HOST_LISTS = ("main_hosts", "ping_hosts", "speedtest_hosts", "reverse_proxy_hosts", "subscription_hosts")


def validate_tls_hosts() -> str:
    """'' when hosts.toml and every certificate it names would load."""
    try:
        data = _parse_toml(HOSTS_TOML)
    except Exception as e:
        return "hosts.toml: %s" % e
    if not data.get("main_hosts"):
        return "hosts.toml has no main_hosts"
    for section in HOST_LISTS:
        for h in data.get(section) or []:
            cert, key = h.get("cert_chain_path"), h.get("private_key_path")
            if not cert or not key:
                return "%s %s: certificate or key path missing" % (section, h.get("hostname", "?"))
            c, k = _resolve(cert), _resolve(key)
            if not c.exists() or not k.exists():
                return "%s %s: %s not found" % (section, h.get("hostname", "?"),
                                                c.name if not c.exists() else k.name)
            err = _cert_matches_key(c, k)
            if err:
                return "%s %s: %s" % (section, h.get("hostname", "?"), err)
    return ""


def validate_vpn_text(text: str) -> str:
    """'' when vpn.toml content is safe to start with; otherwise why not."""
    import tomllib
    import config
    try:
        data = tomllib.loads(text)
    except Exception as e:
        return "vpn.toml: %s" % e
    if not data.get("listen_address"):
        return "vpn.toml: listen_address is required"
    if not data.get("credentials_file"):
        return "vpn.toml: credentials_file is required"
    # Without its reverse proxy entry the panel would lock itself out.
    if config.BEHIND_PROXY and config.PANEL_BASE_PATH:
        rp = data.get("reverse_proxy") or {}
        addr = str(rp.get("server_address", ""))
        mask = "/" + str(rp.get("path_mask", "")).strip("/")
        base = config.PANEL_BASE_PATH
        # The installer uses "/" (the panel serves its own decoy for every
        # other path); a mask equal to or above the panel's path works too.
        covers = mask == "/" or base == mask or base.startswith(mask + "/")
        if not rp or not addr.endswith(":%d" % config.PANEL_PORT) or not covers:
            return ("vpn.toml: [reverse_proxy] must keep server_address = \"127.0.0.1:%d\" and a "
                    "path_mask that covers \"%s\" - it is the panel's only way in"
                    % (config.PANEL_PORT, base))
    sub = data.get("subscription")
    if sub is not None:
        if not isinstance(sub, dict):
            return "vpn.toml: [subscription] must be a table"
        if sub.get("enabled") and not str(sub.get("hostname", "")):
            return "vpn.toml: [subscription] needs hostname"
        path = str(sub.get("path", "/subscription"))
        if not path.startswith("/"):
            return "vpn.toml: [subscription] path must start with /"
    return ""


def validate_rules_text(text: str) -> str:
    import tomllib
    try:
        tomllib.loads(text)
    except Exception as e:
        return "rules.toml: %s" % e
    return ""


def validate_all() -> str:
    try:
        err = validate_vpn_text(VPN_TOML.read_text())
    except OSError as e:
        err = "vpn.toml: %s" % e
    if err:
        return err
    if RULES_TOML.exists():
        err = validate_rules_text(RULES_TOML.read_text())
        if err:
            return err
    try:
        _parse_toml(CREDS_TOML)
    except Exception as e:
        return "credentials.toml: %s" % e
    return validate_tls_hosts()


# ── service control ───────────────────────────────────────────

def _systemctl(*args, timeout=30):
    try:
        r = subprocess.run(["systemctl", *args], capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, (r.stderr or r.stdout or "").strip()[:300]
    except subprocess.TimeoutExpired:
        return False, "systemctl %s timed out" % " ".join(args)
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)


def service_state():
    try:
        r = subprocess.run(["systemctl", "show", "trusttunnel", "-p", "ActiveState", "-p", "MainPID"],
                           capture_output=True, text=True, timeout=10)
        st = dict(line.split("=", 1) for line in r.stdout.splitlines() if "=" in line)
        return st.get("ActiveState", ""), st.get("MainPID", "0")
    except Exception:
        return "", "0"


def _wait_healthy(seconds=HEALTH_WAIT) -> bool:
    """Up, and the same process for the second half of the wait (no crash loop)."""
    time.sleep(seconds / 2)
    state1, pid1 = service_state()
    time.sleep(seconds / 2)
    state2, pid2 = service_state()
    return state1 == state2 == "active" and pid1 == pid2 and pid1 not in ("", "0")


def _journal_tail(n=6) -> str:
    try:
        r = subprocess.run(["journalctl", "-u", "trusttunnel", "-n", str(n), "--no-pager", "-q", "-o", "cat"],
                           capture_output=True, text=True, timeout=10)
        return " | ".join(line.strip()[:160] for line in r.stdout.splitlines()[-n:])
    except Exception:
        return ""


def snapshot_last_good(staged=None):
    """Record the files the running service was started with. `staged` is a
    dict of name -> bytes captured before the restart, so a file edited while
    the health check ran is not promoted untested."""
    try:
        LAST_GOOD_DIR.mkdir(mode=0o700, exist_ok=True)
        for f in CONFIG_FILES:
            dst = LAST_GOOD_DIR / f.name
            if staged is not None:
                if f.name in staged:
                    tmp = dst.with_suffix(".tmp")
                    tmp.write_bytes(staged[f.name])
                    os.chmod(str(tmp), 0o600)
                    os.replace(str(tmp), str(dst))
            elif f.exists():
                shutil.copy2(str(f), str(dst))
                os.chmod(str(dst), 0o600)
        # copy2 keeps the sources' mtimes; this marks when the snapshot was taken
        (LAST_GOOD_DIR / ".stamp").touch()
    except OSError as e:
        logger.warning("Could not save last-good config: %s", e)


def _restore_last_good(files=CONFIG_FILES) -> bool:
    if not LAST_GOOD_DIR.is_dir():
        return False
    restored = False
    for f in files:
        good = LAST_GOOD_DIR / f.name
        if not good.exists():
            continue
        try:
            if f.exists() and f.read_bytes() == good.read_bytes():
                continue
            if f.exists():
                shutil.copy2(str(f), str(f) + ".failed")
            shutil.copy2(str(good), str(f))
            os.chmod(str(f), 0o600)
            restored = True
        except OSError as e:
            logger.error("Could not restore %s: %s", f.name, e)
    return restored


def init_last_good():
    """At panel start: a running endpoint means its current files are good."""
    if not (LAST_GOOD_DIR / VPN_TOML.name).exists() and service_state()[0] == "active":
        snapshot_last_good()


def restart_safely():
    """Restart; on failure roll back. Returns (ok, error, rolled_back)."""
    err = validate_all()
    if err:
        logger.error("Not restarting, config invalid: %s", err)
        return False, err, False
    staged = {}
    for f in CONFIG_FILES:
        try:
            staged[f.name] = f.read_bytes()
        except OSError:
            pass
    ok, out = _systemctl("restart", "trusttunnel")
    if ok and _wait_healthy():
        snapshot_last_good(staged)
        return True, "", False
    failure = out or _journal_tail() or "service did not stay up"
    logger.error("Endpoint failed after restart: %s", failure)
    # Roll back in two steps. Accounts are restored only if the other files
    # were not enough: a lost account would also be deleted cluster-wide.
    steps = [tuple(f for f in CONFIG_FILES if f != CREDS_TOML), (CREDS_TOML,)]
    for i, files in enumerate(steps):
        if not _restore_last_good(files):
            continue
        _systemctl("restart", "trusttunnel")
        if _wait_healthy():
            if CREDS_TOML in files:
                try:
                    from services.sync import pause_for_rollback
                    pause_for_rollback()
                except Exception as e:
                    logger.warning("Could not pause sync after rollback: %s", e)
            logger.warning("Rolled back to the last working configuration")
            try:
                from services.notify import notify_event
                notify_event("rollback", "Configuration rolled back",
                             "The endpoint did not start with the new settings and was restored "
                             "to the last working configuration.\n%s" % failure[:300])
            except Exception:
                pass
            return False, failure, True
    return False, failure, False


def safe_sighup():
    """Reload TLS hosts and subscription without dropping tunnels.

    The endpoint panics (and drops every tunnel) when it cannot load what it is
    told to reload, so everything is checked first.
    """
    err = validate_tls_hosts()
    if not err:
        try:
            err = validate_vpn_text(VPN_TOML.read_text())
        except OSError as e:
            err = str(e)
    if err:
        return False, err
    state, pid = service_state()
    if state != "active":
        return False, "the service is not running"
    ok, out = _systemctl("reload", "trusttunnel")
    if not ok:
        return False, out
    time.sleep(1.5)
    state2, pid2 = service_state()
    if state2 != "active" or pid2 != pid:
        return False, "the endpoint restarted while reloading: " + _journal_tail(3)
    return True, ""


# ── scheduling ────────────────────────────────────────────────

def _matches_last_good() -> bool:
    """True when every config file is byte-identical to the copy the running
    service was last started with, e.g. a user added and then deleted."""
    if not LAST_GOOD_DIR.is_dir():
        return False
    state, pid = service_state()
    if state != "active" or pid in ("", "0"):
        return False
    try:
        # The snapshot must be newer than the running process; a restart done
        # outside the panel (shell, reboot after manual edits) makes it stale.
        started = os.stat("/proc/%s" % pid).st_mtime
        if (LAST_GOOD_DIR / ".stamp").stat().st_mtime < started:
            return False
        for f in CONFIG_FILES:
            good = LAST_GOOD_DIR / f.name
            if f.exists() != good.exists():
                return False
            if f.exists() and f.read_bytes() != good.read_bytes():
                return False
    except OSError:
        return False
    return True


def _apply(reason):
    global _last_reload_ok, _last_reload_error, _last_failed_apply
    with _apply_lock:
        pending = _take_pending()
        detail = pending.get("detail", "")
        # Automatic applies skip a restart that would change nothing. A log
        # level change lives outside the config files, so it always restarts.
        if reason in ("config_change", "night_window") and "log_level:" not in detail \
                and _matches_last_good():
            logger.info("Pending changes cancel out (%s); no restart needed", detail)
            _last_reload_ok, _last_reload_error = True, ""
            return {"ok": True, "error": "", "rolled_back": False, "noop": True}
        ok, err, rolled = restart_safely()
        _last_reload_ok = ok
        _last_reload_error = err
        if not ok:
            _last_failed_apply = time.time()
        if ok:
            logger.info("Endpoint restarted (%s)", reason)
            _log_restart(reason, detail)
        elif rolled:
            _log_restart("rollback", (detail + " — " if detail else "") + err)
        else:
            # Nothing was applied; keep the changes pending so they are not lost.
            if detail:
                _set_pending(detail)
        return {"ok": ok, "error": err, "rolled_back": rolled}


def _do_deferred_reload():
    global _reload_timer
    with _timer_lock:
        _reload_timer = None
    _apply("config_change")


def schedule_reload(detail=""):
    """Record a change that needs a restart and apply it per the chosen mode."""
    global _reload_timer
    _set_pending(detail)
    mode, _ = apply_settings()
    if mode != "auto":
        return
    with _timer_lock:
        if _reload_timer is not None:
            _reload_timer.cancel()
        _reload_timer = threading.Timer(RELOAD_DEBOUNCE, _do_deferred_reload)
        _reload_timer.daemon = True
        _reload_timer.start()


def apply_reload_now(reason="manual"):
    global _reload_timer
    with _timer_lock:
        if _reload_timer is not None:
            _reload_timer.cancel()
            _reload_timer = None
    return _apply(reason)


def tick():
    """Called by the collector every cycle."""
    global _last_night_apply
    if not is_reload_pending():
        return
    mode, hour = apply_settings()
    now = datetime.now()
    if mode == "night":
        key = now.strftime("%Y-%m-%d")
        if now.hour == hour and _last_night_apply != key:
            _last_night_apply = key
            _apply("night_window")
    elif mode == "auto" and _reload_timer is None and not _apply_lock.locked():
        # A change made just before the panel restarted, or an apply that failed.
        pr = pending_info() or {}
        if time.time() - pr.get("since", 0) > 30 and \
                time.time() - _last_failed_apply > RETRY_FAILED_AFTER:
            _apply("config_change")


def last_reload_ok():
    return _last_reload_ok


def last_reload_error():
    return _last_reload_error
