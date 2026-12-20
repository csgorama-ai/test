#!/bin/zsh
# Mac version of RUN_02_Import_Workday_Sites_From_Google_HTML_Files.bat. Parses saved Workday-Search*.html pages and lists each new site's jobs.
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/../.." || { echo "ERROR: project folder not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo ""
echo "=== Workday 02 - import saved search pages ==="
echo "Project: $(pwd)"
echo ""
python3 "$HERE/import_workday_sites.py" --expand "$@"
EXITCODE=$?
echo ""
echo "Finished (exit $EXITCODE) at $(date '+%Y-%m-%d %H:%M:%S')."
read -r "?Press Enter to close..." _
exit $EXITCODE
