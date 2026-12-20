#!/bin/zsh
# Double-click: College competition comments - Internsafar account (Brave, port 9227)
# Mac version of bin/college_suite_edge_14_internsafar_competition_44.bat. Internsafar account runs the PlacementHub competition campaign (shared campaign DB).
# Human-speed rules (Claudes/AGENTS.md section 3) are enforced inside the Python code; one Instagram run at a time (lock file).
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CLAUDES_ROOT="$(cd "$PROJECT_ROOT/.." && pwd)"
cd "$PROJECT_ROOT/src" || { echo "ERROR: src folder not found"; read -r "?Press Enter to close..." _; exit 1; }
# python.org framework python (selenium + openai installed), same as the other Mac launchers.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
PROFILE_DIR="$HOME/Downloads/Claudes/Instagram_Internsafar/brave_profile"   # internal disk since 2026-12-16;   # Internsafar uses Brave (2026-12-10)
MARIONETTE_PORT=9227   # Brave remote-debugging port (name kept from the Firefox launchers)
LOCK_FILE="$CLAUDES_ROOT/shared/ig_run.lock"
mkdir -p "$PROJECT_ROOT/logs_and_reports" "$PROFILE_DIR"
LAUNCH_LOG="$PROJECT_ROOT/logs_and_reports/launcher_internsafar_competition_$(date '+%Y%m%d_%H%M%S').log"
exec > >(tee -a "$LAUNCH_LOG") 2>&1
echo "College competition comments - Internsafar account (Brave, port 9227)"
echo "PROJECT_ROOT=$PROJECT_ROOT"
echo "PROFILE_DIR=$PROFILE_DIR  (Marionette port $MARIONETTE_PORT)"
echo "LAUNCH_LOG=$LAUNCH_LOG"
echo "Started at $(date '+%Y-%m-%d %H:%M:%S')"
if [ ! -x "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser" ]; then
  echo "ERROR: Brave Browser not found in /Applications."
  read -r "?Press Enter to close..." _; exit 1
fi
# One Instagram activity at a time (no parallel requests to the same site).
if [ -f "$LOCK_FILE" ] && kill -0 "$(cat "$LOCK_FILE" 2>/dev/null)" 2>/dev/null; then
  echo "ERROR: another Instagram run is active (PID $(cat "$LOCK_FILE")). Wait for it to finish."
  read -r "?Press Enter to close..." _; exit 1
fi
echo $$ > "$LOCK_FILE"
trap 'rm -f "$LOCK_FILE"' EXIT
if [ ! -f "$PROFILE_DIR/Default/Cookies" ]; then
  echo "NOTE: this Firefox profile has no Instagram login yet. Run the matching 00_FIRST_TIME_LOGIN launcher first."
fi
echo "Closing any leftover Brave using this Instagram profile (e.g. the login window)..."
pkill -f -- "--user-data-dir=$PROFILE_DIR" 2>/dev/null
sleep 3
# Never attach to someone else's Firefox / program on our Marionette port.
port_pid="$(lsof -nP -iTCP:$MARIONETTE_PORT -sTCP:LISTEN -t 2>/dev/null | head -1)"
if [ -n "$port_pid" ]; then
  echo "ERROR: something is already listening on automation port $MARIONETTE_PORT:"
  ps -o pid=,command= -p "$port_pid" | cut -c1-160
  read -r "?Press Enter to close..." _; exit 1
fi
echo "Running Python script (it opens Brave on this profile and attaches via remote debugging)..."
caffeinate -dims python3 -u -X utf8 college_suite_edge_competition.py "$@"
EXITCODE=$?
echo "Closing this project's Brave window..."
pkill -f -- "--user-data-dir=$PROFILE_DIR" 2>/dev/null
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
