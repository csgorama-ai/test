#!/bin/zsh
# Mac version of RUN_01B_Search_In_Brave_And_Save_Results.bat. Needs the Brave browser (not installed on this Mac).
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/../.." || { echo "ERROR: project folder not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo ""
echo "=== Workday 01B - search in Brave and save results ==="
echo "Project: $(pwd)"
echo ""
python3 "$HERE/run_searches_in_brave.py" "$@"
EXITCODE=$?
echo ""
echo "Finished (exit $EXITCODE) at $(date '+%Y-%m-%d %H:%M:%S')."
read -r "?Press Enter to close..." _
exit $EXITCODE
