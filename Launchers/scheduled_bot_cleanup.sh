#!/bin/zsh
# Daily 09:30: delete status-bot messages older than 24 h (user 2026-12-26). launchd com.sandeep.telegram.botcleanup.daily0930.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"; mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_bot_cleanup.log" 2>&1
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Telegram bot cleanup" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') Telegram bot cleanup (older than 24 h)"
cd /Volumes/Seagate/Claudes/Telegram_Bot_Cleanup || exit 1
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 15
python3 -u clear_old_messages.py < /dev/null
rc=$?
echo "$(date '+%Y-%m-%d %H:%M:%S') bot cleanup finished, exit $rc"
exit $rc
