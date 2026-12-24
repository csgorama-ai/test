#!/bin/zsh
# Inbox Hiring Emailer (PublicLI_68), launchd daily 21:15 (was 16:30 until 2026-12-14: it always waited 180 min
# behind Workday / ADP / Breezy and was skipped; label still says daily1630).
#   Reads jainsandeep729 Gmail (subject "Jobs" or blank) from the read watermark, opens each LinkedIn
#   post link logged-out in Edge InPrivate, then judges / emails applications with the CV (Gmail; Brevo
#   for multi-address posts). Human speed (Claudes/AGENTS.md section 3) is built into the Python script.
# Waits for any other automation first (one at a time). 60-minute hard stop.
PROJECT="/Volumes/Seagate/Claudes/LinkedIn_Inbox_Hiring_Emailer_PublicLI_68"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_inbox_hiring.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Inbox Hiring emailer" "$PROJECT/public_linkedin_edge_user_data" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') inbox hiring emailer"
MAX_WAIT_MIN=180
HARD_STOP_MIN=60
busy() {
  pgrep -f 'scheduled_instagram.sh|college_suite' >/dev/null && { echo "the Instagram run"; return 0; }
  pgrep -f 'run_easy_apply_firefox.py|run_double_prove_cycles.sh' >/dev/null && { echo "LinkedIn daily job"; return 0; }
  pgrep -f 'src/naukri_apply_jobs.py' >/dev/null && { echo "a Naukri run"; return 0; }
  pgrep -f 'run_full_pipeline.py|apply_workday_jobs.py|pull_new_jobs.py' >/dev/null && { echo "the Workday run"; return 0; }
  pgrep -f 'apply_adp_job.py|followup_incomplete.py|pull_adp_jobs.py' >/dev/null && { echo "an ADP run"; return 0; }
  pgrep -f 'apply_breezy_job.py|pull_breezy_jobs.py|verify_breezy_applications.py' >/dev/null && { echo "a Breezy run"; return 0; }
  pgrep -f 'apply_teamtailor_job.py|apply_manatal_job.py|apply_zoho_job.py|apply_phenom_job.py' >/dev/null && { echo "a guest ATS run"; return 0; }
  pgrep -f 'apply_portal.py' >/dev/null && { echo "a job-portal run"; return 0; }
  pgrep -f 'check_email_actions.py' >/dev/null && { echo "the email check (Gmail)"; return 0; }
  pgrep -f 'Zinbox_hiring_suite.py' >/dev/null && { echo "another Inbox Hiring run"; return 0; }
  return 1
}
# 2026-12-12 user: while the Karwaan Instagram campaign runs, scheduled jobs are not run (today only; nothing else changes).
pgrep -f 'college_suite_karwaan.py|Run_Karwaan_Jaipur_Campaign|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run today: Instagram event campaign running (user request)"; exit 0; }
waited=0
while what="$(busy)"; do
  if [ "$waited" -ge "$MAX_WAIT_MIN" ]; then
    echo "SKIPPED: $what still running after ${MAX_WAIT_MIN} min."
    exit 1
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60
  waited=$((waited + 1))
done
[ "$waited" -gt 0 ] && echo "$(date '+%H:%M') other job finished after ${waited} min; starting."
cd "$PROJECT/src" || { echo "ERROR: $PROJECT/src not found (Seagate connected?)"; exit 1; }
caffeinate -i python3 -u -X utf8 Zinbox_hiring_suite.py &
PY_PID=$!
# Hard stop (no `timeout` command on this Mac): stop the run after HARD_STOP_MIN minutes.
( sleep $((HARD_STOP_MIN * 60)); kill -0 $PY_PID 2>/dev/null && { echo "$(date '+%H:%M') hard stop after ${HARD_STOP_MIN} min"; pkill -TERM -P $PY_PID; kill -TERM $PY_PID; } ) &
WATCH_PID=$!
wait $PY_PID
rc=$?
kill $WATCH_PID 2>/dev/null
# Never leave the logged-out Edge scrape window behind.
pkill -f -- "--user-data-dir=$PROJECT/public_linkedin_edge_user_data" 2>/dev/null
echo "$(date '+%Y-%m-%d %H:%M:%S') inbox hiring emailer finished, exit $rc"
exit "$rc"
