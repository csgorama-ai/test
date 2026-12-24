#!/bin/zsh
# Scheduled ATS (Workday) run (called by launchd via Terminal, daily 13:30).
# Applies to up to 200 jobs, at most 10 per company. Notifications come from the pipeline itself (ntfy topic
# sandeep-macbook-claudes: started / every 10 applied / finished / crashed).
# Waits for any Twitter / LinkedIn / Naukri run still going, so only one automation runs at a time.
PROJECT="/Volumes/Seagate/Claudes/ATS"
MAX_JOBS=200
PER_SITE=10
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"

LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_ats.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Workday run" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') scheduled ATS run (max $MAX_JOBS, $PER_SITE per company)"


MAX_WAIT_MIN=120
busy() {
  pgrep -f 'college_suite_karwaan.py|college_suite_event.py' >/dev/null && { echo "an Instagram event campaign"; return 0; }
  pgrep -f 'run_other_states_campaign.py' >/dev/null && { echo "the Twitter run"; return 0; }
  pgrep -f 'run_easy_apply_firefox.py' >/dev/null && { echo "LinkedIn daily job"; return 0; }
  pgrep -f 'run_double_prove_cycles.sh' >/dev/null && { echo "LinkedIn daily job"; return 0; }
  pgrep -f 'src/naukri_apply_jobs.py' >/dev/null && { echo "a Naukri run"; return 0; }
  pgrep -f 'run_full_pipeline.py' >/dev/null && { echo "another ATS run"; return 0; }
  pgrep -f 'pull_new_jobs.py' >/dev/null && { echo "the ATS job pull"; return 0; }
  pgrep -f 'apply_adp_job.py|pull_adp_jobs.py|followup_incomplete.py' >/dev/null && { echo "an ADP run"; return 0; }
  return 1
}
# 2026-12-12 user: while the Karwaan Instagram campaign runs, scheduled jobs are not run (today only; nothing else changes).
pgrep -f 'college_suite_karwaan.py|Run_Karwaan_Jaipur_Campaign|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run today: Instagram event campaign running (user request)"; exit 0; }
waited=0
while what="$(busy)"; do
  if [ "$waited" -ge "$MAX_WAIT_MIN" ]; then
    echo "SKIPPED: $what still running after ${MAX_WAIT_MIN} min."
    cd "$PROJECT" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify('Workday job applications SKIPPED (scheduled 13:30)', 'Another job ($what) was still running after ${MAX_WAIT_MIN} min.', tags='warning', priority='high')"
    exit 1
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60
  waited=$((waited + 1))
done
[ "$waited" -gt 0 ] && echo "$(date '+%H:%M') other job finished after ${waited} min; starting."

cd "$PROJECT" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
applied_before="$(sqlite3 data/ats_workday.db "select count(*) from workday_jobs where status='applied'" 2>/dev/null)"
# 2026-12-20 user: ATS runs get a 30-min hard stop (frees the afternoon for an extra Instagram run)
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 30
caffeinate -dims python3 -u Workday/00_Run_Full_Pipeline/run_full_pipeline.py --max "$MAX_JOBS" --per-site "$PER_SITE"
rc=$?
applied_after="$(sqlite3 data/ats_workday.db "select count(*) from workday_jobs where status='applied'" 2>/dev/null)"
echo "$(date '+%Y-%m-%d %H:%M:%S') ATS run finished, exit code $rc, applied this run: $((applied_after - applied_before)) (total $applied_after)"
exit "$rc"
