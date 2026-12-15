import json
import subprocess
import threading
import time
import urllib.parse
import urllib.request

from config import logger

_rdns_cache = {}
RDNS_TTL = 3600
RDNS_MAX_ENTRIES = 5000
_rdns_lock = threading.Lock()


def rdns_lookup(ip_port: str) -> str:
    ip = ip_port.split(":")[0]
    port = ip_port.split(":")[1] if ":" in ip_port else ""
    now = time.time()
    with _rdns_lock:
        cached = _rdns_cache.get(ip)
    if cached and now - cached[1] < RDNS_TTL:
        host = cached[0]
    else:
        try:
            r = subprocess.run(["getent", "hosts", ip], capture_output=True, text=True, timeout=1)
            if r.returncode == 0 and r.stdout.strip():
                parts = r.stdout.strip().split()
                host = parts[1] if len(parts) > 1 else ip
            else:
                host = ip
            with _rdns_lock:
                if len(_rdns_cache) >= RDNS_MAX_ENTRIES:
                    oldest_key = min(_rdns_cache, key=lambda k: _rdns_cache[k][1])
                    del _rdns_cache[oldest_key]
                _rdns_cache[ip] = (host, now)
        except (subprocess.TimeoutExpired, OSError, Exception):
            with _rdns_lock:
                _rdns_cache[ip] = (ip, now)
            host = ip
    return f"{host}:{port}" if port else host


def rdns_lookup_cached(ip_port: str) -> str:
    ip = ip_port.split(":")[0]
    port = ip_port.split(":")[1] if ":" in ip_port else ""
    with _rdns_lock:
        cached = _rdns_cache.get(ip)
    if cached:
        host = cached[0]
        return f"{host}:{port}" if port else host
    _schedule_rdns_bg(ip)
    return ip_port


_rdns_bg_queue = set()
_rdns_bg_lock = threading.Lock()
_rdns_bg_running = False


def _schedule_rdns_bg(ip: str):
    global _rdns_bg_running
    with _rdns_bg_lock:
        _rdns_bg_queue.add(ip)
        if _rdns_bg_running:
            return
        _rdns_bg_running = True
    t = threading.Thread(target=_rdns_bg_worker, daemon=True)
    t.start()


def _rdns_bg_worker():
    global _rdns_bg_running
    while True:
        with _rdns_bg_lock:
            if not _rdns_bg_queue:
                _rdns_bg_running = False
                return
            ip = _rdns_bg_queue.pop()
        rdns_lookup(ip + ":0")


# ── Geolocation from a local database ──────────────────────────
#
# Client IPs never leave the server: city and ISP come from DB-IP's free
# "Lite" databases (CC BY 4.0, https://db-ip.com), refreshed monthly in the
# background. Until the first download finishes, locations are simply empty.

import gzip
import os as _os
import shutil as _shutil
from datetime import date as _date, timedelta as _td

GEO_REFRESH_DAYS = 32
_GEO_FILES = {"city": "dbip-city-lite", "asn": "dbip-asn-lite"}
_GEO_URL = "https://download.db-ip.com/free/%s-%s.mmdb.gz"
_geo_readers = {}
_geo_lock = threading.Lock()
_geo_update_lock = threading.Lock()
_geo_cache = {}
GEO_CACHE_MAX = 2000
_EMPTY_GEO = {"country": "", "cc": "", "flag": "", "city": "", "isp": ""}
_LOCAL_GEO = {"country": "Local", "cc": "", "flag": "", "city": "", "isp": ""}


def _geo_enabled() -> bool:
    import config
    return bool(getattr(config, "GEO_LOOKUP_ENABLED", True))


def _geo_path(kind):
    import config
    return config.GEO_DIR / ("%s.mmdb" % kind)


def _reader(kind):
    """Open (or reopen after an update) one database; None if unavailable."""
    path = _geo_path(kind)
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    with _geo_lock:
        cur = _geo_readers.get(kind)
        if cur and cur[1] == mtime:
            return cur[0]
        try:
            import maxminddb
            rd = maxminddb.open_database(str(path), maxminddb.MODE_MMAP)
        except Exception as e:
            logger.warning("Geo database %s unusable: %s", path.name, e)
            return None
        if cur:
            try:
                cur[0].close()
            except Exception:
                pass
        _geo_readers[kind] = (rd, mtime)
        _geo_cache.clear()
        return rd


def _cc_to_flag(cc: str) -> str:
    if not cc or len(cc) != 2:
        return ""
    return chr(0x1F1E6 + ord(cc[0].upper()) - ord('A')) + chr(0x1F1E6 + ord(cc[1].upper()) - ord('A'))


def _is_private(ip: str) -> bool:
    import ipaddress
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return a.is_private or a.is_loopback or a.is_link_local or a.is_reserved


def _names(rec, lang):
    names = (rec or {}).get("names") or {}
    return names.get(lang) or names.get("en") or ""


def geo_lookup(ip: str) -> dict:
    if not ip or _is_private(ip):
        return dict(_LOCAL_GEO)
    if not _geo_enabled():
        return dict(_EMPTY_GEO)
    cached = _geo_cache.get(ip)
    if cached is not None:
        return cached
    out = dict(_EMPTY_GEO)
    city = _reader("city")
    if city:
        try:
            r = city.get(ip) or {}
            cc = ((r.get("country") or {}).get("iso_code") or "").upper()
            out.update(cc=cc, flag=_cc_to_flag(cc),
                       country=_names(r.get("country"), "en"), country_ru=_names(r.get("country"), "ru"),
                       city=_names(r.get("city"), "en"), city_ru=_names(r.get("city"), "ru"))
        except Exception:
            pass
    asn = _reader("asn")
    if asn:
        try:
            r = asn.get(ip) or {}
            out["isp"] = r.get("autonomous_system_organization") or ""
            out["asn"] = r.get("autonomous_system_number") or ""
        except Exception:
            pass
    if len(_geo_cache) >= GEO_CACHE_MAX:
        _geo_cache.clear()
    _geo_cache[ip] = out
    return out


def geo_lookup_batch(ips: list) -> dict:
    return {ip: geo_lookup(ip) for ip in ips if ip}


def enrich_with_geo(items: list, ip_key: str = "ip") -> list:
    for item in items:
        ip = item.get(ip_key)
        if ip:
            item["geo"] = geo_lookup(ip)
    return items


def geo_status() -> dict:
    out = {"enabled": _geo_enabled(), "files": {}}
    for kind in _GEO_FILES:
        try:
            st = _geo_path(kind).stat()
            out["files"][kind] = {"size_mb": round(st.st_size / 1048576, 1), "updated": int(st.st_mtime)}
        except OSError:
            out["files"][kind] = None
    return out


def _months_back(n):
    d = _date.today().replace(day=1)
    out = []
    for _ in range(n):
        out.append(d.strftime("%Y-%m"))
        d = (d - _td(days=1)).replace(day=1)
    return out


def _download_one(kind) -> str:
    import urllib.request
    import config
    config.GEO_DIR.mkdir(parents=True, exist_ok=True)
    dest = _geo_path(kind)
    tmp_gz = dest.with_suffix(".mmdb.gz.part")
    tmp = dest.with_suffix(".mmdb.part")
    last_err = ""
    # The new month's file appears a few days into the month.
    for month in _months_back(2):
        url = _GEO_URL % (_GEO_FILES[kind], month)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "tt-panel"})
            with urllib.request.urlopen(req, timeout=120) as resp, open(tmp_gz, "wb") as f:
                _shutil.copyfileobj(resp, f, 1 << 20)
            with gzip.open(tmp_gz, "rb") as src, open(tmp, "wb") as dst:
                _shutil.copyfileobj(src, dst, 1 << 20)
            import maxminddb
            maxminddb.open_database(str(tmp), maxminddb.MODE_FILE).close()
            _os.replace(str(tmp), str(dest))
            logger.info("Geo database %s updated (%s)", dest.name, month)
            return ""
        except Exception as e:
            last_err = "%s: %s" % (month, e)
        finally:
            for p in (tmp_gz, tmp):
                try:
                    p.unlink()
                except OSError:
                    pass
    logger.warning("Geo database %s not updated: %s", dest.name, last_err)
    return last_err


def update_geo_db_if_stale(force=False):
    """Refresh missing or month-old databases. Safe to call often; runs once at a time."""
    if not _geo_enabled():
        return
    try:
        import maxminddb  # noqa: F401
    except ImportError:
        return
    if not _geo_update_lock.acquire(blocking=False):
        return
    try:
        for kind in _GEO_FILES:
            try:
                age = time.time() - _geo_path(kind).stat().st_mtime
            except OSError:
                age = None
            if force or age is None or age > GEO_REFRESH_DAYS * 86400:
                _download_one(kind)
    finally:
        _geo_update_lock.release()
