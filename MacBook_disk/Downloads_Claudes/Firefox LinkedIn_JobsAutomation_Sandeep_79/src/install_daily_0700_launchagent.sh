#!/bin/zsh
# Install / reload the durable LaunchAgent for daily Easy Apply at 07:00 local (IST).
# Does not start an Easy Apply run; only installs and loads the schedule.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="com.sandeep.linkedin.easyapply.daily0700"
SRC="$ROOT/launchd/${LABEL}.plist"
DEST="$HOME/Library/LaunchAgents/${LABEL}.plist"
UID_NUM="$(id -u)"
DOMAIN="gui/${UID_NUM}"

if [[ ! -f "$SRC" ]]; then
  echo "ERROR: missing plist template: $SRC" >&2
  exit 1
fi

mkdir -p "$HOME/Library/LaunchAgents" "$ROOT/logs"
cp "$SRC" "$DEST"
chmod 644 "$DEST"

# Prefer modern bootstrap API (macOS 15+); fall back to load/unload.
if launchctl print "${DOMAIN}/${LABEL}" >/dev/null 2>&1; then
  launchctl bootout "${DOMAIN}/${LABEL}" 2>/dev/null || true
fi
# Also clear legacy load state if present.
launchctl unload "$DEST" 2>/dev/null || true

if launchctl bootstrap "$DOMAIN" "$DEST" 2>/dev/null; then
  echo "LOADED via launchctl bootstrap ${DOMAIN} ${DEST}"
elif launchctl load -w "$DEST" 2>/dev/null; then
  echo "LOADED via launchctl load -w ${DEST}"
else
  echo "ERROR: failed to load LaunchAgent ${LABEL}" >&2
  exit 1
fi

echo "---"
echo "plist: $DEST"
echo "label: $LABEL"
echo "StartCalendarInterval: Hour=7 Minute=0 (local TZ; Mac is Asia/Kolkata)"
echo "command: /bin/zsh $ROOT/src/run_double_prove_cycles.sh"
echo "---"
launchctl print "${DOMAIN}/${LABEL}" 2>/dev/null | sed -n '1,40p' || launchctl list | grep -i linkedin || true
echo "---"
echo "Disable / unload:"
echo "  launchctl bootout ${DOMAIN}/${LABEL}"
echo "  # or: launchctl unload ~/Library/LaunchAgents/${LABEL}.plist"
echo "  rm -f ~/Library/LaunchAgents/${LABEL}.plist"
