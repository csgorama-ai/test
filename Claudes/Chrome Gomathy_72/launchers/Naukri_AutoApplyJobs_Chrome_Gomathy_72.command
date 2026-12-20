#!/bin/zsh
# Double-click: Naukri auto-apply for Gomathy on a dedicated Chrome profile (remote debugging 9257).
# Mac version of Naukri_AutoApplyJobs_Chrome_Gomathy_72.bat (no Brave fallback). Runs from the Seagate disk.
# First run: log in to Naukri in the Chrome window that opens.
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT" || { echo "ERROR: could not cd to project root"; read -r "?Press Enter to close..." _; exit 1; }

# python.org framework python (same as the LinkedIn daily job: selenium + PyMuPDF installed).
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
export NAUKRI_URL="https://www.naukri.com/mnjuser/homepage"
PROFILE_DIR="$PROJECT_ROOT/chrome_profile"
DEBUG_PORT=9257

mkdir -p "$PROJECT_ROOT/logs_and_reports" "$PROFILE_DIR"
LAUNCH_LOG="$PROJECT_ROOT/logs_and_reports/launcher_$(date '+%Y%m%d_%H%M%S').log"
exec > >(tee -a "$LAUNCH_LOG") 2>&1

echo "Starting Naukri Automation (Gomathy / Chrome)..."
echo "PROJECT_ROOT=$PROJECT_ROOT"
echo "LAUNCH_LOG=$LAUNCH_LOG"
echo "Started at $(date '+%Y-%m-%d %H:%M:%S')"

if [ ! -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ]; then
  echo "ERROR: Google Chrome not found in /Applications."
  read -r "?Press Enter to close..." _; exit 1
fi

echo "Closing any leftover Chrome using this Gomathy profile (avoids file-in-use)..."
pkill -f -- "--user-data-dir=$PROFILE_DIR" 2>/dev/null
sleep 3

port_pid="$(lsof -nP -iTCP:$DEBUG_PORT -sTCP:LISTEN -t 2>/dev/null | head -1)"
if [ -n "$port_pid" ]; then
  echo "ERROR: Another program is already using debug port $DEBUG_PORT:"
  ps -o pid=,command= -p "$port_pid" | cut -c1-160
  read -r "?Press Enter to close..." _; exit 1
fi

echo "Clearing Chrome crash-restore state so \"Restore pages?\" does not appear..."
python3 -u -X utf8 src/prepare_chrome_profile.py "$PROFILE_DIR" || echo "WARNING: prepare_chrome_profile had an error - continuing..."

echo "Running Python script (it opens Chrome and attaches via remote debugging)..."
caffeinate -dims python3 -u -X utf8 src/naukri_apply_jobs.py
EXITCODE=$?

echo "Closing the Gomathy Naukri Chrome window..."
pkill -f -- "--user-data-dir=$PROFILE_DIR" 2>/dev/null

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
