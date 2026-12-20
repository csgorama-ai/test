#!/bin/zsh
# Mac version of TEST_ONLY_Dry_Run_Workable_Job.bat. Same job choice as LIVE; fills each form and stops before Submit.
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/.." || { echo "ERROR: project folder not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo ""
echo "=== TEST ONLY - Workable dry run, nothing is submitted ==="
echo "Project: $(pwd)"
echo ""
if [ -z "$1" ]; then python3 "$HERE/apply_workable_job.py" --submits 5; else python3 "$HERE/apply_workable_job.py" --job "$1"; fi
EXITCODE=$?
echo ""
echo "Finished (exit $EXITCODE) at $(date '+%Y-%m-%d %H:%M:%S')."
read -r "?Press Enter to close..." _
exit $EXITCODE
