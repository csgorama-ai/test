#!/bin/zsh
# InternSafar replies under MPs' recent tweets (user 2026-12-18, task 39) - in the paused InternSafar tweet slots
# 06:00 and 13:50 (launchd com.sandeep.twitter.mpreplies.daily0600 / .daily1230), 1 reply each, ALTERNATE days (2026-12-26).
# @bangles65 in the campaign Firefox (port 2830). No Telegram unless the run FAILS (reply_to_mps.py sends it).
# Waits for the same jobs as scheduled_twitter.sh (one automation on that Firefox at a time), max 120 min.
PROJECT="/Volumes/Seagate/Claudes/Twitter_Campaigns"
END_BY="${2:-}"   # 2026-12-28 user: own time window - never runs past this HH:MM
RUN_LABEL="${1:-12:30}"
# 2026-12-30 (user): a job postponed by the Campus Script (campus_reschedule.py) - the same delay on the end time.
SHIFT_MIN=0; SHIFT_DAY=""
if [ -f /Volumes/Seagate/Launchers/shift_next_run.txt ]; then
  read -r _sm _sd _se < /Volumes/Seagate/Launchers/shift_next_run.txt
  if [ -n "$_se" ] && [ $(( $(date +%s) - _se )) -le 180 ]; then SHIFT_MIN=$_sm; SHIFT_DAY=$_sd; rm -f /Volumes/Seagate/Launchers/shift_next_run.txt; fi
fi
shift_hhmm() { [ "$SHIFT_MIN" -gt 0 ] && [ -n "$1" ] && date -j -v+"${SHIFT_MIN}"M -f "%H:%M" "$1" "+%H:%M" || echo "$1"; }
[ "$SHIFT_MIN" -gt 0 ] && { END_BY="$(shift_hhmm "$END_BY")"; echo "$(date '+%H:%M') postponed by the Campus Script: +$SHIFT_MIN min, window ends $END_BY"; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_mp_replies.log" 2>&1
# 2026-12-26 (user): MP replies on ALTERNATE days only (1 reply per run). Runs on the days with the parity of
# 27 Dec 2026 (27, 29, 31 Dec ...); on the other days both runs (06:00, 13:50) exit here at once.
day_no=$(( $(date -j -f "%Y-%m-%d %H:%M:%S" "${SHIFT_DAY:-$(date '+%Y-%m-%d')} 12:00:00" +%s) / 86400 ))   # postponed past midnight: the day it was due
ref_no=$(( $(date -j -f "%Y-%m-%d %H:%M:%S" "2026-12-27 12:00:00" +%s) / 86400 ))
if [ $(( (day_no - ref_no) % 2 )) -ne 0 ]; then
  echo "$(date '+%Y-%m-%d %H:%M') MP replies $RUN_LABEL: not run - alternate days only (next run tomorrow)"; exit 0
fi
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Twitter MP replies" "/Volumes/Seagate/Claudes/Twitter_Campaigns/firefox_profile" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') MP replies run $RUN_LABEL (1)"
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
  if [ -n "$END_BY" ] && [ "$(minutes_until $END_BY)" -lt 8 ]; then
    echo "SKIPPED: $what still running and less than 8 min left before $END_BY (window end)."; exit 0
  fi
  if [ "$waited" -ge 120 ]; then
    echo "SKIPPED: $what still running after 120 min."
    python3 -c "import sys; sys.path.insert(0, '/Volumes/Seagate/Claudes/shared'); from ntfy_gate import _telegram; _telegram('MP replies (@bangles65): FAILED', 'The $RUN_LABEL run did not start: $what was still running after 2 hours.')"
    exit 1
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60; waited=$((waited + 1))
done
cd "$PROJECT/Python_Scripts" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
HS=20   # 2026-12-28: 20 min, never past the window end
if [ -n "$END_BY" ]; then left=$(minutes_until $END_BY); [ "$left" -lt 8 ] && { echo "SKIPPED: less than 8 min left before $END_BY."; exit 0; }; [ "$left" -lt "$HS" ] && HS=$left; fi
echo "$(date '+%H:%M') hard stop in $HS min${END_BY:+ (window ends $END_BY)}"
hard_stop_watchdog "$HS"
caffeinate -dims python3 -u reply_to_mps.py --max 1   # 2026-12-25 user: ONE reply per run after the X suspension (was 5)
rc=$?
pkill -f -- "-profile $PROJECT/firefox_profile" 2>/dev/null          # browser closed when the job is over
pkill -f "geckodriver.*--marionette-port 2830" 2>/dev/null
echo "$(date '+%Y-%m-%d %H:%M:%S') MP replies run finished, exit $rc"
exit $rc
