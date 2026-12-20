#!/bin/zsh
# Mac version of TEST_ONLY_Dry_Run_Oracle_Job.bat. Fills the form for ONE Oracle job and stops before Submit.
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/.." || { echo "ERROR: project folder not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo ""
echo "=== TEST ONLY - Oracle dry run, nothing is submitted ==="
echo "Project: $(pwd)"
echo ""
JOB="$1"
[ -z "$JOB" ] && read -r "JOB?Paste the Oracle job URL (...oraclecloud.com/hcmUI/CandidateExperience/.../job/NNN): "
[ -z "$JOB" ] && { echo "No URL given."; read -r "?Press Enter to close..." _; exit 1; }
python3 "$HERE/apply_oracle_job.py" --job "$JOB"
EXITCODE=$?
echo ""
echo "Finished (exit $EXITCODE) at $(date '+%Y-%m-%d %H:%M:%S')."
read -r "?Press Enter to close..." _
exit $EXITCODE
