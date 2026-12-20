#!/bin/zsh
# Run ONCE: open the Internsafar (internsafar2026) Brave profile at instagram.com so you can log in by hand.
# Internsafar moves from Edge to Brave (user, 2026-12-10): jain35 stays on Firefox, so the two accounts use
# different browsers. Own profile folder = a separate Brave instance; your personal Brave is not touched.
# This does NOT run any automation. Log in yourself (save the password in Brave if you like), then quit Brave (Cmd+Q).
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CLAUDES_ROOT="$(cd "$PROJECT_ROOT/.." && pwd)"
PROFILE_DIR="$HOME/Downloads/Claudes/Instagram_Internsafar/brave_profile"   # internal disk since 2026-12-16;
BRAVE="/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
LOCK_FILE="$CLAUDES_ROOT/shared/ig_run.lock"
echo "First-time Instagram login: Internsafar (internsafar2026) in Brave"
echo "Profile: $PROFILE_DIR"
if [ ! -x "$BRAVE" ]; then
  echo "ERROR: Brave Browser not found in /Applications."
  read -r "?Press Enter to close..." _; exit 1
fi
if [ -f "$LOCK_FILE" ] && kill -0 "$(cat "$LOCK_FILE" 2>/dev/null)" 2>/dev/null; then
  echo "ERROR: an Instagram run is active (PID $(cat "$LOCK_FILE")). Wait for it to finish."
  read -r "?Press Enter to close..." _; exit 1
fi
if pgrep -f -- "--user-data-dir=$PROFILE_DIR" >/dev/null 2>&1; then
  echo "This profile's Brave is already open - use that window to log in."
  exit 0
fi
mkdir -p "$PROFILE_DIR"
nohup "$BRAVE" --user-data-dir="$PROFILE_DIR" --no-first-run --no-default-browser-check \
  "https://www.instagram.com/accounts/login/" >/dev/null 2>&1 &
echo ""
echo "Brave is opening. Log in to Instagram as internsafar2026 in that window."
echo "When you see your home feed, quit Brave (Cmd+Q)."
sleep 5
exit 0
