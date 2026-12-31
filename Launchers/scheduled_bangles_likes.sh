#!/bin/zsh
# @bangles65 likes up to 3 X posts a day about builders / founders / investors / funding / grants (user 2026-12-26).
# Night run (launchd com.sandeep.twitter.bangleslikes.daily2310). Same campaign Firefox (port 2830) as the MP replies.
# Waits for the other @bangles65 jobs; hard stop 25 min. Telegram: one status line (likes count).
PROJECT="/Volumes/Seagate/Claudes/Twitter_Campaigns"
END_BY="${2:-}"   # 2026-12-28 user: own time window - never runs past this HH:MM
RUN_LABEL="${1:-23:10}"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_bangles_likes.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "X likes (@bangles65)" "/Volumes/Seagate/Claudes/Twitter_Campaigns/firefox_profile" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') X likes @bangles65 run $RUN_LABEL (max 6 likes, 3 replies)"
busy() {
  pgrep -f 'send_posters.py' >/dev/null && { echo "a WhatsApp send"; return 0; }   # 2026-12-25 user: WhatsApp never in conflict
  pgrep -f 'college_suite_karwaan.py|college_suite_event.py' >/dev/null && { echo "an Instagram event campaign"; return 0; }
  pgrep -f 'run_easy_apply_firefox.py|run_double_prove_cycles.sh' >/dev/null && { echo "LinkedIn daily job"; return 0; }
  pgrep -f 'src/naukri_apply_jobs.py' >/dev/null && { echo "a Naukri run"; return 0; }
  pgrep -f 'run_other_states_campaign.py|reply_to_mps.py|delete_tweets_once.py|like_founders.py' >/dev/null && { echo "another Twitter run"; return 0; }
  return 1
}
waited=0
source /Volumes/Seagate/Launchers/hard_stop.sh
while what="$(busy)"; do
  if [ -n "$END_BY" ] && [ "$(minutes_until $END_BY)" -lt 12 ]; then
    echo "SKIPPED: $what still running and less than 12 min left before $END_BY (window end)."; exit 0
  fi
  if [ "$waited" -ge 120 ]; then
    echo "SKIPPED: $what still running after 120 min."
    python3 -c "import sys; sys.path.insert(0, '/Volumes/Seagate/Claudes/shared'); from ntfy_gate import _telegram; _telegram('X likes (@bangles65): FAILED', 'The $RUN_LABEL run did not start: $what was still running after 2 hours.')"
    exit 1
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60; waited=$((waited + 1))
done
cd "$PROJECT/Python_Scripts" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
HS=25   # 2026-12-30: 6 likes + 3 replies take about 17-20 min; never past the window end (14:37)
if [ -n "$END_BY" ]; then left=$(minutes_until $END_BY); [ "$left" -lt 12 ] && { echo "SKIPPED: less than 12 min left before $END_BY."; exit 0; }; [ "$left" -lt "$HS" ] && HS=$left; fi
echo "$(date '+%H:%M') hard stop in $HS min${END_BY:+ (window ends $END_BY)}"
hard_stop_watchdog "$HS"
caffeinate -i python3 -u like_founders.py --max 6 --max-replies 3 < /dev/null   # 2026-12-30 user: 6 likes, replies stay 3
rc=$?
pkill -f -- "-profile $PROJECT/firefox_profile" 2>/dev/null          # browser closed when the job is over
pkill -f "geckodriver.*--marionette-port 2830" 2>/dev/null
echo "$(date '+%Y-%m-%d %H:%M:%S') X likes run finished, exit $rc"
exit $rc
