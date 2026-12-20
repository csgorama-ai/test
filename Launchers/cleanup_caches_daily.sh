#!/bin/zsh
# Daily cache / temporary-file cleanup for every project folder on BOTH disks (user 2026-12-16).
# launchd daily 04:00 (com.sandeep.cleanup.caches.daily0400). Engine and rules: cleanup_caches.py (this folder).
# A browser profile that is open at that moment is skipped and cleaned the next day.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_cleanup_caches.log" 2>&1
echo "================ $(date '+%Y-%m-%d %H:%M:%S') cache / temp cleanup (both disks)"
[ -d /Volumes/Seagate/Claudes ] || echo "NOTE: Seagate disk not connected - only the internal disk is cleaned"
python3 -u /Volumes/Seagate/Launchers/cleanup_caches.py
rc=$?
echo "$(date '+%Y-%m-%d %H:%M:%S') cleanup finished, exit $rc"
exit "$rc"
