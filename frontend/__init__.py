from frontend.styles import CSS
from frontend.translations import TRANSLATIONS_JS
from frontend.translations2 import TRANSLATIONS2_JS
from frontend.icons_js import ICONS_JS
from frontend.core_js import PREAMBLE_JS, CORE_JS
from frontend.actions_js import ACTIONS_JS
from frontend.dashboard_js import DASHBOARD_JS
from frontend.monitor_js import MONITOR_JS
from frontend.users_js import USERS_JS
from frontend.settings_js import SETTINGS_JS
from frontend.init_js import INIT_JS
import json

# JS and CSS are served as separate files (/app.js, /app.css) rather than inlined,
# so the Content-Security-Policy can forbid 'unsafe-inline'.
_APP_BODY = (
    PREAMBLE_JS + TRANSLATIONS_JS + TRANSLATIONS2_JS + ICONS_JS + CORE_JS + ACTIONS_JS
    + DASHBOARD_JS + MONITOR_JS + USERS_JS + SETTINGS_JS + INIT_JS
)

APP_CSS = CSS

# Everything outside the panel's prefix answers like an ordinary JSON backend:
# a terse service banner on the root, a health endpoint, and 404/405 elsewhere.
# That is duller to a scanner than any HTML page and invites no exploration. It
# names no real company or product and asserts nothing about anyone. Drop a
# decoy.json or decoy.html next to panel.json to replace it.
DECOY_ROOT = {"service": "api", "status": "ok", "version": "1"}
DECOY_HEALTH = {"status": "healthy"}
DECOY_NOT_FOUND = {"error": "not_found", "message": "The requested resource does not exist."}
DECOY_METHOD = {"error": "method_not_allowed"}
# Paths that answer 200 instead of 404, as a real service would.
DECOY_OK_PATHS = {"/", "/health", "/healthz", "/status", "/ping"}


def app_js(base: str = "") -> str:
    """The bundle, told where it is mounted so every URL it builds is prefixed."""
    return "var BASE=%s;\n%s" % (_js_string(base), _APP_BODY)


def _js_string(value: str) -> str:
    return '"%s"' % value.replace("\\", "\\\\").replace('"', '\\"')


def frontend_html(base: str = "", build: str = "") -> str:
    b = base or ""
    v = "?v=" + build if build else ""
    return (
        '<!DOCTYPE html>\n'
        '<html lang="en">\n'
        '<head>\n'
        '<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
        '<title>TrustTunnel Admin</title>\n'
        '<meta name="robots" content="noindex,nofollow">\n'
        '<meta name="color-scheme" content="dark light">\n'
        '<meta name="theme-color" content="#0b0f17" media="(prefers-color-scheme: dark)">\n'
        '<meta name="theme-color" content="#f6f7fb" media="(prefers-color-scheme: light)">\n'
        '<meta name="mobile-web-app-capable" content="yes">\n'
        '<meta name="apple-mobile-web-app-capable" content="yes">\n'
        '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">\n'
        '<meta name="apple-mobile-web-app-title" content="TrustTunnel">\n'
        f'<link rel="manifest" href="{b}/manifest.webmanifest">\n'
        f'<link rel="icon" type="image/png" sizes="64x64" href="{b}/static/favicon.png{v}">\n'
        f'<link rel="icon" type="image/png" sizes="32x32" href="{b}/static/icon-32.png{v}">\n'
        f'<link rel="apple-touch-icon" href="{b}/static/apple-touch-icon.png{v}">\n'
        f'<link rel="stylesheet" href="{b}/app.css{v}">\n'
        f'<script src="{b}/static/qrcode.min.js{v}" defer></script>\n'
        f'<script src="{b}/static/chart.umd.min.js{v}" defer></script>\n'
        f'<script src="{b}/app.js{v}" defer></script>\n'
        '</head>\n'
        '<body>\n'
        '<div id="root"></div>\n'
        '<div id="toast-host" aria-live="polite" aria-atomic="true"></div>\n'
        '</body>\n'
        '</html>'
    )


def service_worker_js(base: str, build: str, static_names) -> str:
    """Offline shell for the installed app.

    The API is never cached: it is network-only, and a request that cannot
    reach the server fails visibly instead of showing stale numbers. Pages are
    network-first (a deploy shows at once); versioned assets are cache-first.
    """
    shell = [base + "/", base + "/app.js?v=" + build, base + "/app.css?v=" + build]
    shell += ["%s/static/%s?v=%s" % (base, n, build) for n in static_names
              if n.endswith((".js", ".png")) and n not in ("logo-original.png", "text-original.png")]
    return (
        "const CACHE='tt-%s';\n" % build
        + "const BASE=%s;\n" % _js_string(base)
        + "const SHELL=%s;\n" % json.dumps(shell)
        + r"""
self.addEventListener('install',e=>{
  e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL)).then(()=>self.skipWaiting()));
});
self.addEventListener('activate',e=>{
  e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith('tt-')&&k!==CACHE).map(k=>caches.delete(k))))
    .then(()=>self.clients.claim()));
});
self.addEventListener('fetch',e=>{
  const req=e.request;
  if(req.method!=='GET')return;
  const url=new URL(req.url);
  if(url.origin!==location.origin||!url.pathname.startsWith(BASE+'/'))return;
  if(url.pathname.startsWith(BASE+'/api/'))return;
  if(req.mode==='navigate'){
    e.respondWith(fetch(req).then(r=>{
      const copy=r.clone();caches.open(CACHE).then(c=>c.put(BASE+'/',copy));return r;
    }).catch(()=>caches.match(BASE+'/')));
    return;
  }
  if(url.searchParams.has('v')){
    e.respondWith(caches.match(req).then(hit=>hit||fetch(req).then(r=>{
      if(r.ok){const copy=r.clone();caches.open(CACHE).then(c=>c.put(req,copy))}return r;
    })));
  }
});
"""
    )


# Backwards-compatible module-level values for a panel served at the root.
APP_JS = app_js("")
FRONTEND_HTML = frontend_html("")
