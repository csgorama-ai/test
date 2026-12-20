#!/bin/zsh
# Double-click: Naukri auto-apply for Sandeep (jain35) on a dedicated Firefox profile (Marionette 2828).
# Mac version of Naukri_AutoApplyJobs_ChromeDedicatedProfile_37.bat. Runs from the Seagate disk.
# First run: if Naukri asks, log in once in the Firefox window that opens (credentials are in config).
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT" || { echo "ERROR: could not cd to project root"; read -r "?Press Enter to close..." _; exit 1; }

# python.org framework python (same as the LinkedIn daily job: selenium + PyMuPDF installed).
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
export NAUKRI_URL="https://www.naukri.com/"
PROFILE_DIR="$PROJECT_ROOT/firefox_profile"
MARIONETTE_PORT=2828

mkdir -p "$PROJECT_ROOT/logs_and_reports" "$PROFILE_DIR"
LAUNCH_LOG="$PROJECT_ROOT/logs_and_reports/launcher_$(date '+%Y%m%d_%H%M%S').log"
exec > >(tee -a "$LAUNCH_LOG") 2>&1

echo "Starting Naukri Automation (Sandeep / Firefox)..."
echo "PROJECT_ROOT=$PROJECT_ROOT"
echo "LAUNCH_LOG=$LAUNCH_LOG"
echo "Started at $(date '+%Y-%m-%d %H:%M:%S')"

if [ ! -x /Applications/Firefox.app/Contents/MacOS/firefox ]; then
  echo "ERROR: Mozilla Firefox not found in /Applications."
  read -r "?Press Enter to close..." _; exit 1
fi

echo "Closing any leftover Firefox using this Naukri profile..."
pkill -f -- "-profile $PROFILE_DIR" 2>/dev/null
sleep 3

# Port 2828 is also used by the LinkedIn daily job's Firefox. Never attach to someone else's Firefox.
port_pid="$(lsof -nP -iTCP:$MARIONETTE_PORT -sTCP:LISTEN -t 2>/dev/null | head -1)"
if [ -n "$port_pid" ]; then
  echo "ERROR: Another Firefox is already using automation port $MARIONETTE_PORT:"
  ps -o pid=,command= -p "$port_pid" | cut -c1-160
  echo "This is most likely the LinkedIn job. Let it finish (or close it), then run this again."
  read -r "?Press Enter to close..." _; exit 1
fi

echo "Running Python script (it opens Firefox and attaches via Marionette)..."
caffeinate -dims python3 -u -X utf8 src/naukri_apply_jobs.py
EXITCODE=$?

echo "Closing the Naukri Firefox window..."
pkill -f -- "-profile $PROFILE_DIR" 2>/dev/null

echo ""
echo "Python exit code: $EXITCODE"
echo "Finished at $(date '+%Y-%m-%d %H:%M:%S')"
echo "Full log: $LAUNCH_LOG"
if [ ! -t 0 ]; then
  # Scheduled (launchd) run: no Terminal window to keep open or close.
  exit "$EXITCODE"
fi
if [ "$EXITCODE" -ne 0 ]; then
  echo "Script FAILED. Window stays open so you can read the error."
  read -r "?Press Enter to close..." _
  exit "$EXITCODE"
fi
echo "Script finished successfully. This window closes in 2 minutes (or press Enter)."
read -r -t 120 _
osascript >/dev/null 2>&1 <<'APPLESCRIPT' &
tell application "Terminal"
  if (count of windows) > 0 then
    close front window
  end if
end tell
APPLESCRIPT
exit 0
