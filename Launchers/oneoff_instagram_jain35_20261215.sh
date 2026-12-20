#!/bin/zsh
# ONE-TIME run (user 2026-12-15): Instagram college comments from jain35 (Firefox), 10 comments, 15 Dec 22:15.
# Makes up for the 05:20 jain35 step that failed today (Firefox update restart). The daily 05:20 schedule is unchanged.
# Waits for other automations (same list as scheduled_instagram.sh) up to 45 min, else skips.
# After the run this job removes its own launchd plist, so it never runs again.
LABEL="com.sandeep.instagram.jain35.oneoff20261215"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG="/Volumes/Seagate/Launchers/logs/manual_jain35_20261215.log"
exec >> "$LOG" 2>&1
echo "================ $(date '+%Y-%m-%d %H:%M:%S') one-time Instagram jain35 run (10 comments)"
cleanup() {
  launchctl unload "$PLIST" 2>/dev/null
  mkdir -p "$HOME/Library/LaunchAgents/_disabled"
  [ -f "$PLIST" ] && mv "$PLIST" "$HOME/Library/LaunchAgents/_disabled/"
  echo "$(date '+%H:%M:%S') one-time job removed itself (plist moved to LaunchAgents/_disabled)"
}
busy() {
  pgrep -f 'college_suite|run_event_campaign.py' >/dev/null && { echo "another Instagram run"; return 0; }
  pgrep -f 'pull_new_jobs.py|scheduled_ats_pull.sh|run_full_pipeline.py|apply_workday_jobs.py' >/dev/null && { echo "Workday"; return 0; }
  pgrep -f 'pull_adp_jobs.py|apply_adp_job.py|followup_incomplete.py' >/dev/null && { echo "an ADP run"; return 0; }
  pgrep -f 'pull_breezy_jobs.py|apply_breezy_job.py|verify_breezy_applications.py' >/dev/null && { echo "a Breezy run"; return 0; }
  pgrep -f 'run_easy_apply_firefox.py|run_double_prove_cycles.sh' >/dev/null && { echo "LinkedIn"; return 0; }
  pgrep -f 'src/naukri_apply_jobs.py|naukri_external_links.py' >/dev/null && { echo "a Naukri run"; return 0; }
  pgrep -f 'run_other_states_campaign.py' >/dev/null && { echo "Twitter"; return 0; }
  pgrep -f 'apply_teamtailor_job.py|apply_manatal_job.py|apply_zoho_job.py|apply_phenom_job.py|pull_guest_jobs.py' >/dev/null && { echo "a guest ATS run"; return 0; }
  pgrep -f 'apply_portal.py' >/dev/null && { echo "a job-portal run"; return 0; }
  pgrep -f 'scheduled_rcs.sh|scheduled_rcs_cleanup.sh|scheduled_telegram_cleanup.sh|scheduled_inbox_hiring.sh' >/dev/null && { echo "RCS / Telegram cleanup / Inbox Hiring"; return 0; }
  return 1
}
waited=0
while what="$(busy)"; do
  if [ "$waited" -ge 45 ]; then
    echo "SKIPPED: $what still running after 45 min; jain35 runs at 05:20 tomorrow as usual."
    cleanup; exit 0
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date +%H:%M) waiting: $what is running..."
  sleep 60; waited=$((waited + 1))
done
/bin/zsh /Volumes/Seagate/Claudes/Instagram_College_Comments/launchers/01_College_Comments_PlacementHub.command --max 10 </dev/null
rc=$?
echo "$(date '+%Y-%m-%d %H:%M:%S') one-time jain35 run finished, exit $rc"
cleanup
exit "$rc"
