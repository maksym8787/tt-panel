"""The endpoint's log level, set through a systemd drop-in.

TrustTunnel writes every event, connections included, at DEBUG; at INFO it
writes next to nothing. DEBUG on a busy server is ~80 000 lines an hour, which
pushes the journal's history down to minutes and records where every user
goes. So INFO is the default and the detailed connection log is opt-in.
"""
import os
import re
import subprocess

from config import LOGLEVEL_DROPIN, TT_DIR, logger

LEVELS = ("info", "debug")


def current_level() -> str:
    try:
        r = subprocess.run(["systemctl", "show", "trusttunnel", "-p", "ExecStart", "--value"],
                           capture_output=True, text=True, timeout=10)
        m = re.search(r"-l\s+(\w+)|--loglvl[= ](\w+)", r.stdout)
        if m:
            return (m.group(1) or m.group(2)).lower()
    except Exception:
        pass
    return "info"


def _exec_line(level: str) -> str:
    return "%s vpn.toml hosts.toml -l %s" % (TT_DIR / "trusttunnel_endpoint", level)


def set_level(level: str) -> str:
    """Write the drop-in and reload systemd. '' on success, else the error.

    Takes effect on the next endpoint restart (the caller schedules it).
    """
    if level not in LEVELS:
        return "unknown log level"
    text = ("# Managed by the TrustTunnel panel (Settings -> Detailed connection log).\n"
            "[Service]\nExecStart=\nExecStart=%s\n" % _exec_line(level))
    try:
        os.makedirs(os.path.dirname(LOGLEVEL_DROPIN), exist_ok=True)
        tmp = LOGLEVEL_DROPIN + ".tmp"
        with open(tmp, "w") as f:
            f.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, LOGLEVEL_DROPIN)
        r = subprocess.run(["systemctl", "daemon-reload"], capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            return (r.stderr or "daemon-reload failed").strip()[:200]
    except OSError as e:
        logger.error("Could not write %s: %s", LOGLEVEL_DROPIN, e)
        return str(e)
    logger.info("Endpoint log level set to %s (applies on restart)", level)
    return ""
