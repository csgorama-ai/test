#!/bin/zsh
# Double-click: post ONE real InternSafar internship tweet (cascade-to-colleges campaign, next due handles).
# Shows a preview first (nothing posted), then asks you to type YES before posting.
# Uses the project's own Firefox profile (Marionette 2830). Log in to X in that window first.
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT/Python_Scripts" || { echo "ERROR: Python_Scripts not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
CAMPAIGN="internsafar_cascade_to_colleges"
echo "============================================="
echo "  InternSafar - post ONE internship tweet"
echo "  Campaign: $CAMPAIGN"
echo "============================================="
echo "PREVIEW (nothing is posted yet):"
python3 -u run_other_states_campaign.py --campaign "$CAMPAIGN" --max 1 --dry-run
echo ""
echo "Note: the real post may use a different prepared wording than the preview."
read -r "?Post ONE internship tweet now? Type YES and press Enter (anything else cancels): " ans
if [ "$ans" != "YES" ]; then
  echo "Cancelled. Nothing posted."
  read -r -t 30 _
  exit 0
fi
caffeinate -dims python3 -u run_other_states_campaign.py --campaign "$CAMPAIGN" --max 1
EXITCODE=$?
echo ""
echo "Python exit code: $EXITCODE  ($(date '+%Y-%m-%d %H:%M:%S'))"
echo "Screenshots: $PROJECT_ROOT/logs/screenshots  |  Log: $PROJECT_ROOT/logs/campaign.log"
read -r "?Press Enter to close..." _
exit "$EXITCODE"
