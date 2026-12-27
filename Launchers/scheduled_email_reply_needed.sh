#!/bin/zsh
# Daily "Email reply needed" Telegram (user 2026-12-14). launchd daily at 21:05 (after the 20:10 response-handler run).
#   ATS/ResponseHandler/email_reply_needed.py: job mails from the tracker that need an answer by REPLYING TO THE EMAIL
#   (not a portal / form); one Telegram listing only those; nothing sent when there are none.
# Human speed (Claudes/AGENTS.md section 3): one read-only IMAP login per run, 6-10 s between mail reads.
# Waits for the other runs that read Gmail, so Gmail is never used by two runs at once.
PROJECT="/Volumes/Seagate/Claudes/ATS"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_email_reply_needed.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Email reply-needed check" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') email reply needed"
ntfy() {  # $1 = title, $2 = message, $3 = tags
  ( cd "$PROJECT" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )
}
MAX_WAIT_MIN=60
busy() {
  pgrep -f 'apply_adp_job.py|followup_incomplete.py' >/dev/null && { echo "an ADP run"; return 0; }
  pgrep -f 'verify_breezy_applications.py' >/dev/null && { echo "the Breezy verifier"; return 0; }
  pgrep -f 'check_email_actions.py|ask_user.py' >/dev/null && { echo "the email check"; return 0; }
  pgrep -f 'handle_responses.py' >/dev/null && { echo "the response handler"; return 0; }
  pgrep -f 'email_reply_needed.py' >/dev/null && { echo "another reply-needed run"; return 0; }
  pgrep -f 'Zinbox_hiring_suite.py' >/dev/null && { echo "the Inbox Hiring Emailer (Gmail)"; return 0; }
  return 1
}
# 2026-12-12 user: while an Instagram event campaign runs, scheduled jobs are not run.
pgrep -f 'college_suite_karwaan.py|Run_Karwaan_Jaipur_Campaign|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run: Instagram event campaign running (user request)"; exit 0; }
waited=0
while what="$(busy)"; do
  if [ "$waited" -ge "$MAX_WAIT_MIN" ]; then
    echo "SKIPPED: $what still running after ${MAX_WAIT_MIN} min; tomorrow's run checks 3 days, so nothing is lost."
    exit 0
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60
  waited=$((waited + 1))
done
cd "$PROJECT/ResponseHandler" || { echo "ERROR: $PROJECT/ResponseHandler not found (Seagate connected?)"; exit 1; }
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 10   # 2026-12-26 user: every process has a hard stop
caffeinate -i python3 -u email_reply_needed.py --days 3
rc=$?
echo "$(date '+%Y-%m-%d %H:%M:%S') email reply needed finished, exit $rc"
[ "$rc" -eq 0 ] || ntfy "Email reply check FAILED" "email_reply_needed.py exit $rc - see Launchers/logs/scheduled_email_reply_needed.log" x
exit "$rc"
