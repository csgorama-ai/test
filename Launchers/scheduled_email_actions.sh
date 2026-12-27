#!/bin/zsh
# Email action items check (jainsandeep729@gmail.com, read-only). launchd 08:00 and 20:30.
#   ATS/EmailActions/check_email_actions.py: last 2 days (first run 7 days), skips threads you already
#   replied to, AI picks the mails that need you -> ntfy + email to yourself, report in EmailActions/logs.
# Human speed (Claudes/AGENTS.md section 3) is built into the Python script (ATS/shared/human.py).
# Waits for the ATS runs that read Gmail (verification codes), so Gmail is never used by two runs at once.
PROJECT="/Volumes/Seagate/Claudes/ATS"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_email_actions.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Email actions" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') email action items"
ntfy() {  # $1 = title, $2 = message, $3 = tags
  ( cd "$PROJECT" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )   # subshell: must not change the caller's folder
}
MAX_WAIT_MIN=90
busy() {
  pgrep -f 'college_suite_karwaan.py|college_suite_event.py' >/dev/null && { echo "an Instagram event campaign"; return 0; }
  pgrep -f 'run_full_pipeline.py' >/dev/null && { echo "the Workday run"; return 0; }
  pgrep -f 'apply_adp_job.py|followup_incomplete.py' >/dev/null && { echo "an ADP run"; return 0; }
  pgrep -f 'apply_breezy_job.py|verify_breezy_applications.py' >/dev/null && { echo "a Breezy run"; return 0; }
  pgrep -f 'apply_teamtailor_job.py|apply_manatal_job.py|apply_zoho_job.py|apply_phenom_job.py' >/dev/null && { echo "another guest-form ATS run"; return 0; }
  pgrep -f 'check_email_actions.py' >/dev/null && { echo "another email check"; return 0; }
  pgrep -f 'Zinbox_hiring_suite.py' >/dev/null && { echo "the Inbox Hiring Emailer (Gmail)"; return 0; }
  return 1
}
# 2026-12-12 user: while the Karwaan Instagram campaign runs, scheduled jobs are not run (today only; nothing else changes).
pgrep -f 'college_suite_karwaan.py|Run_Karwaan_Jaipur_Campaign|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run today: Instagram event campaign running (user request)"; exit 0; }
waited=0
while what="$(busy)"; do
  if [ "$waited" -ge "$MAX_WAIT_MIN" ]; then
    echo "SKIPPED: $what still running after ${MAX_WAIT_MIN} min."
    ntfy "Email check SKIPPED" "Another job ($what) was still using Gmail after ${MAX_WAIT_MIN} min." warning
    exit 1
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60
  waited=$((waited + 1))
done
[ "$waited" -gt 0 ] && echo "$(date '+%H:%M') other job finished after ${waited} min; starting."
cd "$PROJECT/EmailActions" || { echo "ERROR: $PROJECT/EmailActions not found (Seagate connected?)"; exit 1; }
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 15   # 2026-12-26 user: every process has a hard stop
caffeinate -i python3 -u check_email_actions.py
rc=$?
echo "$(date '+%Y-%m-%d %H:%M:%S') email check finished, exit $rc"
# 2026-12-12 user: questions only Sandeep can answer (stopped applications + questionnaire emails) -> Telegram + email,
# with DeepSeek drafts marked FOR YOU / FOR SCRIPT. Each item is sent once (ATS/data/ask_user_sent.json).
( cd "$PROJECT" && caffeinate -i python3 -u shared/ask_user.py --scan-results --scan-email --hours 24 )
echo "$(date '+%Y-%m-%d %H:%M:%S') questions-for-you scan finished, exit $?"
[ "$rc" -eq 0 ] || ntfy "Email check FAILED" "check_email_actions.py exit $rc - see Launchers/logs/scheduled_email_actions.log" x
exit "$rc"
