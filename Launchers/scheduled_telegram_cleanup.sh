#!/bin/zsh
# Telegram "joined Telegram" chat cleanup (Telegram_Joined_Cleanup), launchd daily 22:00 (user 2026-12-13/14: schedule
# it once tested; few new chats a day -> 10-minute hard stop, user 2026-12-14; was 5). Own Firefox profile (Marionette 2834), Telegram Web.
#   Deletes ONLY chats whose last message is "<name> joined Telegram" and that hold no real message.
PROJECT="/Volumes/Seagate/Claudes/Telegram_Joined_Cleanup"
ATS="/Volumes/Seagate/Claudes/ATS"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_telegram_cleanup.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Telegram cleanup" "/Volumes/Seagate/Claudes/Telegram_Joined_Cleanup/firefox_profile" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') Telegram joined-chat cleanup"
ntfy() {
  ( cd "$ATS" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )
}
pgrep -f 'college_suite_karwaan.py|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run: Instagram event campaign running"; exit 0; }
pgrep -f 'cleanup_joined.py|cleanup_until_done.sh' >/dev/null && { echo "$(date '+%H:%M') SKIPPED: another cleanup is running"; exit 0; }
cd "$PROJECT" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
# 2026-12-17: optional time limit: scheduled_telegram_cleanup.sh [minutes]  (daily 22:00 run = 10; one-time long run 180)
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 15   # 2026-12-26 user: every process has a hard stop
caffeinate -i python3 -u cleanup_joined.py --hard-stop-minutes "${1:-10}" < /dev/null
rc=$?
summary="$(grep -E 'DONE:|not visible' "$(ls -t logs/cleanup_*.log | head -1)" | tail -1 | cut -c10-)"
echo "$(date '+%Y-%m-%d %H:%M:%S') finished, exit $rc: $summary"
# Telegram only when something was deleted or it failed (no "nothing to report" messages, user 2026-12-12)
if [ "$rc" -ne 0 ] || echo "$summary" | grep -qE "deleted [1-9]"; then
  ntfy "Telegram cleanup" "${summary:-see log}. Exit $rc." white_check_mark
fi
exit "$rc"
