#!/bin/zsh
# Mac version of RUN_00_Import_Saved_Pages_Then_Apply_LIVE.bat. Imports saved search pages, lists new companies' jobs, applies (limits from config/settings.json).
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/../.." || { echo "ERROR: project folder not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo ""
echo "=== Workday - full pipeline LIVE (import saved pages, then apply) ==="
echo "Project: $(pwd)"
echo ""
read -r "OK?This SUBMITS real applications. Type YES to continue: "
if [ "${OK:u}" != "YES" ]; then echo "Cancelled. Nothing done."; read -r -t 30 _; exit 1; fi
caffeinate -dims python3 "$HERE/run_full_pipeline.py" "$@"
EXITCODE=$?
echo ""
echo "Finished (exit $EXITCODE) at $(date '+%Y-%m-%d %H:%M:%S')."
read -r "?Press Enter to close..." _
exit $EXITCODE
