#!/bin/zsh
# Mac version of RUN_03_Apply_To_Pending_Workday_Jobs_LIVE.bat. Registers if needed and submits (limits from config/settings.json).
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/../.." || { echo "ERROR: project folder not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo ""
echo "=== Workday 03 - apply to pending jobs LIVE ==="
echo "Project: $(pwd)"
echo ""
read -r "OK?This SUBMITS real applications. Type YES to continue: "
if [ "${OK:u}" != "YES" ]; then echo "Cancelled. Nothing done."; read -r -t 30 _; exit 1; fi
caffeinate -dims python3 "$HERE/apply_workday_jobs.py" --live "$@"
EXITCODE=$?
echo ""
echo "Finished (exit $EXITCODE) at $(date '+%Y-%m-%d %H:%M:%S')."
read -r "?Press Enter to close..." _
exit $EXITCODE
