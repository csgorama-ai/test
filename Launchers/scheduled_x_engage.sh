#!/bin/zsh
# @AppKiAawaz on x.com: engagement only - read timeline, open profiles, likes + 1 follow per cycle (user 2026-12-23).
# Same 22:15 slot as the paused complaint tweets. Project /Volumes/Seagate/Claudes/Twitter_AppKiAawaz_Engage.
CYCLES=3            # cycles per run - change HERE
LIKES=3             # likes per cycle
FOLLOWS=1           # follows per cycle
HARD_STOP_MIN=45   # 2026-12-25 user: fits between two WhatsApp cycles (was 60)
PROJECT="/Volumes/Seagate/Claudes/Twitter_AppKiAawaz_Engage"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_x_engage.log" 2>&1
source /Volumes/Seagate/Launchers/preflight.sh
preflight "X engagement (@AppKiAawaz)" "$HOME/Downloads/Claudes/Twitter_AppKiAawaz/firefox_profile"   # 2026-12-30: Firefox (was Edge) || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') X engagement @AppKiAawaz ($CYCLES cycles x $LIKES likes + $FOLLOWS follow)"
if pgrep -f 'run_other_states_campaign.py|post_msedcl_complaint.py|reply_to_mps.py|engage_x.py' >/dev/null; then
  echo "SKIPPED: another x.com run is going (one X activity at a time)"; exit 0
fi
cd "$PROJECT" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog "$HARD_STOP_MIN"
caffeinate -i python3 -u engage_x.py --cycles "$CYCLES" --likes "$LIKES" --follows "$FOLLOWS" < /dev/null
rc=$?
pkill -f -- "-profile $HOME/Downloads/Claudes/Twitter_AppKiAawaz/firefox_profile" 2>/dev/null; pkill -f "geckodriver.*--marionette-port 2833" 2>/dev/null
echo "$(date '+%Y-%m-%d %H:%M:%S') X engagement finished, exit $rc"
exit "$rc"
