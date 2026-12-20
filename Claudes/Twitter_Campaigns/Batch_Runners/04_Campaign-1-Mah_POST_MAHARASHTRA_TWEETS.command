#!/bin/zsh
# Double-click: Twitter Campaigns - Campaign-1-Mah: post to all Maharashtra handles
# Mac version of 04_Campaign-1-Mah_POST_MAHARASHTRA_TWEETS.bat. Posts through the project's own Firefox profile (Marionette 2830).
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT/Python_Scripts" || { echo "ERROR: Python_Scripts not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo "============================================="
echo "  Campaign-1-Mah: post to all Maharashtra handles"
echo "============================================="
caffeinate -dims python3 -u run_state_campaign.py --state Maharashtra --campaign internsafar_merchandiser_navi_mumbai
EXITCODE=$?
echo ""
echo "Python exit code: $EXITCODE  ($(date '+%Y-%m-%d %H:%M:%S'))"
[ ! -t 0 ] && exit "$EXITCODE"   # scheduled run: no window to keep open
if [ "$EXITCODE" -ne 0 ]; then
  read -r "?Script FAILED - press Enter to close..." _
  exit "$EXITCODE"
fi
echo "Script finished. This window closes in 2 minutes (or press Enter)."
read -r -t 120 _
exit 0
