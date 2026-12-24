#!/bin/zsh
# Breezy HR run. Usage: scheduled_breezy.sh pull|apply|all [max_jobs]   (default: all 60)
#   pull  - refresh the company list + job lists -> BreezyHR/data/links_pulled.txt  (launchd daily 03:00)
#   apply - apply to the pulled links, up to max_jobs                            (launchd daily 18:00)
#   all   - both, one after the other
# apply waits for any Twitter / LinkedIn / Naukri / ATS run still going, so only one browser automation runs at a time.
# ntfy (topic sandeep-macbook-claudes) at start and finish.
PROJECT="/Volumes/Seagate/Claudes/ATS"
MODE="${1:-all}"
MAX_JOBS="${2:-60}"
case "$MODE" in pull|apply|all) ;; *) echo "usage: $0 pull|apply|all [max_jobs]"; exit 2 ;; esac
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"

LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_breezy.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Breezy run" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') Breezy HR $MODE (max $MAX_JOBS)"

ntfy() {  # $1 = title, $2 = message, $3 = tags
  ( cd "$PROJECT" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )   # subshell: must not change the caller's folder
}

MAX_WAIT_MIN=120
# Apply stops cleanly between jobs after 165 min (18:00 run ends by ~20:55, before the 21:00 Instagram run).
busy() {
  pgrep -f 'college_suite_karwaan.py|college_suite_event.py' >/dev/null && { echo "an Instagram event campaign"; return 0; }
  pgrep -f 'run_other_states_campaign.py' >/dev/null && { echo "the Twitter run"; return 0; }
  pgrep -f 'run_easy_apply_firefox.py' >/dev/null && { echo "LinkedIn daily job"; return 0; }
  pgrep -f 'run_double_prove_cycles.sh' >/dev/null && { echo "LinkedIn daily job"; return 0; }
  pgrep -f 'src/naukri_apply_jobs.py' >/dev/null && { echo "a Naukri run"; return 0; }
  pgrep -f 'run_full_pipeline.py' >/dev/null && { echo "another ATS run"; return 0; }
  pgrep -f 'pull_new_jobs.py' >/dev/null && { echo "the ATS job pull"; return 0; }
  pgrep -f 'apply_teamtailor_job.py|apply_manatal_job.py|apply_zoho_job.py|apply_phenom_job.py' >/dev/null && { echo "another guest-form ATS run"; return 0; }
  pgrep -f 'apply_adp_job.py|pull_adp_jobs.py|followup_incomplete.py' >/dev/null && { echo "an ADP run"; return 0; }
  return 1
}
# 2026-12-12 user: while the Karwaan Instagram campaign runs, scheduled jobs are not run (today only; nothing else changes).
pgrep -f 'college_suite_karwaan.py|Run_Karwaan_Jaipur_Campaign|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run today: Instagram event campaign running (user request)"; exit 0; }
waited=0
[ "$MODE" = "pull" ] || while what="$(busy)"; do
  if [ "$waited" -ge "$MAX_WAIT_MIN" ]; then
    echo "SKIPPED: $what still running after ${MAX_WAIT_MIN} min."
    ntfy "Breezy run SKIPPED" "Another job ($what) was still running after ${MAX_WAIT_MIN} min." warning
    exit 1
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60
  waited=$((waited + 1))
done
[ "$waited" -gt 0 ] && echo "$(date '+%H:%M') other job finished after ${waited} min; starting."

cd "$PROJECT/BreezyHR" || { echo "ERROR: $PROJECT/BreezyHR not found (Seagate connected?)"; exit 1; }
count_applied() { grep -c '"live": true.*"status": "applied"' data/apply_results.jsonl 2>/dev/null || echo 0; }
RUN_START="$(date +%Y-%m-%dT%H:%M:%S)"   # 2026-12-18: counts for the Telegram are taken from here
before="$(count_applied)"
# 1. refresh jobs (Internet Archive company list grows each run; job lists re-read every time)
if [ "$MODE" != "apply" ] && [ -z "$SKIP_PULL" ]; then
  caffeinate -i python3 -u 01_Pull_Jobs/pull_breezy_jobs.py --max-pages 40
  prc=$?
  links="$(grep -c . data/links_pulled.txt 2>/dev/null || echo 0)"
  companies="$(grep -c . data/companies.txt 2>/dev/null || echo 0)"
  echo "$(date '+%Y-%m-%d %H:%M:%S') Breezy pull finished, exit $prc: $companies companies, $links new links"
  if [ "$MODE" = "pull" ]; then
    ntfy "Breezy job pull done" "$companies companies, $links new matching job links ready for the 18:00 apply run (exit $prc)." mag
    exit "$prc"
  fi
fi
links="$(grep -c . data/links_pulled.txt 2>/dev/null || echo 0)"
ntfy "Breezy run started" "$links new matching job links; applying to up to $MAX_JOBS." rocket
# 2. apply
caffeinate -dims python3 -u 02_Apply_Jobs/apply_breezy_job.py --links-file data/links_pulled.txt --max "$MAX_JOBS" --live --hard-stop-minutes "${HARD_STOP_MIN:-30}"   # 2026-12-20 user: 30 min (was 165)
rc=$?
# 3. complete applications that wait for the emailed verification code (some companies), after the mails arrive
sleep 300
caffeinate -i python3 -u 03_Verify_Applications/verify_breezy_applications.py --days 3
after="$(count_applied)"
summary="$(tail -1 logs/*/run.log(Nom[1]) 2>/dev/null | cut -c1-900)"
echo "$(date '+%Y-%m-%d %H:%M:%S') Breezy run finished, exit $rc, applied this run: $((after - before)) (total $after)"
# 2026-12-18 user: Telegram = ONLY submitted / failed counts (details: failure report 09:00)
read sub fai <<< "$(python3 /Volumes/Seagate/Launchers/job_counts.py "$RUN_START" data/apply_results.jsonl)"
ntfy "Breezy: ${sub:-0} submitted, ${fai:-0} failed" "" white_check_mark
exit "$rc"
