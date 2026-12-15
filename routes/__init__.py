import gzip
import hashlib
import json
import mimetypes
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse

import config
from frontend import (
    frontend_html, app_js, APP_CSS, service_worker_js,
    DECOY_ROOT, DECOY_HEALTH, DECOY_NOT_FOUND, DECOY_METHOD, DECOY_OK_PATHS,
)

app = FastAPI(title="TrustTunnel Admin", docs_url=None, redoc_url=None)

_static_dir = Path(__file__).parent.parent / "static"


class _Asset:
    """A file served from memory, with a gzip copy when that is worth it."""
    __slots__ = ("body", "gz", "media")

    def __init__(self, body: bytes, media: str):
        self.body = body
        self.media = media
        squeezed = gzip.compress(body, 9, mtime=0) if media.split(";")[0] in _COMPRESSIBLE else b""
        self.gz = squeezed if squeezed and len(squeezed) < len(body) * 0.9 else None


_COMPRESSIBLE = {"application/javascript", "text/css", "image/svg+xml", "application/json",
                 "application/manifest+json", "text/html"}


def _load_static():
    out = {}
    if not _static_dir.is_dir():
        return out
    for f in sorted(_static_dir.iterdir()):
        if f.is_file() and not f.name.startswith("."):
            media = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            if media in ("application/javascript", "text/javascript"):
                media = "application/javascript; charset=utf-8"
            out[f.name] = _Asset(f.read_bytes(), media)
    return out


_STATIC = _load_static()

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
BASE = config.PANEL_BASE_PATH

# Operators can drop decoy.json or decoy.html next to panel.json; both are
# re-read when the file changes, so editing one needs no restart.
_DECOY_JSON = config.PANEL_DIR / "decoy.json"
_DECOY_HTML = config.PANEL_DIR / "decoy.html"
_decoy_cache = {"key": None, "body": None, "kind": None}


def _custom_decoy():
    """Returns (kind, body) for an operator-supplied page, or None."""
    for path, kind in ((_DECOY_JSON, "json"), (_DECOY_HTML, "html")):
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        key = (str(path), mtime)
        if _decoy_cache["key"] != key:
            try:
                _decoy_cache.update(key=key, body=path.read_text(), kind=kind)
            except OSError:
                continue
        return _decoy_cache["kind"], _decoy_cache["body"]
    return None


def _decoy_response(request: Request) -> Response:
    """Answer like a plain JSON API: 200 on a few known paths, 404 elsewhere."""
    custom = _custom_decoy()
    if custom:
        kind, body = custom
        media = "application/json" if kind == "json" else "text/html; charset=utf-8"
        return Response(content=body, media_type=media, headers={"Cache-Control": "no-store"})

    headers = {"Cache-Control": "no-store"}
    if request.method not in ("GET", "HEAD"):
        return JSONResponse(DECOY_METHOD, status_code=405, headers=headers)
    path = request.url.path.rstrip("/") or "/"
    if path in DECOY_OK_PATHS:
        payload = DECOY_HEALTH if path != "/" else DECOY_ROOT
        return JSONResponse(payload, headers=headers)
    return JSONResponse(DECOY_NOT_FOUND, status_code=404, headers=headers)


@app.middleware("http")
async def base_path_gate(request: Request, call_next):
    """Serve the panel only under PANEL_BASE_PATH; decoy API everywhere else.

    The endpoint's reverse proxy does not strip the prefix, so we strip it here
    and let the normal routes match unchanged.
    """
    if not BASE:
        return await call_next(request)
    path = request.url.path
    if path == BASE or path.startswith(BASE + "/"):
        stripped = path[len(BASE):] or "/"
        request.scope["path"] = stripped
        request.scope["raw_path"] = stripped.encode("utf-8")
        return await call_next(request)
    return _decoy_response(request)


@app.middleware("http")
async def csrf_guard(request: Request, call_next):
    """Reject cross-site state-changing requests.

    Session auth is cookie-based, so SameSite is the first line of defence; this
    is the second. Requests carrying neither header (curl, scripts) are allowed —
    browsers always send at least one of them on cross-origin requests.
    """
    if request.method not in _SAFE_METHODS:
        site = request.headers.get("sec-fetch-site")
        if site is not None:
            if site not in ("same-origin", "none"):
                return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
        else:
            origin = request.headers.get("origin")
            if origin:
                host = request.headers.get("host", "")
                if urlsplit(origin).netloc != host:
                    return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
    return await call_next(request)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
    # Outermost middleware: it still sees the path with the panel's prefix.
    path = request.url.path
    if path.startswith("/api/") or (BASE and path.startswith(BASE + "/api/")):
        # API answers carry passwords and session data: never cache them.
        response.headers.setdefault("Cache-Control", "no-store")
    if config._ssl_configured or config.BEHIND_PROXY:
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self'; "
        "font-src 'self'; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "manifest-src 'self'; "
        "worker-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'none'; "
        "form-action 'none'; "
        "object-src 'none'"
    )
    return response


_APP_JS_BYTES = app_js(BASE).encode("utf-8")
_APP_CSS_BYTES = APP_CSS.encode("utf-8")
# One id for this exact set of files. Every asset URL carries it, so browsers
# may cache them forever and still pick up a deploy at once.
BUILD = hashlib.sha256(
    _APP_JS_BYTES + _APP_CSS_BYTES + b"".join(a.body for a in _STATIC.values())
).hexdigest()[:12]

_ASSETS = {
    "/app.js": _Asset(_APP_JS_BYTES, "application/javascript; charset=utf-8"),
    "/app.css": _Asset(_APP_CSS_BYTES, "text/css; charset=utf-8"),
}
_INDEX_HTML = frontend_html(BASE, BUILD)


def _serve(asset: _Asset, request: Request, versioned: bool = True) -> Response:
    headers = {"Vary": "Accept-Encoding"}
    if versioned and request.query_params.get("v") == BUILD:
        headers["Cache-Control"] = "public, max-age=31536000, immutable"
    else:
        headers["Cache-Control"] = "no-cache"
    body = asset.body
    if asset.gz is not None and "gzip" in request.headers.get("accept-encoding", ""):
        body = asset.gz
        headers["Content-Encoding"] = "gzip"
    return Response(content=body, media_type=asset.media, headers=headers)


@app.get("/", response_class=HTMLResponse)
async def index():
    return HTMLResponse(_INDEX_HTML, headers={"Cache-Control": "no-cache"})


@app.get("/app.js")
async def serve_app_js(request: Request):
    # Served as a file (rather than inlined) so the CSP can drop 'unsafe-inline'.
    return _serve(_ASSETS["/app.js"], request)


@app.get("/app.css")
async def app_css(request: Request):
    return _serve(_ASSETS["/app.css"], request)


@app.get("/static/{name}")
async def static_file(name: str, request: Request):
    asset = _STATIC.get(name)
    if asset is None:
        return JSONResponse(DECOY_NOT_FOUND, status_code=404)
    return _serve(asset, request)


@app.get("/favicon.ico")
async def favicon(request: Request):
    asset = _STATIC.get("favicon.png")
    return _serve(asset, request, versioned=False) if asset else Response(status_code=204)


def _manifest() -> bytes:
    from services.credentials import get_domain
    domain = get_domain()
    short = domain.split(".")[0] if domain and domain != "unknown" else "TrustTunnel"
    b = BASE
    icon = lambda n, size, purpose: {"src": "%s/static/%s?v=%s" % (b, n, BUILD), "sizes": size,
                                     "type": "image/png", "purpose": purpose}
    return json.dumps({
        "id": b + "/",
        "name": "TrustTunnel · %s" % domain,
        "short_name": "TT %s" % short,
        "description": "TrustTunnel VPN server administration",
        "start_url": b + "/",
        "scope": b + "/",
        "display": "standalone",
        "display_override": ["window-controls-overlay", "standalone"],
        "orientation": "any",
        "background_color": "#0b0f17",
        "theme_color": "#0b0f17",
        "icons": [icon("icon-192.png", "192x192", "any"), icon("icon-512.png", "512x512", "any"),
                  icon("icon-maskable-512.png", "512x512", "maskable")],
    }, ensure_ascii=False).encode("utf-8")


@app.get("/manifest.webmanifest")
async def manifest(request: Request):
    return _serve(_Asset(_manifest(), "application/manifest+json"), request, versioned=False)


@app.get("/sw.js")
async def service_worker(request: Request):
    # Always revalidated: a new build must replace the worker promptly.
    asset = _Asset(service_worker_js(BASE, BUILD, sorted(_STATIC)).encode("utf-8"),
                   "application/javascript; charset=utf-8")
    return _serve(asset, request, versioned=False)


import routes.transport_routes  # noqa: E402, F401
import routes.auth_routes  # noqa: E402, F401
import routes.user_routes  # noqa: E402, F401
import routes.monitoring_routes  # noqa: E402, F401
import routes.system_routes  # noqa: E402, F401
import routes.cluster_routes  # noqa: E402, F401
