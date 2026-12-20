#!/bin/zsh
# Double-click ONCE: opens the bot's own Brave (profile brave_profile_appkiaawaz, port 9230) on the X login page.
# Sandeep logs in to @AppKiAawaz by hand (no automation), then closes the window. Brave keeps the login for the daily
# MSEDCL complaint tweet (Python_Scripts/post_msedcl_complaint.py). The personal Brave is not touched.
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROFILE="$HOME/Downloads/Claudes/Twitter_AppKiAawaz/brave_profile"   # internal disk (Brave froze on the Seagate disk)
BRAVE="/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
mkdir -p "$PROFILE"
if pgrep -f -- "--user-data-dir=$PROFILE" >/dev/null; then
  echo "The bot's Brave is already open - log in there."
else
  "$BRAVE" --remote-debugging-port=9230 "--user-data-dir=$PROFILE" --no-first-run --no-default-browser-check \
    "https://x.com/i/flow/login" >/dev/null 2>&1 &
fi
echo ""
echo "A separate Brave window opened on the X login page."
echo "1. Log in as @AppKiAawaz (email csgorama@gmail.com) by hand."
echo "2. When the X home page shows, quit that Brave window (Cmd+Q in that window)."
echo ""
read -r "?Press Enter here when you have logged in and closed it..." _
