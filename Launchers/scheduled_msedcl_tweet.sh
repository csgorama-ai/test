#!/bin/zsh
# Daily complaint tweets from @AppKiAawaz (Edge since 2026-12-20, own profile edge_profile, port 9233; was Brave 9230): MSEDCL power rates (user 2026-12-15),
# then 60-150 s later PMC Hadapsar station roads to @PMCPune @CPPuneCity (user 2026-12-16, DeepSeek wording + date).
# launchd daily 22:15, first run 16 Dec 2026 (earlier dates exit at once).
#   Twitter_Campaigns/Python_Scripts/post_msedcl_complaint.py: new wording every day (NVIDIA, 5 random keys with a
#   wait between them -> DeepSeek + date -> fixed draft + date), checks the account, posts one tweet.
# One automation at a time: waits for other browser automations up to 60 min, else skips.
PROJECT="/Volumes/Seagate/Claudes/Twitter_Campaigns"
FIRST_DAY="20261216"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_msedcl_tweet.log" 2>&1
# header first, so the failure report sees the run (2026-12-16: the start-date line alone read as "did not start")
echo "================ $(date '+%Y-%m-%d %H:%M:%S') MSEDCL + PMC complaint tweets (@AppKiAawaz)"
[ "$(date +%Y%m%d)" -lt "$FIRST_DAY" ] && { echo "$(date '+%Y-%m-%d %H:%M') not run: schedule starts $FIRST_DAY"; exit 0; }
MAX_WAIT_MIN=60
busy() {
  pgrep -f 'college_suite|run_event_campaign.py' >/dev/null && { echo "an Instagram run"; return 0; }
  pgrep -f 'run_other_states_campaign.py|post_msedcl_complaint.py' >/dev/null && { echo "another Twitter run"; return 0; }
  pgrep -f 'run_easy_apply_firefox.py|run_double_prove_cycles.sh' >/dev/null && { echo "LinkedIn"; return 0; }
  pgrep -f 'src/naukri_apply_jobs.py|naukri_external_links.py' >/dev/null && { echo "a Naukri run"; return 0; }
  pgrep -f 'run_full_pipeline.py|apply_workday_jobs.py|apply_adp_job.py|followup_incomplete.py' >/dev/null && { echo "Workday / ADP"; return 0; }
  pgrep -f 'apply_breezy_job.py|apply_portal.py|apply_teamtailor_job.py|apply_manatal_job.py|apply_zoho_job.py|apply_phenom_job.py' >/dev/null && { echo "an ATS / portal run"; return 0; }
  pgrep -f 'scheduled_telegram_cleanup.sh|scheduled_inbox_hiring.sh|scheduled_rcs.sh' >/dev/null && { echo "Telegram cleanup / Inbox Hiring / RCS"; return 0; }
  return 1
}
waited=0
while what="$(busy)"; do
  if [ "$waited" -ge "$MAX_WAIT_MIN" ]; then
    echo "SKIPPED: $what still running after ${MAX_WAIT_MIN} min; tomorrow's run posts as usual."
    exit 1
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60
  waited=$((waited + 1))
done
cd "$PROJECT/Python_Scripts" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
caffeinate -i python3 -u post_msedcl_complaint.py
rc=$?
echo "$(date '+%Y-%m-%d %H:%M:%S') MSEDCL complaint tweet finished, exit $rc"
exit "$rc"
