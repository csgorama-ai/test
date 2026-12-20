#!/bin/zsh
# Double-click: Twitter Campaigns - Campaign-2: prepare wordings in advance (HeyRoute, then NVIDIA)
# Mac version of 06_Campaign-2-NonMah_PREPARE_WORDINGS.bat. Posts through the project's own Firefox profile (Marionette 2830).
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT/Python_Scripts" || { echo "ERROR: Python_Scripts not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo "============================================="
echo "  Campaign-2: prepare wordings in advance (HeyRoute, then NVIDIA)"
echo "============================================="
caffeinate -dims python3 -u prepare_wordings.py --campaign internsafar_cascade_to_colleges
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
