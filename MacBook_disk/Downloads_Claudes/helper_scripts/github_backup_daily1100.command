#!/bin/zsh
# Daily 11:00 (user 2026-12-20, task 46): back up the Seagate disk to github.com/csgorama-ai/test.
# Started by launchd via Terminal (Terminal has access to the Seagate disk; background jobs do not).
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export TZ="Asia/Kolkata"
rc=0
if [ ! -d /Volumes/Seagate/.git ]; then
  echo "$(date '+%F %T') Seagate disk not mounted - backup skipped" >> /tmp/github_backup_launchd.out.log
  rc=1
else
  # 2026-12-23 (user): wait for the internet first (no browser used)
  source /Volumes/Seagate/Launchers/preflight.sh
  if preflight "GitHub backup" >> /tmp/github_backup_launchd.out.log 2>&1; then
    /bin/zsh /Volumes/Seagate/Launchers/github_backup/mirror_macbook.sh   # 2026-12-26 user: MacBook disk too
    source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 60   # 2026-12-26 user: every process has a hard stop
    /usr/bin/env python3 /Volumes/Seagate/Launchers/github_backup/backup_seagate_to_github.py
    rc=$?
  fi
fi
# Close this script's own Terminal window when it ends (user 2026-12-12: no "[Process completed]" windows left).
MYTTY="$(tty)"
osascript >/dev/null 2>&1 <<APPLESCRIPT &
delay 1
tell application "Terminal"
  repeat with w in windows
    repeat with t in tabs of w
      if tty of t is "$MYTTY" then close w
    end repeat
  end repeat
end tell
APPLESCRIPT
exit $rc
