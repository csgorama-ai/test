#!/bin/zsh
# Double-click: Twitter Campaigns - Amazon complaint tweet (@AmazonHelp @amazonIN)
# Mac version of 07_Amazon_Complaint_POST_TWEET_29.bat. Posts through the project's own Firefox profile (Marionette 2830).
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT/Python_Scripts" || { echo "ERROR: Python_Scripts not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo "============================================="
echo "  Amazon complaint tweet (@AmazonHelp @amazonIN)"
echo "============================================="
caffeinate -dims python3 -u post_amazon_complaint_tweet.py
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
