#!/bin/zsh
# External job links (launchd daily 00:15): Naukri jobs that go to the company's own site, plus the Apply
# links of boards that only link out (karriere.at, willhaben - collect_portal_links.py).
#   1. JobPortals/naukri_external_links.py - signed-in Naukri Firefox profile, clicks "Apply on company site",
#      records where it lands (read only, nothing applied), up to MAX jobs, human pace.
#   2. JobPortals/route_external_links.py  - Workday links -> Workday DB (13:30 run applies), Breezy /
#      Teamtailor / Zoho / Manatal / ADP -> their links_pulled.txt, others -> data/external_unrouted.txt.
# Waits for any other automation (one at a time). ntfy: one conclusion message (shared gate).
PROJECT="/Volumes/Seagate/Claudes/ATS"
MAX="${1:-40}"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_naukri_external.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Naukri external links" "/Volumes/Seagate/Claudes/Naukri_Automation_37/firefox_profile" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') Naukri external links (max $MAX)"
busy() {
  pgrep -f 'scheduled_instagram.sh|college_suite' >/dev/null && { echo "the Instagram run"; return 0; }
  pgrep -f 'src/naukri_apply_jobs.py' >/dev/null && { echo "a Naukri run"; return 0; }
  pgrep -f 'run_easy_apply_firefox.py|run_full_pipeline.py|apply_adp_job.py|apply_breezy_job.py|apply_portal.py' >/dev/null && { echo "another automation"; return 0; }
  pgrep -f 'apply_teamtailor_job.py|apply_zoho_job.py|apply_manatal_job.py|apply_phenom_job.py' >/dev/null && { echo "a guest ATS run"; return 0; }
  return 1
}
# 2026-12-12 user: while the Karwaan Instagram campaign runs, scheduled jobs are not run (today only; nothing else changes).
pgrep -f 'college_suite_karwaan.py|Run_Karwaan_Jaipur_Campaign|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run today: Instagram event campaign running (user request)"; exit 0; }
waited=0
while what="$(busy)"; do
  [ "$waited" -ge 90 ] && { echo "SKIPPED: $what still running after 90 min."; exit 1; }
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60; waited=$((waited + 1))
done
cd "$PROJECT/JobPortals" || { echo "ERROR: $PROJECT/JobPortals not found (Seagate connected?)"; exit 1; }
caffeinate -i python3 -u naukri_external_links.py --max "$MAX" --days 30
echo "$(date '+%H:%M:%S') checker exit $?"
caffeinate -i python3 -u collect_portal_links.py --per-board 12     # karriere.at, willhaben ... (portals.json "collect")
echo "$(date '+%H:%M:%S') board collector exit $?"
out="$(python3 -u route_external_links.py)"
echo "$out"
( cd "$PROJECT" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags='link')" "Naukri external links done" "$out" )
# 2026-12-19: close the jain35 Naukri Firefox it used (it stayed open, so the 04:00 cache cleanup skipped its 3.8 GB)
pkill -f -- "-profile /Volumes/Seagate/Claudes/Naukri_Automation_37/firefox_profile" 2>/dev/null
exit 0
