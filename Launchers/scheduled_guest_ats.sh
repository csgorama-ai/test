#!/bin/zsh
# Guest-form ATS runs (no account): Phenom, Teamtailor, Manatal, Zoho Recruit.
#   pull  - shared/pull_guest_jobs.py: companies (archive + earlier links) -> each company's job page ->
#           <Project>/data/links_pulled.txt                                          (launchd daily 01:00)
#   apply - apply_<ats>_job.py --links-file ... --live, one ATS after another, HARD_STOP min in total
#                                                                                     (launchd daily 19:45)
# Human speed (Claudes/AGENTS.md section 3) is built into the Python scripts (ATS/shared/human.py).
# apply waits for any other automation still running (one automation at a time).
# ntfy: one message at the end only (shared ntfy gate: one ntfy per 30 min across all scripts).
PROJECT="/Volumes/Seagate/Claudes/ATS"
MODE="${1:-apply}"
HARD_STOP="${2:-45}"
[ "$MODE" = "apply" ] && [ "$HARD_STOP" -gt 30 ] && HARD_STOP=30   # 2026-12-20 user: apply hard stop 30 min
ATS_LIST=(phenom teamtailor manatal zoho)       # apply: only ATS whose dry run passed (Phenom live-tested 2026-12-12)
PULL_LIST=(teamtailor manatal zoho)   # Greenhouse / Lever removed 2026-12-11: blocked by captcha (ATS_RESEARCH_README)
case "$MODE" in pull|apply) ;; *) echo "usage: $0 pull|apply [minutes]"; exit 2 ;; esac
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_guest_ats.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Guest ATS run" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') guest ATS $MODE (${HARD_STOP} min): ${ATS_LIST[*]}"
ntfy() {  # $1 = title, $2 = message, $3 = tags
  ( cd "$PROJECT" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )
}
MAX_WAIT_MIN=60
busy() {
  pgrep -f 'scheduled_instagram.sh|college_suite' >/dev/null && { echo "the Instagram run"; return 0; }
  pgrep -f 'run_easy_apply_firefox.py|run_double_prove_cycles.sh' >/dev/null && { echo "LinkedIn"; return 0; }
  pgrep -f 'src/naukri_apply_jobs.py' >/dev/null && { echo "a Naukri run"; return 0; }
  pgrep -f 'run_full_pipeline.py|apply_workday_jobs.py|pull_new_jobs.py' >/dev/null && { echo "the Workday run"; return 0; }
  pgrep -f 'apply_adp_job.py|followup_incomplete.py|pull_adp_jobs.py' >/dev/null && { echo "an ADP run"; return 0; }
  pgrep -f 'apply_breezy_job.py|pull_breezy_jobs.py|verify_breezy_applications.py' >/dev/null && { echo "a Breezy run"; return 0; }
  pgrep -f 'apply_portal.py' >/dev/null && { echo "a job-portal run"; return 0; }
  return 1
}
# 2026-12-12 user: while the Karwaan Instagram campaign runs, scheduled jobs are not run (today only; nothing else changes).
pgrep -f 'college_suite_karwaan.py|Run_Karwaan_Jaipur_Campaign|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run today: Instagram event campaign running (user request)"; exit 0; }
waited=0
[ "$MODE" = "pull" ] || while what="$(busy)"; do
  if [ "$waited" -ge "$MAX_WAIT_MIN" ]; then
    echo "SKIPPED: $what still running after ${MAX_WAIT_MIN} min."
    exit 1
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60; waited=$((waited + 1))
done
cd "$PROJECT" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
if [ "$MODE" = "pull" ]; then
  for a in "${PULL_LIST[@]}"; do
    caffeinate -i python3 -u shared/pull_guest_jobs.py "$a" --max-companies 150
    echo "$(date '+%H:%M:%S') pull $a exit $?"
    sleep 30
  done
  caffeinate -i python3 -u Phenom/01_Pull_Jobs/pull_phenom_jobs.py --max-companies 60
  echo "$(date '+%H:%M:%S') pull phenom exit $?"
  tt=$(grep -c . Teamtailor/data/links_pulled.txt 2>/dev/null || echo 0)
  zo=$(grep -c . ZohoRecruit/data/links_pulled.txt 2>/dev/null || echo 0)
  ph=$(grep -c . Phenom/data/links_pulled.txt 2>/dev/null || echo 0)
  echo "$(date '+%Y-%m-%d %H:%M:%S') guest ATS pull finished: Phenom $ph, Teamtailor $tt, Zoho $zo links"
  exit 0
fi
count() { grep -c '"status": "applied"' "$1" 2>/dev/null || echo 0; }
total_all() { local t=0; for f in Phenom Teamtailor ZohoRecruit Manatal Greenhouse Lever; do t=$(( t + $(count $f/data/apply_results.jsonl) )); done; echo $t; }
RUN_START="$(date +%Y-%m-%dT%H:%M:%S)"
b_all=$(total_all)
b_ph=$(count Phenom/data/apply_results.jsonl); b_tt=$(count Teamtailor/data/apply_results.jsonl); b_zo=$(count ZohoRecruit/data/apply_results.jsonl); b_ma=$(count Manatal/data/apply_results.jsonl)
deadline=$(( $(date +%s) + HARD_STOP * 60 ))
for a in "${ATS_LIST[@]}"; do
  left=$(( (deadline - $(date +%s)) / 60 ))
  [ "$left" -lt 5 ] && { echo "$(date '+%H:%M') no time left for $a"; break; }
  case "$a" in
    phenom)     script=Phenom/02_Apply_Jobs/apply_phenom_job.py;         links=Phenom/data/links_pulled.txt ;;
    teamtailor) script=Teamtailor/02_Apply_Jobs/apply_teamtailor_job.py; links=Teamtailor/data/links_pulled.txt ;;
    zoho)       script=ZohoRecruit/02_Apply_Jobs/apply_zoho_job.py;       links=ZohoRecruit/data/links_pulled.txt ;;
    manatal)    script=Manatal/02_Apply_Jobs/apply_manatal_job.py;        links=Manatal/data/links_pulled.txt ;;
    greenhouse) script="shared/apply_guest_form.py greenhouse";        links=Greenhouse/data/links_pulled.txt ;;
    lever)      script="shared/apply_guest_form.py lever";             links=Lever/data/links_pulled.txt ;;
  esac
  [ -s "$links" ] || { echo "$(date '+%H:%M') $a: no pulled links"; continue; }
  share=$(( left / 2 > 10 ? left / 2 : left ))
  [ "$a" = "${ATS_LIST[-1]}" ] && share=$left
  echo "$(date '+%H:%M:%S') START $a (${share} min)"
  caffeinate -dims python3 -u ${=script} --links-file "$links" --max 10 --live --hard-stop-minutes "$share" < /dev/null &
  pid=$!
  while kill -0 $pid 2>/dev/null; do
    if [ $(date +%s) -ge $deadline ]; then
      echo "$(date '+%H:%M') hard stop reached during $a - stopping it"; kill -TERM $pid; sleep 5; kill -KILL $pid 2>/dev/null; break 2
    fi
    sleep 15
  done
  wait $pid 2>/dev/null; echo "$(date '+%H:%M:%S') END $a exit $?"
  sleep 30
done
a_ph=$(count Phenom/data/apply_results.jsonl); a_tt=$(count Teamtailor/data/apply_results.jsonl); a_zo=$(count ZohoRecruit/data/apply_results.jsonl); a_ma=$(count Manatal/data/apply_results.jsonl)
msg="Phenom $((a_ph - b_ph)) applied (total $a_ph), Teamtailor $((a_tt - b_tt)) (total $a_tt), Manatal $((a_ma - b_ma)) (total $a_ma), Zoho $((a_zo - b_zo)) (total $a_zo)."
echo "$(date '+%Y-%m-%d %H:%M:%S') guest ATS apply finished: $msg"
a_all=$(total_all)
msg="$msg All guest ATS: $((a_all - b_all)) applied this run (total $a_all)."
# 2026-12-18 user: Telegram = ONLY submitted / failed counts
read sub fai <<< "$(python3 /Volumes/Seagate/Launchers/job_counts.py "$RUN_START" Phenom/data/apply_results.jsonl Teamtailor/data/apply_results.jsonl ZohoRecruit/data/apply_results.jsonl Manatal/data/apply_results.jsonl Greenhouse/data/apply_results.jsonl Lever/data/apply_results.jsonl)"
ntfy "Guest ATS: ${sub:-0} submitted, ${fai:-0} failed" "" white_check_mark
exit 0
