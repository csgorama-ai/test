#!/bin/zsh
# Mac version of RUN_Apply_SuccessFactors_Job_LIVE.bat. Applies to ONE SuccessFactors job URL.
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/.." || { echo "ERROR: project folder not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo ""
echo "=== SAP SuccessFactors - LIVE apply (submits a real application) ==="
echo "Project: $(pwd)"
echo ""
JOB="$1"
[ -z "$JOB" ] && read -r "JOB?Paste the job URL: "
[ -z "$JOB" ] && { echo "No URL given."; read -r "?Press Enter to close..." _; exit 1; }
read -r "OK?Type YES to submit an application to this job: "
if [ "${OK:u}" != "YES" ]; then echo "Cancelled. Nothing done."; read -r -t 30 _; exit 1; fi
python3 "$HERE/apply_sf_job.py" --job "$JOB" --live
EXITCODE=$?
echo ""
echo "Finished (exit $EXITCODE) at $(date '+%Y-%m-%d %H:%M:%S')."
read -r "?Press Enter to close..." _
exit $EXITCODE
