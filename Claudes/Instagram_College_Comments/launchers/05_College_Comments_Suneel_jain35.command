#!/bin/zsh
# Double-click: College comments - Suneel Agarwal campaign (Firefox jain35, port 2831)
# Mac version of bin/college_suite_13_placementhub_33.bat. PlacementHub account (Brave on Windows). Campaign: campaigns/suneel_agarwal_2027 (user 2026-12-26).
# Human-speed rules (Claudes/AGENTS.md section 3) are enforced inside the Python code; one Instagram run at a time (lock file).
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CLAUDES_ROOT="$(cd "$PROJECT_ROOT/.." && pwd)"
cd "$PROJECT_ROOT/src" || { echo "ERROR: src folder not found"; read -r "?Press Enter to close..." _; exit 1; }
# python.org framework python (selenium + openai installed), same as the other Mac launchers.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
PROFILE_DIR="$CLAUDES_ROOT/shared/firefox_profile_jain35"   # PlacementHub lane posts as jain35
MARIONETTE_PORT=2831
LOCK_FILE="$CLAUDES_ROOT/shared/ig_run.lock"
mkdir -p "$PROJECT_ROOT/logs_and_reports" "$PROFILE_DIR"
LAUNCH_LOG="$PROJECT_ROOT/logs_and_reports/launcher_suneel_$(date '+%Y%m%d_%H%M%S').log"
exec > >(tee -a "$LAUNCH_LOG") 2>&1
echo "College comments - Suneel Agarwal campaign (Firefox jain35, port 2831)"
echo "PROJECT_ROOT=$PROJECT_ROOT"
echo "PROFILE_DIR=$PROFILE_DIR  (Marionette port $MARIONETTE_PORT)"
echo "LAUNCH_LOG=$LAUNCH_LOG"
echo "Started at $(date '+%Y-%m-%d %H:%M:%S')"
if [ ! -x /Applications/Firefox.app/Contents/MacOS/firefox ]; then
  echo "ERROR: Mozilla Firefox not found in /Applications."
  read -r "?Press Enter to close..." _; exit 1
fi
# One Instagram activity at a time (no parallel requests to the same site).
if [ -f "$LOCK_FILE" ] && kill -0 "$(cat "$LOCK_FILE" 2>/dev/null)" 2>/dev/null; then
  echo "ERROR: another Instagram run is active (PID $(cat "$LOCK_FILE")). Wait for it to finish."
  read -r "?Press Enter to close..." _; exit 1
fi
echo $$ > "$LOCK_FILE"
trap 'rm -f "$LOCK_FILE"' EXIT
if [ ! -f "$PROFILE_DIR/cookies.sqlite" ]; then
  echo "NOTE: this Firefox profile has no Instagram login yet. Run the matching 00_FIRST_TIME_LOGIN launcher first."
fi
echo "Closing any leftover Firefox using this Instagram profile (e.g. the login window)..."
pkill -f -- "-profile $PROFILE_DIR" 2>/dev/null
sleep 3
# Never attach to someone else's Firefox / program on our Marionette port.
port_pid="$(lsof -nP -iTCP:$MARIONETTE_PORT -sTCP:LISTEN -t 2>/dev/null | head -1)"
if [ -n "$port_pid" ]; then
  echo "ERROR: something is already listening on automation port $MARIONETTE_PORT:"
  ps -o pid=,command= -p "$port_pid" | cut -c1-160
  read -r "?Press Enter to close..." _; exit 1
fi
echo "Running Python script (it opens Firefox on this profile and attaches via Marionette)..."
caffeinate -dims python3 -u -X utf8 college_suite_suneel.py "$@"
EXITCODE=$?
echo "Closing this project's Firefox window..."
pkill -f -- "-profile $PROFILE_DIR" 2>/dev/null
echo ""
echo "Python exit code: $EXITCODE  (0 ok, 1 error, 2 stopped by an Instagram block, 3 block cool-down still active)"
echo "Finished at $(date '+%Y-%m-%d %H:%M:%S')"
echo "Full log: $LAUNCH_LOG"
if [ ! -t 0 ]; then
  # Scheduled run: no Terminal window to keep open or close.
  exit "$EXITCODE"
fi
if [ "$EXITCODE" -ne 0 ]; then
  echo "Script did not finish cleanly. Window stays open so you can read the message."
  read -r "?Press Enter to close..." _
  exit "$EXITCODE"
fi
echo "Script finished successfully. This window closes in 2 minutes (or press Enter)."
read -r -t 120 _
exit 0
