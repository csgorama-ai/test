#!/bin/zsh
# Run ONCE: open the Internsafar (internsafar2026) Microsoft Edge profile at instagram.com so you can log in by hand.
# Internsafar uses Edge on the Mac (as on Windows; user choice 2026-12-09). PlacementHub / jain35 stay on Firefox.
# This does NOT run any automation. Log in (and finish any 2FA / "confirm it's you" step) yourself, then quit Edge (Cmd+Q).
# The login is kept in the profile folder, so later runs need no sign-in. Keep sign-ins to at most 4 per hour.
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CLAUDES_ROOT="$(cd "$PROJECT_ROOT/.." && pwd)"
PROFILE_DIR="$PROJECT_ROOT/edge_profile_internsafar"
EDGE="/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
LOCK_FILE="$CLAUDES_ROOT/shared/ig_run.lock"
echo "First-time Instagram login: Internsafar (internsafar2026) in Microsoft Edge"
echo "Profile: $PROFILE_DIR"
if [ ! -x "$EDGE" ]; then
  echo "ERROR: Microsoft Edge not found in /Applications."
  read -r "?Press Enter to close..." _; exit 1
fi
if [ -f "$LOCK_FILE" ] && kill -0 "$(cat "$LOCK_FILE" 2>/dev/null)" 2>/dev/null; then
  echo "ERROR: an Instagram run is active (PID $(cat "$LOCK_FILE")). Wait for it to finish."
  read -r "?Press Enter to close..." _; exit 1
fi
if pgrep -f -- "--user-data-dir=$PROFILE_DIR" >/dev/null 2>&1; then
  echo "This profile's Edge is already open - use that window to log in."
  exit 0
fi
mkdir -p "$PROFILE_DIR"
# Own profile folder = a separate Edge instance; your personal Edge is not touched.
nohup "$EDGE" --user-data-dir="$PROFILE_DIR" --no-first-run --no-default-browser-check \
  "https://www.instagram.com/accounts/login/" >/dev/null 2>&1 &
echo ""
echo "Edge is opening. Log in to Instagram as internsafar2026 in that window."
echo "When you see your home feed, quit Edge (Cmd+Q). Then use the run launchers."
sleep 5
exit 0
