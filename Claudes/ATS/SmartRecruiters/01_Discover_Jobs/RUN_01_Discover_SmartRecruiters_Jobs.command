#!/bin/zsh
# Mac version of RUN_01_Discover_SmartRecruiters_Jobs.bat. Lists jobs via the public Posting API.
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/.." || { echo "ERROR: project folder not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo ""
echo "=== SmartRecruiters - discover jobs (public API, applies to nothing) ==="
echo "Project: $(pwd)"
echo ""
python3 01_Discover_Jobs/discover_jobs.py "$@"
EXITCODE=$?
echo ""
echo "Finished (exit $EXITCODE) at $(date '+%Y-%m-%d %H:%M:%S')."
read -r "?Press Enter to close..." _
exit $EXITCODE
