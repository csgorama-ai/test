#!/bin/zsh
# Scheduled ATS Workday pull (called by launchd via Terminal, daily 04:30). Applies to nothing.
# Brave search for new companies (5 searches max, 7-day repeat rule) + refresh of known companies via the
# Workday API, oldest-refreshed first. HARD STOP after MAX_MINUTES: everything found so far is already saved
# (each company is committed as it finishes), and the next run continues with the companies not reached.
PROJECT="/Volumes/Seagate/Claudes/ATS"
MAX_MINUTES=45   # ends by 05:15, well before the 06:00 Twitter run
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"

LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_ats_pull.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "ATS job pull" "/Volumes/Seagate/Claudes/ATS/data/brave_profile" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') scheduled ATS pull (hard stop ${MAX_MINUTES} min)"

cd "$PROJECT" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
if pgrep -f 'run_full_pipeline.py|pull_new_jobs.py' >/dev/null; then
  echo "SKIPPED: an ATS run or pull is already running."
  exit 0
fi
DB=data/ats_workday.db
start_iso="$(date '+%Y-%m-%dT%H:%M:%S')"
sites_before="$(sqlite3 $DB "select count(*) from workday_sites")"

caffeinate -dims python3 -u Workday/00_Pull_New_Jobs/pull_new_jobs.py &
PULL_PID=$!
elapsed=0
while kill -0 "$PULL_PID" 2>/dev/null; do
  if [ "$elapsed" -ge $((MAX_MINUTES * 60)) ]; then
    echo "$(date '+%H:%M:%S') HARD STOP after ${MAX_MINUTES} min - stopping the pull (progress is saved)."
    pkill -f "Workday/00_Pull_New_Jobs/pull_new_jobs.py"; pkill -f "import_workday_sites.py"; pkill -f "run_searches_in_brave.py"
    sleep 5
    break
  fi
  sleep 10
  elapsed=$((elapsed + 10))
done
wait "$PULL_PID" 2>/dev/null
rc=$?

new_sites=$(( $(sqlite3 $DB "select count(*) from workday_sites") - sites_before ))
new_jobs="$(sqlite3 $DB "select count(*) from workday_jobs where status='pending' and status_at >= '$start_iso'")"
refreshed="$(sqlite3 $DB "select count(*) from workday_sites where expanded_at >= '$start_iso'")"
usable="$(sqlite3 $DB "select count(*) from workday_sites where apply_mode not in ('captcha','invalid')")"
pending="$(sqlite3 $DB "select count(*) from workday_jobs where status='pending'")"
stopped=""; [ "$elapsed" -ge $((MAX_MINUTES * 60)) ] && stopped=" (hard stop at ${MAX_MINUTES} min)"
msg="New companies: $new_sites | new jobs: $new_jobs | companies refreshed: $refreshed of $usable$stopped | pending jobs: $pending"
echo "$(date '+%Y-%m-%d %H:%M:%S') pull finished: $msg"
python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify('Workday job pull finished (scheduled 04:30)', sys.argv[1], tags='inbox_tray')" "$msg"
exit 0
