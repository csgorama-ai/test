#!/bin/zsh
# Double-click ONCE: open the PlacementHub Firefox profile at instagram.com so you can log in by hand.
# This does NOT run any automation. Log in (and finish any 2FA / "confirm it's you" step) yourself, then quit Firefox (Cmd+Q).
# The login is kept in the profile folder, so later runs need no sign-in. Keep sign-ins to at most 4 per hour.
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CLAUDES_ROOT="$(cd "$PROJECT_ROOT/.." && pwd)"
PROFILE_DIR="$PROJECT_ROOT/firefox_profile_placementhub"
MARIONETTE_PORT=2832
FIREFOX="/Applications/Firefox.app/Contents/MacOS/firefox"
LOCK_FILE="$CLAUDES_ROOT/shared/ig_run.lock"
echo "First-time Instagram login: PlacementHub"
echo "Profile: $PROFILE_DIR"
if [ ! -x "$FIREFOX" ]; then
  echo "ERROR: Mozilla Firefox not found in /Applications."
  read -r "?Press Enter to close..." _; exit 1
fi
if [ -f "$LOCK_FILE" ] && kill -0 "$(cat "$LOCK_FILE" 2>/dev/null)" 2>/dev/null; then
  echo "ERROR: an Instagram run is active (PID $(cat "$LOCK_FILE")). Wait for it to finish."
  read -r "?Press Enter to close..." _; exit 1
fi
if pgrep -f -- "-profile $PROFILE_DIR" >/dev/null 2>&1; then
  echo "This profile's Firefox is already open - use that window to log in."
  read -r "?Press Enter to close..." _; exit 0
fi
mkdir -p "$PROFILE_DIR"
# Pin Marionette to this project's port (same user.js the automation writes) so the profile is ready for the runs.
USER_JS="$PROFILE_DIR/user.js"
touch "$USER_JS"
grep -v 'marionette.port' "$USER_JS" > "$USER_JS.tmp"
echo 'user_pref("marionette.port", 2832);' >> "$USER_JS.tmp"
echo 'user_pref("signon.rememberSignons", false);' >> "$USER_JS.tmp"
mv "$USER_JS.tmp" "$USER_JS"
nohup "$FIREFOX" -marionette -no-remote -profile "$PROFILE_DIR" "https://www.instagram.com/accounts/login/" >/dev/null 2>&1 &
echo ""
echo "Firefox is opening. Log in to Instagram as PlacementHub in that window."
echo "When you see your home feed, quit Firefox (Cmd+Q). Then use the run launchers."
sleep 5
exit 0
