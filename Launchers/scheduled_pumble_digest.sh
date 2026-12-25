#!/bin/zsh
# Pumble team digest, daily 05:45 (user 2026-12-22: "evening after 6 pm or early morning").
#   Project /Volumes/Seagate/Claudes/PumbleDigest: run_digest.py --team (one report per developer from team.json),
#   DeepSeek summaries + action items. Then the report folder is zipped and sent on Telegram (--telegram).
#   API only (no browser): Pumble reads 6-15 s apart, DeepSeek one request at a time.
DAYS=14             # look-back window in days - change it HERE
HARD_STOP_MIN=90
PROJECT="/Volumes/Seagate/Claudes/PumbleDigest"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_pumble_digest.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Pumble digest" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') Pumble team digest (last $DAYS days, hard stop $HARD_STOP_MIN min)"
fail_tg() {
  python3 - "$1" <<'PY' || echo "Telegram not sent"
import sys; sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
from ntfy_gate import _telegram
_telegram("❗ IMPORTANT\nPumble digest: FAILED", sys.argv[1] + "\nACTION - see /Volumes/Seagate/Launchers/logs/scheduled_pumble_digest.log")
PY
}
if pgrep -f "run_digest.py" >/dev/null; then echo "SKIPPED: a Pumble digest is already running"; exit 1; fi
cd "$PROJECT" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; fail_tg "Project folder not found (Seagate connected?)."; exit 1; }
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog "$HARD_STOP_MIN"
caffeinate -i python3 -u run_digest.py --team --days "$DAYS" --telegram < /dev/null
rc=$?
if [ "$rc" -ne 0 ]; then
  fail_tg "The team digest ended with exit $rc (hard stop after $HARD_STOP_MIN min, or an error above). No zip was sent."
fi
echo "$(date '+%Y-%m-%d %H:%M:%S') Pumble team digest finished, exit $rc"
exit "$rc"
