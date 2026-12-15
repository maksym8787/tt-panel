# TrustTunnel admin panel

A web panel for a [TrustTunnel](https://github.com/TrustTunnel/TrustTunnel) VPN
endpoint: users and their QR codes, live traffic and sessions, settings, logs.
It installs as an app on a phone or desktop (PWA). The UI is in English and Russian.

`tt-client-panel/` is a separate panel for a gateway that runs `trusttunnel_client`.

## How it is wired

The panel listens on loopback only. The endpoint's `[reverse_proxy]` forwards
`https://<domain>/<secret path>/` to it, so the panel needs no port of its own.
Any other path answers like a plain JSON API.

* The proxy forwards headers but not request bodies. The panel therefore sends
  its JSON payloads in `X-Tt-B*` headers (`routes/transport_routes.py`).
* The proxy hides the visitor's IP address. Login throttling does not rely on
  it (see *Sign-in* below).
* The panel lives behind the VPN, so it must never take the VPN down. Config
  files are checked before they are written. A restart that does not come up
  is rolled back to the last configuration that worked
  (`services/reload.py`). Stopping the VPN from the panel is refused.

## Install and update

```bash
bash install.sh <domain> [timezone]          # fresh server, Ubuntu 22.04+
/opt/trusttunnel-panel/deploy.sh             # update the panel from GitHub
/opt/trusttunnel-panel/deploy.sh <tag|sha>   # deploy a specific version
```

`deploy.sh` restarts only the panel; VPN connections continue. If the new
version does not answer within 30 seconds, the previous one is restored.
Dependencies are pinned in `requirements.txt`. The installed version is shown
at the bottom of the sidebar.

Useful `install.sh` variables: `TT_VERSION` (endpoint, default 1.3.1),
`TT_PANEL_PATH` (default: random), `TT_LOG_LEVEL` (default `info`), `LE_EMAIL`.

## Things worth knowing

* **Applying changes.** Users and most VPN settings only take effect when
  the endpoint restarts, and a restart drops every tunnel for a few seconds.
  Settings → *Applying changes* chooses between *immediately*, *manually* and
  *at night*. Certificates and the subscription reload on `SIGHUP` without
  dropping anything.
* **Logs.** The endpoint writes connection events only at debug level, which
  is ~80 000 lines an hour on a busy server. The default is `info`. Per-user
  traffic and "online now" use the endpoint's counters and work regardless.
  The detailed connection log is a switch in Settings.
* **Sign-in.** A browser that signed in before is "trusted" (90-day cookie) and
  is never throttled. Unknown browsers share a budget of 10 failed attempts a
  minute. Two-factor authentication (TOTP) is available in Settings → Security.
* **Several servers.** In Settings → Servers, list the other servers and give
  them all the same cluster key. Each server then watches the others: a server
  cannot report its own outage, but its neighbours alert by Telegram. With
  sync on, accounts are kept identical everywhere: the newest change wins, and
  deletions propagate. If most accounts vanish at once (a reinstall, a mistake),
  sync pauses instead of spreading the deletion.
* **Geolocation** comes from a local DB-IP Lite database, downloaded monthly.
  Client IPs are not sent anywhere.

## Recovery

| Problem | Fix, over SSH |
| --- | --- |
| Lost the authenticator | `python3 - <<<'import json;p="/opt/trusttunnel-panel/panel.json";d=json.load(open(p));d.pop("totp",None);json.dump(d,open(p,"w"),indent=2)'` then `systemctl restart tt-admin` |
| Forgot the admin password | remove `admin_password_hash` from `panel.json` the same way and set a new one in the panel right away: until then anyone who knows the path could set it |
| Sync paused | check the accounts, then Settings → Servers → *Resume sync* |
| VPN does not start | `journalctl -u trusttunnel -n 50`; the last working configs are in `/opt/trusttunnel/.last-good/` |
| Panel broken after an update | `/opt/trusttunnel-panel/deploy.sh <previous sha>` |

## Development

```bash
pip install -r requirements.txt pytest
python3 -m pytest -q tests
```
