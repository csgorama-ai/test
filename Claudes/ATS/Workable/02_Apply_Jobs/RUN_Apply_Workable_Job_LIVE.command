#!/bin/zsh
# Mac version of RUN_Apply_Workable_Job_LIVE.bat. No URL: one job per employer until 5 reach Submit. With a URL: that job only.
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/.." || { echo "ERROR: project folder not found"; read -r "?Press Enter to close..." _; exit 1; }
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
echo ""
echo "=== Workable - LIVE apply (submits real applications) ==="
echo "Project: $(pwd)"
echo ""
echo "No URL: one job per employer, skipping employers already tried live, until 5 jobs reach Submit."
echo "A captcha is never solved; that job is recorded and the next employer is tried."
read -r "OK?Type YES to submit real applications: "
if [ "${OK:u}" != "YES" ]; then echo "Cancelled. Nothing done."; read -r -t 30 _; exit 1; fi
if [ -z "$1" ]; then python3 "$HERE/apply_workable_job.py" --submits 5 --live; else python3 "$HERE/apply_workable_job.py" --job "$1" --live; fi
EXITCODE=$?
echo ""
echo "Finished (exit $EXITCODE) at $(date '+%Y-%m-%d %H:%M:%S')."
read -r "?Press Enter to close..." _
exit $EXITCODE
