#!/bin/zsh
# Scheduled Naukri run (called by launchd). Usage: scheduled_naukri.sh sandeep|gomathy
# Waits for any other automation (LinkedIn daily job or the other Naukri run) to finish first,
# so only one project runs at a time. Then runs the project launcher.
WHO="$1"
case "$WHO" in
  sandeep) LAUNCHER="/Volumes/Seagate/Claudes/Naukri_Automation_37/launchers/Naukri_AutoApplyJobs_Firefox_Sandeep_37.command" ;;
  gomathy) LAUNCHER="/Volumes/Seagate/Claudes/Chrome Gomathy_72/launchers/Naukri_AutoApplyJobs_Firefox_Gomathy_72.command" ;;
  milind) LAUNCHER="/Volumes/Seagate/Claudes/Milind_62/launchers/Naukri_AutoApplyJobs_Firefox_Milind_62.command" ;;
  *) echo "Usage: $0 sandeep|gomathy|milind"; exit 2 ;;
esac

LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_${WHO}.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Naukri $WHO" "$(dirname "$(dirname "$LAUNCHER")")/firefox_profile" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') scheduled $WHO run"
# 2026-12-17 user: Milind and Gomathy share ONE slot (15:30) and never run on the same day: Gomathy on the days with
# the parity of 17 Dec 2026, Milind on the days with the parity of 18 Dec 2026 (17 Gomathy, 18 Milind, 19 Gomathy ...).
# launchd starts both wrappers at 15:30 every day; the one whose day it is not exits here at once.
case "$WHO" in
  gomathy) FIRST_DAY="2026-12-17" ;;
  milind)  FIRST_DAY="2026-12-18" ;;
  *)       FIRST_DAY="" ;;
esac
if [ -n "$FIRST_DAY" ]; then
  day_no=$(( $(date -j -f "%Y-%m-%d %H:%M:%S" "$(date '+%Y-%m-%d') 12:00:00" +%s) / 86400 ))
  run_parity=$(( $(date -j -f "%Y-%m-%d %H:%M:%S" "$FIRST_DAY 12:00:00" +%s) / 86400 % 2 ))
  if [ $(( day_no % 2 )) -ne "$run_parity" ]; then
    other=$([ "$WHO" = "gomathy" ] && echo milind || echo gomathy)
    echo "$(date '+%H:%M') not run: today is $other's day (Milind and Gomathy alternate at 15:30)"
    exit 0
  fi
fi

MAX_WAIT_MIN=180   # give up for the day after 3 hours of waiting
busy() {
  pgrep -f 'send_posters.py' >/dev/null && { echo "a WhatsApp send"; return 0; }   # 2026-12-25 user: WhatsApp never in conflict
  # 2026-12-23 (user): Naukri and LinkedIn run at the same time (own Firefox profiles; LinkedIn on Marionette 2830,
  # Naukri on 2828) - no wait for LinkedIn any more
  pgrep -f 'src/naukri_apply_jobs.py' >/dev/null && { echo "another Naukri run"; return 0; }
  # One automation at a time (same list as the job-portal run).
  pgrep -f 'scheduled_instagram.sh|college_suite' >/dev/null && { echo "the Instagram run"; return 0; }
  pgrep -f 'run_full_pipeline.py|apply_workday_jobs.py|pull_new_jobs.py' >/dev/null && { echo "the Workday run"; return 0; }
  pgrep -f 'apply_adp_job.py|followup_incomplete.py|pull_adp_jobs.py' >/dev/null && { echo "an ADP run"; return 0; }
  pgrep -f 'apply_breezy_job.py|pull_breezy_jobs.py|verify_breezy_applications.py' >/dev/null && { echo "a Breezy run"; return 0; }
  pgrep -f 'apply_teamtailor_job.py|apply_manatal_job.py|apply_zoho_job.py|apply_phenom_job.py' >/dev/null && { echo "a guest ATS run"; return 0; }
  pgrep -f 'apply_portal.py' >/dev/null && { echo "a job-portal run"; return 0; }
  pgrep -f 'Zinbox_hiring_suite.py' >/dev/null && { echo "the Inbox Hiring Emailer"; return 0; }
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

# 2026-12-17 user: hard stop - Milind and Gomathy 60 min, Sandeep / jain35 75 min (Milind took ~3 h 10 min and pushed
# the 17:35 ADP run out).
case "$WHO" in milind|gomathy) HARD_STOP_MIN=30 ;; sandeep) HARD_STOP_MIN=20 ;; *) HARD_STOP_MIN=0 ;; esac   # 2026-12-27 user: shorter - Gomathy/Milind 60 -> 30, jain35 30 -> 20; 2026-12-26 user: jain35 30 min   # user 2026-12-17; jain35 75 -> 60 min user 2026-12-23
kill_tree() {  # $1 = pid: the process and everything it started
  local c
  for c in $(pgrep -P "$1" 2>/dev/null); do kill_tree "$c"; done
  kill -TERM "$1" 2>/dev/null
}
if [ "$HARD_STOP_MIN" -gt 0 ]; then
  "$LAUNCHER" < /dev/null &
  run_pid=$!
  stop_at=$(( $(date +%s) + HARD_STOP_MIN * 60 ))
  while kill -0 "$run_pid" 2>/dev/null; do
    if [ "$(date +%s)" -ge "$stop_at" ]; then
      echo "$(date '+%H:%M') hard stop: $WHO run stopped after $HARD_STOP_MIN min (user 2026-12-17)"
      kill_tree "$run_pid"; sleep 10
      pkill -f -- "-profile $(cd "$(dirname "$LAUNCHER")/.." && pwd)/firefox_profile" 2>/dev/null   # close its browser
      break
    fi
    sleep 30
  done
  wait "$run_pid" 2>/dev/null
  rc=$?
else
  "$LAUNCHER" < /dev/null
  rc=$?
fi
echo "$(date '+%Y-%m-%d %H:%M:%S') $WHO run finished, exit code $rc"

# Email the run summary (applications, stop reason, chatbot jobs) to Sandeep.
PROJECT_DIR="$(cd "$(dirname "$LAUNCHER")/.." && pwd)"
RUN_LOG="$(ls -t "$PROJECT_DIR"/logs_and_reports/naukri_run_*.log 2>/dev/null | head -1)"
LAUNCH_LOG="$(ls -t "$PROJECT_DIR"/logs_and_reports/launcher_*.log 2>/dev/null | head -1)"
case "$WHO" in sandeep) LABEL="Naukri Sandeep (jain35)" ;; gomathy) LABEL="Naukri Gomathy" ;; milind) LABEL="Naukri Milind" ;; esac
# 2026-12-19 user: no email for Sandeep's own run (jain35) - Telegram is enough; Milind + Gomathy keep the email
if [ -n "$RUN_LOG" ] && [ "$WHO" != "sandeep" ]; then
  python3 /Users/sandeepjain/Downloads/Claudes/helper_scripts/email_when_run_finishes.py \
    --pid 0 --log "$RUN_LOG" --launcher-log "$LAUNCH_LOG" --label "$LABEL" --to sandeepjain200019@gmail.com \
    || echo "WARNING: summary email failed"
fi
exit "$rc"
