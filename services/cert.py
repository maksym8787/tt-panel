import os
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

from config import CERTS_DIR, CERT_AUTO_RENEW_DAYS, logger
from services.credentials import get_domain


def get_cert_days_remaining():
    cert = CERTS_DIR / "cert.pem"
    if not cert.exists():
        return None
    try:
        r = subprocess.run(["openssl", "x509", "-in", str(cert), "-noout", "-enddate"],
            capture_output=True, text=True, timeout=5)
        for line in r.stdout.splitlines():
            if "notAfter" in line:
                date_str = line.split("=", 1)[1].strip()
                from email.utils import parsedate_to_datetime
                exp = parsedate_to_datetime(date_str)
                delta = exp - datetime.now(exp.tzinfo)
                return {"days": delta.days, "date": date_str, "iso": exp.isoformat()}
    except Exception as e:
        logger.error("Certificate check error: %s", e)
    return None


# Renewal stops the VPN and binds :80 — only one may run at a time, whether it
# was triggered by the collector thread or by an operator hitting the button.
_renew_lock = threading.Lock()

_DOMAIN_RE = re.compile(r'^(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?'
                        r'(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$')


def _fingerprint_file(path: Path) -> str:
    try:
        r = subprocess.run(["openssl", "x509", "-in", str(path), "-noout", "-fingerprint", "-sha256"],
                           capture_output=True, text=True, timeout=10)
        return r.stdout.strip().split("=", 1)[-1] if r.returncode == 0 else ""
    except Exception:
        return ""


def served_fingerprint(domain: str) -> str:
    """Fingerprint of the certificate the endpoint is serving right now."""
    try:
        r = subprocess.run(
            ["openssl", "s_client", "-connect", "127.0.0.1:443", "-servername", domain],
            input="", capture_output=True, text=True, timeout=10)
        pem = r.stdout[r.stdout.find("-----BEGIN CERTIFICATE-----"):r.stdout.find("-----END CERTIFICATE-----") + 25]
        if "BEGIN CERTIFICATE" not in pem:
            return ""
        r2 = subprocess.run(["openssl", "x509", "-noout", "-fingerprint", "-sha256"],
                            input=pem, capture_output=True, text=True, timeout=10)
        return r2.stdout.strip().split("=", 1)[-1] if r2.returncode == 0 else ""
    except Exception:
        return ""


def _install_cert_files(le_dir: Path):
    """Copy the Let's Encrypt pair into place atomically. Returns (changed, error)."""
    from services.reload import _cert_matches_key
    src_cert, src_key = le_dir / "fullchain.pem", le_dir / "privkey.pem"
    if not src_cert.exists() or not src_key.exists():
        return False, "no certificate in %s" % le_dir
    err = _cert_matches_key(src_cert, src_key)
    if err:
        return False, err
    CERTS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(str(CERTS_DIR), 0o700)
    except OSError:
        pass
    dst_cert, dst_key = CERTS_DIR / "cert.pem", CERTS_DIR / "key.pem"
    if dst_cert.exists() and dst_key.exists() and \
            dst_cert.read_bytes() == src_cert.read_bytes() and dst_key.read_bytes() == src_key.read_bytes():
        return False, ""
    # Write both, then swap: the endpoint never sees a cert next to the old key.
    for src, dst, mode in ((src_cert, dst_cert, 0o644), (src_key, dst_key, 0o600)):
        tmp = dst.with_suffix(dst.suffix + ".new")
        shutil.copyfile(str(src), str(tmp))
        os.chmod(str(tmp), mode)
    for dst in (dst_cert, dst_key):
        os.replace(str(dst.with_suffix(dst.suffix + ".new")), str(dst))
    logger.info("Certificate installed from %s", le_dir)
    return True, ""


def _restart_panel_later():
    """Only when the panel serves TLS itself: uvicorn loads its cert once at boot."""
    import config
    if not config._ssl_configured:
        return

    def _later():
        time.sleep(3)
        try:
            subprocess.run(["systemctl", "restart", "tt-admin"], timeout=30, capture_output=True)
        except Exception as e:
            logger.error("Failed to restart panel after cert renewal: %s", e)

    threading.Thread(target=_later, daemon=True).start()


def activate_new_cert(domain: str):
    """Make the endpoint serve the installed cert without dropping tunnels.

    SIGHUP re-reads the TLS hosts (verified on 1.3.1: same PID, sessions kept).
    If the served certificate still differs, fall back to a safe restart.
    """
    from services.reload import safe_sighup, apply_reload_now
    want = _fingerprint_file(CERTS_DIR / "cert.pem")
    ok, err = safe_sighup()
    if ok and served_fingerprint(domain) == want:
        return True, "Certificate renewed and loaded without interrupting connections"
    logger.warning("Certificate not picked up by reload (%s); restarting", err or "old cert still served")
    res = apply_reload_now("cert_renewal")
    if res.get("ok") and served_fingerprint(domain) == want:
        return True, "Certificate renewed (the VPN was restarted to load it)"
    return False, "Certificate installed but not loaded: " + (res.get("error") or err or "unknown")


def _do_cert_renewal(domain: str) -> dict:
    from services.reload import _log_restart
    if not _DOMAIN_RE.match(domain or ""):
        return {"ok": False, "message": "Invalid domain: %r" % domain}
    if not shutil.which("certbot"):
        return {"ok": False, "message": "certbot not installed. Run: apt install certbot"}
    if not _renew_lock.acquire(blocking=False):
        return {"ok": False, "message": "A certificate renewal is already running"}

    try:
        # The endpoint listens on 443 only, so certbot's standalone server can
        # take port 80 while the VPN keeps running. No --force-renewal: a cert
        # that is still fresh is left alone (Let's Encrypt rate limits).
        r = subprocess.run(
            ["certbot", "certonly", "--standalone", "-d", domain, "--non-interactive",
             "--agree-tos", "--register-unsafely-without-email", "--keep-until-expiring"],
            capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            tail = (r.stderr or r.stdout or "").strip().splitlines()[-3:]
            logger.error("Certbot failed (rc=%d): %s", r.returncode, (r.stderr or "")[:500])
            return {"ok": False, "message": "Certbot error: " + " ".join(tail)[:300]}
        changed, err = _install_cert_files(Path("/etc/letsencrypt/live/%s" % domain))
        if err:
            return {"ok": False, "message": err}
        if not changed:
            return {"ok": True, "message": "Certificate is still valid; nothing to renew"}
        ok, msg = activate_new_cert(domain)
        if ok:
            _log_restart("cert_renewal", "reloaded" if "without" in msg else "restarted")
            _restart_panel_later()
        return {"ok": ok, "message": msg}
    except subprocess.TimeoutExpired:
        return {"ok": False, "message": "Certbot timed out"}
    except FileNotFoundError:
        return {"ok": False, "message": "certbot not found in PATH"}
    except Exception as e:
        logger.error("Certificate renewal error: %s", e)
        return {"ok": False, "message": "Renewal failed: " + type(e).__name__}
    finally:
        _renew_lock.release()


_last_cert_check = 0


def auto_renew_cert_if_needed():
    global _last_cert_check
    now = time.time()
    if now - _last_cert_check < 3600:
        return
    _last_cert_check = now
    from auth import load_panel_db
    panel = load_panel_db()
    ps = panel.get("panel_settings", {})
    if not ps.get("auto_renew_enabled", True):
        return
    renew_days = ps.get("auto_renew_days", CERT_AUTO_RENEW_DAYS)
    cert_info = get_cert_days_remaining()
    if cert_info is None:
        return
    days = cert_info.get("days", 999)
    if days <= renew_days:
        # Renewal no longer interrupts the VPN, so it need not wait for night.
        domain = get_domain()
        logger.info("Auto-renewing certificate (expires in %d days, threshold=%d)", days, renew_days)
        result = _do_cert_renewal(domain)
        if result["ok"]:
            logger.info("Auto-renewal succeeded: %s", result["message"])
        else:
            logger.error("Auto-renewal failed: %s", result["message"])
    else:
        logger.debug("Certificate OK: %d days remaining", days)
