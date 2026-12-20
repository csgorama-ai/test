#!/bin/zsh
# PlacementHub RCS campaign (Mumbai_Colleges_RCS, Google Messages for Web, sender 7249072620).
# 2026-12-16: counts are phone 1 only (phone 2 8275472153 = scheduled_rcs_phone2.sh, its own times).
# launchd 3 times a day: 08:00, 13:00, 18:00 (user 2026-12-14: 300 a day as 3 runs of 100, hours apart).
#   Each run: --live --limit 100, hard stop after 210 min so it never runs into the next one.
#   RCS only (no-RCS chats skipped); failed numbers are never tried again (table failed_numbers).
#   Pace 80-100 s (random) between messages, both phones (sms_config.json; user 2026-12-16). Daily limit 300 (sms_config.json).
PROJECT="/Volumes/Seagate/Claudes/Mumbai_Colleges_RCS"
ATS="/Volumes/Seagate/Claudes/ATS"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_rcs.log" 2>&1
# 2026-12-17 user: the batch size is a parameter - scheduled_rcs.sh [count] (default 100)
LIMIT="${1:-100}"
echo "================ $(date '+%Y-%m-%d %H:%M:%S') RCS campaign run ($LIMIT)"
ntfy() {  # $1 = title, $2 = message, $3 = tags  (Telegram through the shared gate)
  ( cd "$ATS" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )
}
# 2026-12-12 user: while an Instagram event campaign runs, scheduled jobs are not run.
pgrep -f 'college_suite_karwaan.py|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run: Instagram event campaign running (user request)"; exit 0; }
# one browser on the paired profile at a time: if the previous run (or a manual one) is still going, skip this slot
# 2026-12-16 user: phone 2 (8275472153, "--sender 2") runs AT THE SAME TIME on purpose; only phone 1's own runs count here
if pgrep -fl 'rcs_sender_mumbai_colleges.py|open_messages_ui.py|delete_sent_messages.py|delete_campaign_messages.py' | grep -v -e '--sender 2' -e 'RCS_8275472153' | grep -q .; then
  echo "$(date '+%H:%M') SKIPPED: another RCS run is still using the Google Messages profile."
  exit 0
fi
cd "$PROJECT" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
before=$(python3 -c "import sqlite3; print(sqlite3.connect('mumbai_colleges_tracker.db').execute(\"select count(*) from campaign_deliveries where status='sent_sms' and sender_number='7249072620' and date(sent_time)=date('now','localtime')\").fetchone()[0])")
caffeinate -i python3 -u rcs_sender_mumbai_colleges.py --live --limit "$LIMIT" --hard-stop-minutes ${RCS_HARD_STOP_MIN:-210} < /dev/null
rc=$?
after=$(python3 -c "import sqlite3; print(sqlite3.connect('mumbai_colleges_tracker.db').execute(\"select count(*) from campaign_deliveries where status='sent_sms' and sender_number='7249072620' and date(sent_time)=date('now','localtime')\").fetchone()[0])")
left=$(python3 -c "
import sqlite3; c = sqlite3.connect('mumbai_colleges_tracker.db')
print(c.execute(\"select count(*) from candidates where is_test=0 and is_landline=0 and status not in ('invalid_number','failed_sms') and trim(mobile_formatted) not in (select phone from failed_numbers) and id not in (select candidate_id from campaign_deliveries where campaign_name='bizathon_jan27')\").fetchone()[0])")
echo "$(date '+%Y-%m-%d %H:%M:%S') RCS run finished, exit $rc: sent this run $((after - before)), today $after, colleges left $left"
[ -n "$RCS_QUIET" ] || ntfy "RCS Bizathon (phone 7249072620): $((after - before)) sent" "$( [ "$rc" -eq 0 ] && echo OK || echo "FAILED (exit $rc)" ). Today $after of 300." white_check_mark
exit "$rc"
