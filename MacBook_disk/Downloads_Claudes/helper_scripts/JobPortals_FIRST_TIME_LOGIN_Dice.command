#!/bin/zsh
# One-time manual sign-in to Dice in the Dice script's own Chrome profile (JobPortals/profiles/dice).
# Dice's sign-in page has a Google reCAPTCHA, which the scripts never solve - so you sign in here once,
# tick "keep me signed in" if offered, then close the window. The daily Dice run reuses this session.
# Use jainsandeep729@gmail.com (or create the free Dice profile with it if you have none).
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROFILE_DIR="$PROJECT_ROOT/profiles/dice"
mkdir -p "$PROFILE_DIR"
if pgrep -f -- "--user-data-dir=$PROFILE_DIR" >/dev/null; then
  echo "The Dice profile is already open (a script may be using it). Close it first."
  read -r "?Press Enter to close..." _; exit 1
fi
echo "Opening Dice sign-in in the Dice profile: $PROFILE_DIR"
open -na "Google Chrome" --args --user-data-dir="$PROFILE_DIR" --no-first-run "https://www.dice.com/dashboard/login"
echo "Sign in, then close that Chrome window. This window closes in 10 s."
sleep 10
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
