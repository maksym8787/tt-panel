import re
import secrets
import string
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

from config import TT_DIR, VPN_TOML, HOSTS_TOML, CREDS_TOML, PLACEHOLDER_USER, logger
import config

# Serialises read-modify-write of credentials.toml across request threads.
_creds_lock = threading.RLock()

# TrustTunnel's endpoint only knows these export formats (see `-f` in the binary).
EXPORT_FORMATS = ("toml", "deeplink")

USERNAME_RE = re.compile(r'^[a-zA-Z0-9_\-]{1,64}$')

# The endpoint refuses to start on a credentials file with no [[client]] at all
# (an empty file and `client = []` both fail to parse). With the panel behind
# the endpoint's reverse proxy that would take the panel down together with
# the VPN the moment the last user is removed. So an empty user list is
# written as one placeholder client (PLACEHOLDER_USER, defined in config)
# whose password is random and discarded: nobody can authenticate as it, and
# the panel never shows it.


def placeholder_client_toml():
    return '[[client]]\nusername = "%s"\npassword = "%s"\n' % (
        PLACEHOLDER_USER, secrets.token_urlsafe(36))


def _parse_toml_stdlib(path: Path) -> list:
    if sys.version_info < (3, 11):
        return None
    import tomllib
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
        return data.get("client", [])
    except Exception as e:
        logger.warning("tomllib failed to parse %s: %s, falling back to manual parser", path, e)
        return None


def _toml_escape(s):
    # Every control character must be escaped, or the file no longer parses
    # and the endpoint cannot start (TOML basic strings forbid them raw).
    out = []
    for ch in str(s):
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ord(ch) < 0x20 or ord(ch) == 0x7f:
            out.append("\\u%04x" % ord(ch))
        else:
            out.append(ch)
    return "".join(out)


def _normalize_client(c):
    return {
        "username": c.get("username", ""),
        "password": c.get("password", ""),
        "created_at": c.get("created_at", "") or datetime.now().isoformat(timespec="seconds"),
        "enabled": c.get("enabled", True) if isinstance(c.get("enabled"), bool) else str(c.get("enabled", "true")).lower() != "false",
    }


def write_credentials(clients):
    from auth import update_panel_db
    from services.toml_settings import _atomic_write_text, _backup
    with _creds_lock:
        lines = []
        disabled_store = []
        for c in clients:
            if not c.get("username"):
                continue
            created = c.get("created_at", "")
            if c.get("enabled", True):
                lines.append("[[client]]")
                lines.append('username = "%s"' % _toml_escape(c["username"]))
                lines.append('password = "%s"' % _toml_escape(c["password"]))
                if created:
                    lines.append('created_at = "%s"' % _toml_escape(created))
                lines.append("")
            else:
                disabled_store.append({
                    "username": c["username"],
                    "password": c["password"],
                    "created_at": created,
                })
        _backup(CREDS_TOML)
        body = "\n".join(lines) if lines else placeholder_client_toml()
        # 0600: this file holds every VPN password in cleartext.
        _atomic_write_text(CREDS_TOML, body, mode=0o600)

        def _mutate(panel):
            panel["disabled_users"] = disabled_store

        update_panel_db(_mutate)


def _read_credentials_file():
    if not CREDS_TOML.exists():
        return []
    raw = _parse_toml_stdlib(CREDS_TOML)
    if raw is not None:
        return [_normalize_client(c) for c in raw if c.get("username") != PLACEHOLDER_USER]
    raw_clients = []
    current = {}
    for line in CREDS_TOML.read_text().splitlines():
        line = line.strip()
        if line == "[[client]]":
            if current:
                raw_clients.append(current)
            current = {}
        elif "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            current[k.strip()] = v.strip().strip('"')
    if current:
        raw_clients.append(current)
    return [_normalize_client(c) for c in raw_clients if c.get("username") != PLACEHOLDER_USER]


def parse_credentials():
    """Read the client list. Pure read — never writes (GET must stay idempotent)."""
    from auth import load_panel_db
    with _creds_lock:
        clients = _read_credentials_file()
        for c in clients:
            c["enabled"] = True
        panel = load_panel_db()
        for d in panel.get("disabled_users", []):
            clients.append({
                "username": d.get("username", ""),
                "password": d.get("password", ""),
                "created_at": d.get("created_at", ""),
                "enabled": False,
            })
        return clients


def update_credentials(mutator):
    """Atomic read-modify-write of the client list.

    `mutator(clients)` mutates the list in place (use `clients[:] = ...` to
    replace it) and returns whatever the caller needs back.
    """
    with _creds_lock:
        clients = parse_credentials()
        result = mutator(clients)
        write_credentials(clients)
        return result


def backfill_created_at():
    """One-off migration for legacy entries without created_at. Called at startup."""
    try:
        with _creds_lock:
            clients = parse_credentials()
            if not any(not c.get("created_at") for c in clients):
                return
            now = datetime.now().isoformat(timespec="seconds")
            for c in clients:
                if not c.get("created_at"):
                    c["created_at"] = now
            write_credentials(clients)
            logger.info("Backfilled created_at for legacy credentials")
    except Exception as e:
        logger.warning("created_at backfill failed: %s", e)


def get_domain():
    if config.DOMAIN:
        return config.DOMAIN
    if HOSTS_TOML.exists():
        for line in HOSTS_TOML.read_text().splitlines():
            if "hostname" in line and "=" in line:
                config.DOMAIN = line.split("=", 1)[1].strip().strip('"')
                return config.DOMAIN
    return "unknown"


def client_display_name(domain):
    """What the client app shows as the server's name.

    Without -n the endpoint emits no name tag at all and the app falls back to
    a literal "Server", which is useless once someone has two of them. The
    operator can set a friendly name in panel settings; otherwise the domain.
    """
    try:
        from auth import load_panel_db
        name = (load_panel_db().get("panel_settings") or {}).get("client_name") or ""
        name = str(name).strip()
    except Exception:
        name = ""
    return name or domain


def _clean_export(stdout, fmt):
    """Keep only the configuration itself.

    In deeplink mode the endpoint prints the tt:// URI followed by a blank line
    and a "To connect on mobile, you can scan QR code on the page: https://..."
    hint. Feeding all of that into the QR made phones open the app with a
    payload it could not parse, so nothing was added. The official qr.html
    encodes exactly 'tt://?' + payload and nothing else; so do we.
    """
    if fmt == "deeplink":
        for line in stdout.splitlines():
            line = line.strip()
            if line.startswith("tt://"):
                return line
        return None
    return stdout.strip()


def _read_varint(data: bytes, off: int):
    first = data[off]
    n = 1 << (first >> 6)
    if off + n > len(data):
        raise ValueError("truncated varint")
    v = first & 0x3F
    for i in range(1, n):
        v = (v << 8) | data[off + i]
    return v, off + n


def deeplink_compat_v1(link: str) -> str:
    """Re-label a format-2 deep-link as format 1 when that loses nothing.

    Endpoint 1.3.1 marks every link as format 2, and app versions that know
    only format 1 refuse such a QR even though the content is unchanged. Format
    2 is only needed for subscription-only links that carry no hostname; for
    everything else TrustTunnel itself returns to format 1 after 1.3.1. Unknown
    tags are skipped by format-1 parsers, so the newer optional fields survive.
    """
    import base64
    if not link or not link.startswith("tt://"):
        return link
    prefix = "tt://?" if link.startswith("tt://?") else "tt://"
    payload = link[len(prefix):]
    try:
        data = bytearray(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        off, version_at, tags = 0, None, set()
        while off < len(data):
            tag, off = _read_varint(data, off)
            length, off = _read_varint(data, off)
            if off + length > len(data):
                return link
            if tag == 0x00 and length == 1:
                version_at = off
            tags.add(tag)
            off += length
    except Exception:
        return link
    if version_at is None or data[version_at] != 2 or 0x01 not in tags:
        return link
    data[version_at] = 1
    out = base64.urlsafe_b64encode(bytes(data)).decode()
    if "=" not in payload:
        out = out.rstrip("=")
    return prefix + out


def export_client_config(username, fmt="toml"):
    if fmt not in EXPORT_FORMATS:
        raise ValueError("unsupported format: %s" % fmt)
    if not USERNAME_RE.match(username or ""):
        raise ValueError("invalid username")
    domain = get_domain()
    cmd = [str(TT_DIR / "trusttunnel_endpoint"), str(VPN_TOML), str(HOSTS_TOML),
           "-c", username, "-a", domain, "-f", fmt,
           "-n", client_display_name(domain)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10, cwd=str(TT_DIR))
        if r.returncode == 0:
            out = _clean_export(r.stdout, fmt)
            return deeplink_compat_v1(out) if fmt == "deeplink" and out else out
        logger.error("export_client_config failed (rc=%d): %s", r.returncode, r.stderr.strip()[:300])
    except Exception as e:
        logger.error("export_client_config exception: %s", e)
    return None


def generate_password(length=16):
    return ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(length))
