#!/bin/zsh
# RCS phone 3 = Sandeep's OnePlus 13, 9860090620 (user 2026-12-17), Chrome with its own profile
# (Mumbai_Colleges_RCS/user_data_phone3_oneplus13). Bizathon (text + poster), from where the campaign stopped.
# Same rules as the other phones: RCS only, 110-150 s random gap, typed key by key, 300 a day (sms_config.json).
# Kept running by rcs_watchdog.sh (keep file rcs_keep_running/phone3). No launchd schedule.
#   scheduled_rcs_phone3.sh [count]   (default 300; RCS3_HARD_STOP_MIN default 600)
PROJECT="/Volumes/Seagate/Claudes/Mumbai_Colleges_RCS"
ATS="/Volumes/Seagate/Claudes/ATS"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_rcs_phone3.log" 2>&1
LIMIT="${1:-300}"
echo "================ $(date '+%Y-%m-%d %H:%M:%S') RCS Bizathon run (phone 3, 9860090620, up to $LIMIT)"
ntfy() {
  ( cd "$ATS" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )
}
# one browser on phone 3's profile at a time
if pgrep -fl 'rcs_sender_mumbai_colleges.py|open_messages_ui.py' | grep -e '--sender 3' -e 'user_data_phone3_oneplus13' | grep -q .; then
  echo "$(date '+%H:%M') SKIPPED: phone 3's browser is already in use."
  exit 0
fi
cd "$PROJECT" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
count() { python3 -c "import sqlite3; print(sqlite3.connect('mumbai_colleges_tracker.db').execute(\"select count(*) from campaign_deliveries where status='sent_sms' and sender_number='9860090620' and date(sent_time)=date('now','localtime')\").fetchone()[0])"; }
before=$(count)
caffeinate -i python3 -u rcs_sender_mumbai_colleges.py --live --sender 3 --limit "$LIMIT" --hard-stop-minutes ${RCS3_HARD_STOP_MIN:-600} < /dev/null
rc=$?
after=$(count)
echo "$(date '+%Y-%m-%d %H:%M:%S') RCS phone 3 run finished, exit $rc: sent this run $((after - before)), today $after"
[ -n "$RCS_QUIET" ] || ntfy "RCS Bizathon (phone 3, 9860090620): $((after - before)) sent" "$( [ "$rc" -eq 0 ] && echo OK || echo "FAILED (exit $rc)" ). Today $after of 300." white_check_mark
exit "$rc"
