#!/bin/zsh
# Mac version of RUN_01_Generate_Workday_Google_Search_Dashboard.bat. Builds workday_searches.html and opens it.
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/../.." || { echo "ERROR: project folder not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo ""
echo "=== Workday 01 - Google search dashboard ==="
echo "Project: $(pwd)"
echo ""
python3 "$HERE/generate_workday_searches.py" "$@"
EXITCODE=$?
echo ""
echo "Finished (exit $EXITCODE) at $(date '+%Y-%m-%d %H:%M:%S')."
read -r "?Press Enter to close..." _
exit $EXITCODE
