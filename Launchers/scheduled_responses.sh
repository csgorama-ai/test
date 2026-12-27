#!/bin/zsh
# Job-application response handler (jainsandeep729@gmail.com). launchd every 2 hours at HH:10 (00:10, 02:10 ... 22:10).
#   ATS/ResponseHandler/handle_responses.py: sorts new job replies (interview / recruiter question / questionnaire /
#   incomplete / confirmation / rejection / verification); interview + recruiter replies -> DeepSeek reply saved as a
#   Gmail DRAFT in the same thread (never sent) + Telegram + email to self; the rest batched into ONE alert per run.
#   The 20:10 run also sends the 24-hour summary.
# Human speed (Claudes/AGENTS.md section 3): one IMAP login per run, read-only apart from the drafts it saves.
# Waits for the runs that read Gmail (verification codes), so Gmail is never used by two runs at once.
PROJECT="/Volumes/Seagate/Claudes/ATS"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_responses.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Response handler" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') job responses"
ntfy() {  # $1 = title, $2 = message, $3 = tags
  ( cd "$PROJECT" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )   # subshell: must not change the caller's folder
}
MAX_WAIT_MIN=60
busy() {
  pgrep -f 'college_suite_karwaan.py|college_suite_event.py' >/dev/null && { echo "an Instagram event campaign"; return 0; }
  pgrep -f 'run_full_pipeline.py' >/dev/null && { echo "the Workday run"; return 0; }
  pgrep -f 'apply_adp_job.py|followup_incomplete.py' >/dev/null && { echo "an ADP run"; return 0; }
  pgrep -f 'verify_breezy_applications.py' >/dev/null && { echo "the Breezy verifier"; return 0; }
  pgrep -f 'check_email_actions.py|ask_user.py' >/dev/null && { echo "the email check"; return 0; }
  pgrep -f 'handle_responses.py' >/dev/null && { echo "another response-handler run"; return 0; }
  pgrep -f 'Zinbox_hiring_suite.py' >/dev/null && { echo "the Inbox Hiring Emailer (Gmail)"; return 0; }
  return 1
}
# 2026-12-12 user: while an Instagram event campaign runs, scheduled jobs are not run.
pgrep -f 'college_suite_karwaan.py|Run_Karwaan_Jaipur_Campaign|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run: Instagram event campaign running (user request)"; exit 0; }
waited=0
while what="$(busy)"; do
  if [ "$waited" -ge "$MAX_WAIT_MIN" ]; then
    # no Telegram: the next run is 2 hours away and picks up the same mail (user 2026-12-12: no flood)
    echo "SKIPPED: $what still running after ${MAX_WAIT_MIN} min; the next run carries on."
    exit 0
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60
  waited=$((waited + 1))
done
[ "$waited" -gt 0 ] && echo "$(date '+%H:%M') other job finished after ${waited} min; starting."
cd "$PROJECT/ResponseHandler" || { echo "ERROR: $PROJECT/ResponseHandler not found (Seagate connected?)"; exit 1; }
EXTRA=()
[ "$(date +%H)" = "20" ] && EXTRA=(--summary)
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 15   # 2026-12-26 user: every process has a hard stop
caffeinate -i python3 -u handle_responses.py --hours 26 "${EXTRA[@]}"
rc=$?
echo "$(date '+%Y-%m-%d %H:%M:%S') job responses finished, exit $rc"
[ "$rc" -eq 0 ] || ntfy "Job responses FAILED" "handle_responses.py exit $rc - see Launchers/logs/scheduled_responses.log" x
exit "$rc"
