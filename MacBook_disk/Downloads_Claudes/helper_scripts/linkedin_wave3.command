#!/bin/zsh
# Started by launchd via Terminal (background jobs cannot read ~/Downloads; Terminal can).
# Waits (up to 90 min) while the morning Instagram campaign runs - one automation at a time.
for i in $(seq 1 90); do
  pgrep -f 'scheduled_instagram.sh|college_suite' >/dev/null || break
  [ $((i % 15)) -eq 1 ] && echo "$(date '+%H:%M') waiting for the Instagram run..." >> "/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79/logs/launchd_wave3.out.log"
  sleep 60
done
# 2026-12-23 (user): wait for the internet; skip this run if its Firefox profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "LinkedIn Easy Apply" "/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79/firefox_user_data" \
  >> "/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79/logs/launchd_wave3.out.log" 2>&1 || exit 0
cd "/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79" || exit 1
/bin/zsh "/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79/src/run_single_wave.sh" 3 >> "/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79/logs/launchd_wave3.out.log" 2>> "/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79/logs/launchd_wave3.err.log"
rc=$?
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
