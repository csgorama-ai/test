#!/bin/zsh
# ONE-TIME (user 2026-12-16): post the first PMC Hadapsar-station complaint tweet (@AppKiAawaz, Brave) as soon as no
# other job runs (3 free checks in a row, 1 min apart). From 16 Dec the daily 22:15 run posts it after MSEDCL; if that
# run has already posted PMC today, the script sees it and does nothing.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG="/Volumes/Seagate/Launchers/logs/manual_pmc_20261216.log"
exec >> "$LOG" 2>&1
echo "================ $(date '+%Y-%m-%d %H:%M:%S') one-time PMC complaint tweet: waiting for a free slot"
BUSY='Launchers/scheduled_[a-z_]+\.sh|run_full_pipeline\.py|apply_workday_jobs\.py|apply_adp_job\.py|followup_incomplete\.py|apply_breezy_job\.py|verify_breezy_applications\.py|run_easy_apply_firefox\.py|run_double_prove_cycles\.sh|naukri_apply_jobs\.py|naukri_external_links\.py|run_other_states_campaign\.py|post_msedcl_complaint\.py|apply_teamtailor_job\.py|apply_manatal_job\.py|apply_zoho_job\.py|apply_phenom_job\.py|apply_portal\.py|college_suite|run_event_campaign\.py'
free=0; last=""
while [ $free -lt 3 ]; do
  w=$(pgrep -fl -- "$BUSY" | head -1)
  if [ -n "$w" ]; then
    now="${w:0:90}"; [ "$now" != "$last" ] && echo "$(date +%H:%M) waiting: $now"; last="$now"; free=0
  else
    free=$((free + 1))
  fi
  sleep 60
done
echo "$(date '+%H:%M:%S') free - posting"
cd /Volumes/Seagate/Claudes/Twitter_Campaigns/Python_Scripts || exit 1
caffeinate -i python3 -u post_msedcl_complaint.py --topic pmc
echo "$(date '+%Y-%m-%d %H:%M:%S') one-time PMC tweet finished, exit $?"
