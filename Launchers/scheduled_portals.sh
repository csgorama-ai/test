#!/bin/zsh
# Job portals (apply inside the portal, like LinkedIn / Naukri) - daily run, launchd 12:30.
#   ATS/JobPortals/apply_portal.py, one portal after another, 20 min hard stop in total (user 2026-12-10:
#   short runs first, to be increased after 2-3 days). Portals and minutes: PORTALS below.
#   Only portals that passed their tests are listed (2026-12-11: NaukriGulf, Hiredly, Bayt). Parked portals
#   (captcha / block on first visit) are not run - see ATS/JobPortals/config/portals.json "parked".
# Human speed (Claudes/AGENTS.md section 3) is built into the Python script (ATS/shared/human.py).
# Waits for any other automation still running (one automation at a time).
# ntfy (topic sandeep-macbook-claudes): start, one message per portal, finish.
PROJECT="/Volumes/Seagate/Claudes/ATS"
TOTAL_MINUTES="${1:-30}"
PORTALS=("naukrigulf:10" "bayt:8" "hiredly:8")   # 2026-12-14: 30 min total; Bayt moved up (it never got a turn: "no time left for bayt")
# was: ("naukrigulf:9" "hiredly:6" "bayt:5") with 20 min     # key:minutes (2026-12-11: Bayt profile completed, screened-out jobs skipped)
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_portals.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Job portals run" "/Volumes/Seagate/Claudes/ATS/JobPortals/profiles"/*(N/) || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') job portals (${TOTAL_MINUTES} min hard stop): ${PORTALS[*]}"
ntfy() {  # $1 = title, $2 = message, $3 = tags
  ( cd "$PROJECT" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )   # subshell: must not change the caller's folder
}
MAX_WAIT_MIN=60
busy() {
  pgrep -f 'scheduled_instagram.sh|college_suite' >/dev/null && { echo "the Instagram run"; return 0; }
  pgrep -f 'run_easy_apply_firefox.py|run_double_prove_cycles.sh' >/dev/null && { echo "LinkedIn daily job"; return 0; }
  pgrep -f 'src/naukri_apply_jobs.py' >/dev/null && { echo "a Naukri run"; return 0; }
  pgrep -f 'run_full_pipeline.py|apply_workday_jobs.py|pull_new_jobs.py' >/dev/null && { echo "the Workday run"; return 0; }
  pgrep -f 'apply_adp_job.py|followup_incomplete.py|pull_adp_jobs.py' >/dev/null && { echo "an ADP run"; return 0; }
  pgrep -f 'apply_breezy_job.py|pull_breezy_jobs.py|verify_breezy_applications.py' >/dev/null && { echo "a Breezy run"; return 0; }
  pgrep -f 'apply_portal.py' >/dev/null && { echo "another job-portal run"; return 0; }
  return 1
}
# 2026-12-12 user: while the Karwaan Instagram campaign runs, scheduled jobs are not run (today only; nothing else changes).
pgrep -f 'college_suite_karwaan.py|Run_Karwaan_Jaipur_Campaign|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run today: Instagram event campaign running (user request)"; exit 0; }
waited=0
while what="$(busy)"; do
  if [ "$waited" -ge "$MAX_WAIT_MIN" ]; then
    echo "SKIPPED: $what still running after ${MAX_WAIT_MIN} min."
    ntfy "Job portals SKIPPED" "Another job ($what) was still running after ${MAX_WAIT_MIN} min." warning
    exit 1
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60
  waited=$((waited + 1))
done
[ "$waited" -gt 0 ] && echo "$(date '+%H:%M') other job finished after ${waited} min; starting."
cd "$PROJECT/JobPortals" || { echo "ERROR: $PROJECT/JobPortals not found (Seagate connected?)"; exit 1; }
count_applied() { grep -c '"status": "applied"' data/apply_results.jsonl 2>/dev/null || echo 0; }
RUN_START="$(date +%Y-%m-%dT%H:%M:%S)"   # 2026-12-18: counts for the Telegram are taken from here
before="$(count_applied)"
deadline=$(( $(date +%s) + TOTAL_MINUTES * 60 ))
ntfy "Job portals started" "${PORTALS[*]} - ${TOTAL_MINUTES} min hard stop." rocket
for entry in "${PORTALS[@]}"; do
  key="${entry%%:*}"; mins="${entry##*:}"
  left=$(( (deadline - $(date +%s)) / 60 ))
  [ "$left" -lt 3 ] && { echo "$(date '+%H:%M') no time left for $key"; break; }
  [ "$mins" -gt "$left" ] && mins="$left"
  echo "$(date '+%H:%M:%S') START $key (${mins} min)"
  caffeinate -i python3 -u apply_portal.py "$key" --live --minutes "$mins" < /dev/null &
  pid=$!
  while kill -0 $pid 2>/dev/null; do
    if [ $(date +%s) -ge $deadline ]; then
      echo "$(date '+%H:%M') hard stop reached during $key - stopping it"
      kill -TERM $pid 2>/dev/null; sleep 5; kill -KILL $pid 2>/dev/null
      pkill -f -- "--user-data-dir=$PROJECT/JobPortals/profiles/$key" 2>/dev/null
      break 2
    fi
    sleep 15
  done
  wait $pid 2>/dev/null; echo "$(date '+%H:%M:%S') END $key exit $?"
  sleep 30
done
after="$(count_applied)"
echo "$(date '+%Y-%m-%d %H:%M:%S') job portals finished: $((after - before)) applied this run (total $after)"
# 2026-12-18 user: Telegram = ONLY submitted / failed counts (details: failure report 09:00)
read sub fai <<< "$(python3 /Volumes/Seagate/Launchers/job_counts.py "$RUN_START" data/apply_results.jsonl)"
ntfy "Job portals: ${sub:-0} submitted, ${fai:-0} failed" "" white_check_mark
exit 0
