#!/bin/zsh
# Mac version of TEST_ONLY_Apply_Script_Dry_Run_Nothing_Is_Submitted.bat. Walks the forms and stops before registration and Submit.
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/../../.." || { echo "ERROR: project folder not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo ""
echo "=== TEST ONLY - Workday apply dry run, nothing is submitted ==="
echo "Project: $(pwd)"
echo ""
read -r "OK?Type DRY to run the test (anything else cancels): "
if [ "${OK:u}" != "DRY" ]; then echo "Cancelled. Nothing done."; read -r -t 30 _; exit 1; fi
caffeinate -dims python3 "$HERE/../apply_workday_jobs.py" "$@"
EXITCODE=$?
echo ""
echo "Finished (exit $EXITCODE) at $(date '+%Y-%m-%d %H:%M:%S')."
read -r "?Press Enter to close..." _
exit $EXITCODE
