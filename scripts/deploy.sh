#!/bin/bash
# Update the panel from GitHub. The VPN keeps running: only tt-admin restarts.
# If the new panel does not answer within 30 s, the previous version is put
# back. Usage: /opt/trusttunnel-panel/deploy.sh [git ref]
set -euo pipefail
umask 077

PANEL_DIR=/opt/trusttunnel-panel
REPO=https://github.com/maksym8787/tt-panel.git
REF="${1:-}"
WORK=$(mktemp -d)
PREV="$PANEL_DIR/.prev"
CODE="auth.py collector.py config.py database.py main.py network.py requirements.txt frontend routes services static"
trap 'rm -rf "$WORK"' EXIT

echo "Fetching ${REF:-latest}..."
if [ -n "$REF" ]; then
    git clone -q --depth 1 --branch "$REF" "$REPO" "$WORK/src"
else
    git clone -q --depth 1 "$REPO" "$WORK/src"
fi
SHA=$(git -C "$WORK/src" rev-parse --short HEAD)

# The panel answers on loopback under its secret path; read both from the unit.
ENVS=$(systemctl show tt-admin -p Environment --value)
PORT=$(echo "$ENVS" | tr ' ' '\n' | sed -n 's/^TT_PANEL_PORT=//p'); PORT=${PORT:-2053}
BASE=$(echo "$ENVS" | tr ' ' '\n' | sed -n 's/^TT_PANEL_PATH=//p')
health() { curl -s -o /dev/null -w '%{http_code}' --max-time 5 "http://127.0.0.1:${PORT}${BASE}/api/auth-status"; }

echo "Saving the running version for rollback..."
rm -rf "$PREV"; mkdir -p "$PREV"
for f in $CODE VERSION; do [ -e "$PANEL_DIR/$f" ] && cp -a "$PANEL_DIR/$f" "$PREV/"; done

echo "Installing dependencies..."
if [ -f "$WORK/src/requirements.txt" ]; then
    "$PANEL_DIR/venv/bin/pip" install -q --disable-pip-version-check -r "$WORK/src/requirements.txt"
fi

echo "Installing $SHA..."
for f in $CODE; do
    [ -e "$WORK/src/$f" ] || continue
    rm -rf "${PANEL_DIR:?}/$f"
    cp -a "$WORK/src/$f" "$PANEL_DIR/$f"
done
find "$PANEL_DIR" -name __pycache__ -type d -prune -exec rm -rf {} +
echo "$SHA $(date +%Y-%m-%d)" > "$PANEL_DIR/VERSION"
chmod 700 "$PANEL_DIR"; chmod 600 "$PANEL_DIR/panel.json" 2>/dev/null || true
systemctl restart tt-admin

for i in $(seq 1 30); do
    [ "$(health)" = "200" ] && { echo "Deployed $SHA at $(date)"; NEW="$WORK/src/scripts/deploy.sh"; [ -f "$NEW" ] && install -m 700 "$NEW" "$PANEL_DIR/deploy.sh"; exit 0; }
    sleep 1
done

echo "The new panel did not come up; rolling back." >&2
journalctl -u tt-admin -n 20 --no-pager >&2 || true
for f in $CODE VERSION; do
    [ -e "$PREV/$f" ] || continue
    rm -rf "${PANEL_DIR:?}/$f"; cp -a "$PREV/$f" "$PANEL_DIR/$f"
done
find "$PANEL_DIR" -name __pycache__ -type d -prune -exec rm -rf {} +
systemctl restart tt-admin
sleep 3
echo "Rolled back; panel answers HTTP $(health)." >&2
exit 1
