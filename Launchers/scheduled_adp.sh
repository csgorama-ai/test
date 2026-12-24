#!/bin/zsh
# ADP run. Usage: scheduled_adp.sh pull|apply [max_jobs]   (default max 15)
#   pull  - refresh the ADP career-site list + open jobs -> ADP/data/links_pulled.txt   (launchd daily 02:00)
#   apply - finish applications ADP reported incomplete, then apply to pulled links      (launchd daily 17:35)
#           80 min hard stop in total, so Breezy (18:00) waits at most ~1 h.
# Human speed (Claudes/AGENTS.md section 3) is built into the Python scripts (ATS/shared/human.py).
# apply waits for any Twitter / LinkedIn / Naukri / Workday / Breezy run still going (one automation at a time).
# ntfy (topic sandeep-macbook-claudes) at start and finish.
PROJECT="/Volumes/Seagate/Claudes/ATS"
MODE="${1:-apply}"
MAX_JOBS="${2:-15}"
APPLY_MINUTES=30            # 2026-12-20 user: hard stop 30 min (was 80)
case "$MODE" in pull|apply) ;; *) echo "usage: $0 pull|apply [max_jobs]"; exit 2 ;; esac
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"

LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_adp.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "ADP run" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') ADP $MODE (max $MAX_JOBS)"

ntfy() {  # $1 = title, $2 = message, $3 = tags
  ( cd "$PROJECT" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )   # subshell: must not change the caller's folder
}

MAX_WAIT_MIN=60
busy() {
  pgrep -f 'college_suite_karwaan.py|college_suite_event.py' >/dev/null && { echo "an Instagram event campaign"; return 0; }
  pgrep -f 'run_other_states_campaign.py' >/dev/null && { echo "the Twitter run"; return 0; }
  pgrep -f 'run_easy_apply_firefox.py' >/dev/null && { echo "LinkedIn daily job"; return 0; }
  pgrep -f 'run_double_prove_cycles.sh' >/dev/null && { echo "LinkedIn daily job"; return 0; }
  pgrep -f 'src/naukri_apply_jobs.py' >/dev/null && { echo "a Naukri run"; return 0; }
  pgrep -f 'run_full_pipeline.py' >/dev/null && { echo "the Workday run"; return 0; }
  pgrep -f 'pull_new_jobs.py' >/dev/null && { echo "the ATS job pull"; return 0; }
  pgrep -f 'apply_breezy_job.py|pull_breezy_jobs.py' >/dev/null && { echo "a Breezy run"; return 0; }
  pgrep -f 'apply_teamtailor_job.py|apply_manatal_job.py|apply_zoho_job.py|apply_phenom_job.py' >/dev/null && { echo "another guest-form ATS run"; return 0; }
  return 1
}
# 2026-12-12 user: while the Karwaan Instagram campaign runs, scheduled jobs are not run (today only; nothing else changes).
pgrep -f 'college_suite_karwaan.py|Run_Karwaan_Jaipur_Campaign|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run today: Instagram event campaign running (user request)"; exit 0; }
waited=0
[ "$MODE" = "pull" ] || while what="$(busy)"; do
  if [ "$waited" -ge "$MAX_WAIT_MIN" ]; then
    echo "SKIPPED: $what still running after ${MAX_WAIT_MIN} min."
    ntfy "ADP run SKIPPED" "Another job ($what) was still running after ${MAX_WAIT_MIN} min." warning
    exit 1
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60
  waited=$((waited + 1))
done
[ "$waited" -gt 0 ] && echo "$(date '+%H:%M') other job finished after ${waited} min; starting."

cd "$PROJECT/ADP" || { echo "ERROR: $PROJECT/ADP not found (Seagate connected?)"; exit 1; }
count_applied() { grep -c '"status": "applied"' data/apply_results.jsonl 2>/dev/null || echo 0; }

if [ "$MODE" = "pull" ]; then
  caffeinate -i python3 -u 01_Pull_Jobs/pull_adp_jobs.py --max-pages 10 --max-sites 120
  rc=$?
  links="$(grep -c . data/links_pulled.txt 2>/dev/null || echo 0)"
  sites="$(grep -c . data/companies.txt 2>/dev/null || echo 0)"
  echo "$(date '+%Y-%m-%d %H:%M:%S') ADP pull finished, exit $rc: $sites career sites, $links new links"
  ntfy "ADP job pull done" "$sites ADP career sites known, $links new matching job links ready for the 17:35 apply run (exit $rc)." mag
  exit "$rc"
fi

RUN_START="$(date +%Y-%m-%dT%H:%M:%S)"   # 2026-12-18: counts for the Telegram are taken from here
before="$(count_applied)"
links="$(grep -c . data/links_pulled.txt 2>/dev/null || echo 0)"
ntfy "ADP run started" "Finishing applications ADP reported incomplete, then up to $MAX_JOBS new jobs ($links links available). Hard stop ${APPLY_MINUTES} min." rocket
t0=$(date +%s)
# 1. applications ADP emailed about as incomplete (resumed, not started again); at most 20 min
caffeinate -dims python3 -u 03_Followup_Incomplete/followup_incomplete.py --days 3 --live --hard-stop-minutes 15
# 2. new jobs, in the time that is left
used=$(( ($(date +%s) - t0) / 60 ))
left=$(( APPLY_MINUTES - used ))
rc=0
if [ "$left" -gt 5 ]; then
  caffeinate -dims python3 -u 02_Apply_Jobs/apply_adp_job.py --links-file data/links_pulled.txt --max "$MAX_JOBS" --live --hard-stop-minutes "$left"
  rc=$?
else
  echo "no time left for new jobs (follow-up used ${used} min)"
fi
after="$(count_applied)"
summary="$(tail -1 logs/*/run.log(Nom[1]) 2>/dev/null | cut -c1-900)"
echo "$(date '+%Y-%m-%d %H:%M:%S') ADP run finished, exit $rc, applied this run: $((after - before)) (total $after)"
# 2026-12-18 user: Telegram = ONLY submitted / failed counts (details: failure report 09:00)
read sub fai <<< "$(python3 /Volumes/Seagate/Launchers/job_counts.py "$RUN_START" data/apply_results.jsonl)"
ntfy "ADP: ${sub:-0} submitted, ${fai:-0} failed" "" white_check_mark
exit "$rc"
