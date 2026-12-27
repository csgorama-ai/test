#!/bin/zsh
# Daily cache / temporary-file cleanup for every project folder on BOTH disks (user 2026-12-16).
# launchd WEEKLY Wednesday 04:00 (com.sandeep.cleanup.caches.daily0400; daily 04:00 + 15:00 until 2026-12-26). Engine and rules: cleanup_caches.py (this folder).
# A browser profile that is open at that moment is skipped and cleaned the next day.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_cleanup_caches.log" 2>&1
echo "================ $(date '+%Y-%m-%d %H:%M:%S') cache / temp cleanup (both disks)"
[ -d /Volumes/Seagate/Claudes ] || echo "NOTE: Seagate disk not connected - only the internal disk is cleaned"
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 30   # 2026-12-26 user: every process has a hard stop
python3 -u /Volumes/Seagate/Launchers/cleanup_caches.py
# 2026-12-26 (user): log / screenshot cleanup once a day, with the 04:00 run (old logs + screenshots > 14 days,
# growing logs > 5 MB cut to their last 2 MB) - Launchers/cleanup_logs.py
python3 -u /Volumes/Seagate/Launchers/cleanup_logs.py
rc=$?
echo "$(date '+%Y-%m-%d %H:%M:%S') cleanup finished, exit $rc"
exit "$rc"
