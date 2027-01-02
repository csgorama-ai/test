#!/bin/zsh
# Campus Hiring Drive (LinkedIn campus posts -> college / TPO contacts), daily, launchd 16:35 (user 2026-12-21).
#   Project /Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn, RUN_3_Full_Automation.command (Script 9):
#   8 Google searches -> LinkedIn posts (6-15 s apart) -> contacts -> csv/campus_contacts_cumulative.csv on Telegram.
# Buffer (user: "with some buffer"): slot 16:30-17:35 (ADP at 17:35). Starts 16:35, must END by 17:20 (15 min
# before ADP): waits for other jobs at most until 16:55, then runs with a hard stop at 17:20.
# A Google block stops the Google searches for the run (45-min cool-down); the CSV still goes on Telegram.
PROJECT="/Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn"
END_HHMM="${1:-17:20}"
LATEST_START_HHMM="${2:-16:55}"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_campus_hiring.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Campus hiring drive" "$HOME/Downloads/Claudes/Campus_Hiring_Drive/edge_profile" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') campus hiring drive (end by $END_HHMM)"
to_epoch() { date -j -f "%Y-%m-%d %H:%M" "$(date '+%Y-%m-%d') $1" +%s; }
end_at=$(to_epoch "$END_HHMM"); latest=$(to_epoch "$LATEST_START_HHMM")
fail_tg() {   # user 2026-12-22: failure notification when the run is aborted (python reports its own errors)
  python3 - "$1" <<'PY' || echo "Telegram not sent"
import sys; sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
from ntfy_gate import _telegram
_telegram("❗ IMPORTANT\nCampus hiring drive: FAILED", sys.argv[1] + "\nACTION - see /Volumes/Seagate/Launchers/logs/scheduled_campus_hiring.log")
PY
}
busy() {   # one automation at a time
  pgrep -f 'scheduled_instagram.sh|college_suite' >/dev/null && { echo "the Instagram run"; return 0; }
  pgrep -f 'run_easy_apply_firefox.py|run_double_prove_cycles.sh' >/dev/null && { echo "LinkedIn daily job"; return 0; }
  pgrep -f 'Zinbox_hiring_suite.py|scheduled_inbox_hiring.sh' >/dev/null && { echo "the Inbox Hiring emailer"; return 0; }
  pgrep -f 'src/naukri_apply_jobs.py' >/dev/null && { echo "a Naukri run"; return 0; }
  pgrep -f 'run_full_pipeline.py|apply_workday_jobs.py|pull_new_jobs.py' >/dev/null && { echo "the Workday run"; return 0; }
  pgrep -f 'apply_adp_job.py|followup_incomplete.py|pull_adp_jobs.py' >/dev/null && { echo "an ADP run"; return 0; }
  pgrep -f 'apply_breezy_job.py|pull_breezy_jobs.py|verify_breezy_applications.py' >/dev/null && { echo "a Breezy run"; return 0; }
  pgrep -f 'apply_portal.py|apply_teamtailor_job.py|apply_manatal_job.py|apply_zoho_job.py|apply_phenom_job.py' >/dev/null && { echo "a job-portal / guest ATS run"; return 0; }
  return 1
}
waited=0
while what="$(busy)"; do
  if [ "$(date +%s)" -ge "$latest" ]; then
    echo "SKIPPED: $what still running at $LATEST_START_HHMM - not enough time before $END_HHMM."
    fail_tg "Not started today: $what was still running at $LATEST_START_HHMM. No new CSV for WhatsApp today."
    exit 1
  fi
  [ $((waited % 10)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60; waited=$((waited + 1))
done
[ "$waited" -gt 0 ] && echo "$(date '+%H:%M') other job finished after ${waited} min; starting."
cd "$PROJECT" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; fail_tg "Project folder not found (Seagate connected?)."; exit 1; }
minutes=$(( (end_at - $(date +%s)) / 60 ))
echo "$(date '+%H:%M') running with a hard stop in ${minutes} min ($END_HHMM)"
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog "$minutes"
# 2027-01-01 (user): a second run on the same day - the days are already covered, so this run searches them again
# (--force: full 5-day window, nothing recorded). One-time: the flag file is removed as it is used.
CAMPUS_ARGS=()
if [ -f /Volumes/Seagate/Launchers/campus_force_once.flag ]; then
  CAMPUS_ARGS=(--force); rm -f /Volumes/Seagate/Launchers/campus_force_once.flag
  echo "$(date '+%H:%M') one-time --force: searching the covered days again (second run today)"
fi
caffeinate -i python3 -u 09_Full_Automation/run_full_automation.py "${CAMPUS_ARGS[@]}" < /dev/null
rc=$?
pkill -f -- "--user-data-dir=$HOME/Downloads/Claudes/Campus_Hiring_Drive/edge_profile" 2>/dev/null   # its Edge closed after the job
if [ "$rc" -ne 0 ] && [ "$rc" -ne 1 ]; then   # 1 = python already sent the failure message
  if [ "$(date +%s)" -ge "$end_at" ]; then fail_tg "Aborted by the hard stop at $END_HHMM (exit $rc). The CSV may not be updated."
  else fail_tg "The run aborted (exit $rc). The CSV may not be updated."; fi
fi
echo "$(date '+%Y-%m-%d %H:%M:%S') campus hiring drive finished, exit $rc"
exit "$rc"
