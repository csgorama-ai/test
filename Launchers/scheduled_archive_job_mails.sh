#!/bin/zsh
# Daily Gmail clean-up (user 2026-12-16/17): job-application mails that need nothing from Sandeep - "application
# received" and "not considering you" - get the label ApplicationReceived and leave the Inbox (nothing deleted).
# launchd daily 21:30, after the 21:05 "email reply needed" check (a person's "Re:" mail is always checked for a
# needed reply before it can be archived). ATS/ResponseHandler/archive_confirmations.py --days 3:
#   AI decides per mail (3 random NVIDIA keys -> DeepSeek), never keywords. One IMAP login, 6-10 s between requests.
# Waits for the other runs that read Gmail, so Gmail is never used by two runs at once.
PROJECT="/Volumes/Seagate/Claudes/ATS"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_archive_job_mails.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Gmail archive" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') Gmail: archive job-application mails"
ntfy() {  # $1 = title, $2 = message, $3 = tags
  ( cd "$PROJECT" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )
}
MAX_WAIT_MIN=60
busy() {
  pgrep -f 'apply_adp_job.py|followup_incomplete.py' >/dev/null && { echo "an ADP run"; return 0; }
  pgrep -f 'verify_breezy_applications.py' >/dev/null && { echo "the Breezy verifier"; return 0; }
  pgrep -f 'check_email_actions.py|ask_user.py' >/dev/null && { echo "the email check"; return 0; }
  pgrep -f 'handle_responses.py|email_reply_needed.py' >/dev/null && { echo "the response handler / reply check"; return 0; }
  pgrep -f 'archive_confirmations.py' >/dev/null && { echo "another archive run"; return 0; }
  pgrep -f 'Zinbox_hiring_suite.py' >/dev/null && { echo "the Inbox Hiring Emailer (Gmail)"; return 0; }
  return 1
}
pgrep -f 'college_suite_karwaan.py|Run_Karwaan_Jaipur_Campaign|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run: Instagram event campaign running (user request)"; exit 0; }
waited=0
while what="$(busy)"; do
  if [ "$waited" -ge "$MAX_WAIT_MIN" ]; then
    echo "SKIPPED: $what still running after ${MAX_WAIT_MIN} min; tomorrow's run covers 3 days, so nothing is lost."
    exit 0
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60
  waited=$((waited + 1))
done
cd "$PROJECT/ResponseHandler" || { echo "ERROR: $PROJECT/ResponseHandler not found (Seagate connected?)"; exit 1; }
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 15   # 2026-12-26 user: every process has a hard stop
caffeinate -i python3 -u archive_confirmations.py --days 3
rc=$?
echo "$(date '+%Y-%m-%d %H:%M:%S') archive run finished, exit $rc"
[ "$rc" -eq 0 ] || ntfy "Gmail archive run FAILED" "archive_confirmations.py exit $rc - see Launchers/logs/scheduled_archive_job_mails.log" x
exit "$rc"
