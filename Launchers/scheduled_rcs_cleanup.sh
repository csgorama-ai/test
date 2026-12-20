#!/bin/zsh
# RCS campaign cleanup (Mumbai_Colleges_RCS): launchd daily 06:30, but it only works on the day AFTER a campaign day
# (user 2026-12-14: the Bizathon poster images fill the phone; no campaign yesterday -> nothing to do, exit).
#   delete_campaign_messages.py --before-today: deletes ONLY conversations of campaign numbers attempted before today
#   (since 2026-12-14); personal chats, saved contacts and the test number are never touched. Hard stop 75 min, so it is
#   done before the 08:00 send run. One browser on the paired profile at a time.
PROJECT="/Volumes/Seagate/Claudes/Mumbai_Colleges_RCS"
ATS="/Volumes/Seagate/Claudes/ATS"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_rcs_cleanup.log" 2>&1
echo "================ $(date '+%Y-%m-%d %H:%M:%S') RCS campaign cleanup"
ntfy() {
  ( cd "$ATS" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )
}
# 2026-12-17 user: no cleanup today and tomorrow -> the 18 and 19 Dec 06:30 runs are skipped, so phone 1 keeps the
# chats for the number-by-number comparison with phone 2. Runs again from 20 Dec by itself.
if [[ "$(date '+%Y%m%d')" -le 20261219 ]]; then
  echo "$(date '+%H:%M') SKIPPED: paused until 20 Dec (user 2026-12-17, phone 1 / phone 2 comparison)"
  exit 0
fi
cd "$PROJECT" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
yesterday=$(python3 -c "import sqlite3; print(sqlite3.connect('mumbai_colleges_tracker.db').execute(\"select count(*) from campaign_deliveries d join candidates k on k.id=d.candidate_id where k.is_test=0 and date(d.sent_time)=date('now','localtime','-1 day')\").fetchone()[0])")
if [ "${yesterday:-0}" -eq 0 ]; then
  echo "$(date '+%H:%M') no campaign yesterday - nothing to clean (exit)"
  exit 0
fi
pgrep -f 'college_suite_karwaan.py|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run: Instagram event campaign running"; exit 0; }
if pgrep -f 'rcs_sender_mumbai_colleges.py|open_messages_ui.py|delete_sent_messages.py|delete_campaign_messages.py' >/dev/null; then
  echo "$(date '+%H:%M') SKIPPED: another RCS script is using the Google Messages profile."
  exit 0
fi
echo "$(date '+%H:%M') campaign yesterday: $yesterday attempt(s) - deleting campaign chats from before today"
caffeinate -i python3 -u delete_campaign_messages.py --before-today --hard-stop-minutes 75 < /dev/null
rc=$?
summary="$(grep -E '^(Deleted|DRY RUN)' "$(ls -t logs_and_reports/delete_campaign_*.log | head -1)" | tail -1)"
echo "$(date '+%Y-%m-%d %H:%M:%S') cleanup finished, exit $rc: $summary"
ntfy "RCS cleanup: campaign chats deleted" "${summary:-see log} (campaign yesterday: $yesterday attempts). Exit $rc." white_check_mark
exit "$rc"
