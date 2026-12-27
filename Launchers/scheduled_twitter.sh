#!/bin/zsh
# Scheduled Twitter campaign run (called by launchd via Terminal, daily 06:00 and 12:30).
# Usage: scheduled_twitter.sh [label]   e.g. 06:00 / 12:30 (shown in the log and the ntfy message).
# Each run continues from where the previous one stopped (campaign database).
# Posts one cycle of 10 InternSafar cascade-to-colleges tweets through the project's own Firefox (port 2830).
# Waits for any LinkedIn / Naukri run to finish first so only one automation runs at a time.
PROJECT="/Volumes/Seagate/Claudes/Twitter_Campaigns"
CAMPAIGN="internsafar_cascade_to_colleges"
MAX_TWEETS=10
RUN_LABEL="${1:-12:30}"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"

LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_twitter.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Twitter campaign" "/Volumes/Seagate/Claudes/Twitter_Campaigns/firefox_profile" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') scheduled Twitter run $RUN_LABEL ($MAX_TWEETS tweets, $CAMPAIGN)"

MAX_WAIT_MIN=120   # give up for the day after 2 hours of waiting
busy() {
  pgrep -f 'send_posters.py' >/dev/null && { echo "a WhatsApp send"; return 0; }   # 2026-12-25 user: WhatsApp never in conflict
  pgrep -f 'college_suite_karwaan.py|college_suite_event.py' >/dev/null && { echo "an Instagram event campaign"; return 0; }
  pgrep -f 'run_easy_apply_firefox.py' >/dev/null && { echo "LinkedIn daily job"; return 0; }
  pgrep -f 'run_double_prove_cycles.sh' >/dev/null && { echo "LinkedIn daily job"; return 0; }
  pgrep -f 'src/naukri_apply_jobs.py' >/dev/null && { echo "a Naukri run"; return 0; }
  pgrep -f 'run_other_states_campaign.py' >/dev/null && { echo "another Twitter run"; return 0; }
  return 1
}
# 2026-12-12 user: while the Karwaan Instagram campaign runs, scheduled jobs are not run (today only; nothing else changes).
pgrep -f 'college_suite_karwaan.py|Run_Karwaan_Jaipur_Campaign|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run today: Instagram event campaign running (user request)"; exit 0; }
waited=0
while what="$(busy)"; do
  if [ "$waited" -ge "$MAX_WAIT_MIN" ]; then
    echo "SKIPPED: $what still running after ${MAX_WAIT_MIN} min."
    python3 -c "import sys; sys.path.insert(0, '/Volumes/Seagate/Claudes/Twitter_Campaigns/shared'); from ntfy_notifier import notify_error; notify_error('Twitter Campaign (scheduled $RUN_LABEL)', 'SKIPPED today: $what still running after ${MAX_WAIT_MIN} min')"
    exit 1
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60
  waited=$((waited + 1))
done
[ "$waited" -gt 0 ] && echo "$(date '+%H:%M') other job finished after ${waited} min; starting."

ntfy_send() {  # $1 = done|error, $2 = message  (topic Internsafar_Progress, shared/ntfy_notifier.py)
  python3 - "$1" "$2" "$RUN_LABEL" <<'PY'
import sys
sys.path.insert(0, "/Volumes/Seagate/Claudes/Twitter_Campaigns/shared")
from ntfy_notifier import notify_done, notify_error
kind, msg, label = sys.argv[1], sys.argv[2], sys.argv[3]
(notify_done if kind == "done" else notify_error)(f"Twitter Campaign (scheduled {label})", msg)
PY
}

cd "$PROJECT/Python_Scripts" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
DB="$PROJECT/Database/campaigns.db"
posted_before="$(sqlite3 "$DB" "select count(*) from post_history where success=1" 2>/dev/null || echo 0)"
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 50   # 2026-12-26 user: every process has a hard stop
caffeinate -dims python3 -u run_other_states_campaign.py --campaign "$CAMPAIGN" --max "$MAX_TWEETS"
rc_run=$?
# 2026-12-16 user: the browser is closed when the job is over (backup if the runner was killed)
pkill -f -- "-profile $PROJECT/firefox_profile" 2>/dev/null
pkill -f "geckodriver.*--marionette-port 2830" 2>/dev/null
(exit $rc_run)
rc=$?
posted_after="$(sqlite3 "$DB" "select count(*) from post_history where success=1" 2>/dev/null || echo 0)"
posted=$((posted_after - posted_before))
failed="$(sqlite3 "$DB" "select count(*) from post_history where success=0 and attempted_at >= datetime('now','localtime','-3 hours')" 2>/dev/null || echo '?')"
pending="$(sqlite3 "$DB" "select count(*) from campaign_targets where campaign_id='$CAMPAIGN' and status='pending'" 2>/dev/null || echo '?')"
echo "$(date '+%Y-%m-%d %H:%M:%S') Twitter run finished, exit code $rc | posted $posted/$MAX_TWEETS | failed attempts $failed | pending handles $pending"

# Final confirmation on the phone (ntfy). Success only if exit code 0 AND every planned tweet posted.
if [ "$rc" -eq 0 ] && [ "$posted" -ge "$MAX_TWEETS" ]; then
  :   # 2026-12-16: the runner sends the one result message ("N posted, N failed"); nothing here
else
  :   # result message comes from the runner
fi
exit "$rc"
