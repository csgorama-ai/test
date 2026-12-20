#!/bin/zsh
# Double-click: post ONE plain test tweet (no @handles, no campaign database changes).
# Uses the project's own Firefox profile (Marionette 2830). Log in to X in that window first.
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT/Python_Scripts" || { echo "ERROR: Python_Scripts not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo "============================================="
echo "  Twitter Campaigns - TEST TWEET"
echo "  Posts one real tweet with no @handles."
echo "============================================="
python3 -u post_test_tweet.py --dry-run
echo ""
read -r "?Post this tweet now? Type YES and press Enter (anything else cancels): " ans
if [ "$ans" != "YES" ]; then
  echo "Cancelled. Nothing posted."
  read -r -t 30 _
  exit 0
fi
caffeinate -dims python3 -u post_test_tweet.py
EXITCODE=$?
echo ""
echo "Python exit code: $EXITCODE  ($(date '+%Y-%m-%d %H:%M:%S'))"
echo "Screenshots: $PROJECT_ROOT/logs/screenshots  |  Log: $PROJECT_ROOT/logs/campaign.log"
read -r "?Press Enter to close..." _
exit "$EXITCODE"
