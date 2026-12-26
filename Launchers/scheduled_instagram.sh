#!/bin/zsh
# Instagram college campaign (PlacementHub Business Case Competition 2026) - daily morning run (launchd 05:20).
#   1. comments from jain35 (Firefox, PlacementHub lane)       up to COMMENTS_EACH colleges
#   2. comments from internsafar2026 (Edge, competition lane)  up to COMMENTS_EACH colleges - same campaign DB,
#      so it continues after the colleges jain35 already did (no college is commented twice)
#   3. DMs from internsafar2026 (Brave)                        2-day cycle (campaign.json "dm_sequence"):
#      day 1 = DeepSeek appreciation of each college's latest post, day 2 = competition text + poster
# Two launchd runs (2026-12-10): 05:20 comments only ("10 0"), 21:00 DMs only ("0 20 23:45").
# 2026-12-16 (user: more comments, without running into the next job): 05:20 "10 0" (deadline 08:25) and
# 22:30 "6 0 00:10" (after the 22:15 complaint tweets, before 00:15 Naukri) = up to 16 comments per account a day.
# Colleges that do not allow comments / messages are skipped by the scripts and the next college is taken.
# Human speed (Claudes/AGENTS.md section 3) is enforced inside the Python code. Poster: campaign.json -> "poster".
# Runs alone: waits for every other automation to finish first; hard stop at DEADLINE (LinkedIn 07:00 waits for it).
# Usage: scheduled_instagram.sh [comments_each] [dms] [deadline HH:MM] [first day YYYYMMDD]
#        (default 10 10 08:25; 0 = skip that part)
COMMENTS_EACH="${1:-10}"
DMS="${2:-10}"
DEADLINE_HHMM="${3:-08:25}"
IG="/Volumes/Seagate/Claudes/Instagram_College_Comments"
L="$IG/launchers"
ATS="/Volumes/Seagate/Claudes/ATS"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"

LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_instagram.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "Instagram college comments" "/Volumes/Seagate/Claudes/shared/firefox_profile_jain35" "$HOME/Downloads/Claudes/Instagram_Internsafar/brave_profile" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') Instagram campaign: $COMMENTS_EACH comments per account, $DMS DMs"
FIRST_DAY="${4:-}"   # optional YYYYMMDD: the run does nothing before that day (2026-12-16: evening run from 17 Dec)
[ -n "$FIRST_DAY" ] && [ "$(date +%Y%m%d)" -lt "$FIRST_DAY" ] && { echo "$(date '+%H:%M') not run: this schedule starts $FIRST_DAY"; exit 0; }

ntfy() {  # $1 title, $2 message, $3 tags
  ( cd "$ATS" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )
}

deadline=$(date -j -f "%Y-%m-%d %H:%M" "$(date '+%Y-%m-%d') $DEADLINE_HHMM" +%s)
# 2026-12-16: the evening run (22:30) has its hard stop after midnight (00:10) -> tomorrow's date
[ "$deadline" -le "$(date +%s)" ] && deadline=$((deadline + 86400))

# --- one automation at a time: wait for the night jobs (ATS / ADP / Breezy pulls etc.) ---
busy() {
  pgrep -f 'send_posters.py' >/dev/null && { echo "a WhatsApp send"; return 0; }   # 2026-12-25 user: WhatsApp never in conflict
  pgrep -f 'college_suite_karwaan.py|college_suite_event.py' >/dev/null && { echo "an Instagram event campaign"; return 0; }
  pgrep -f 'pull_new_jobs.py|scheduled_ats_pull.sh' >/dev/null && { echo "the ATS job pull"; return 0; }
  pgrep -f 'pull_adp_jobs.py|apply_adp_job.py|followup_incomplete.py' >/dev/null && { echo "an ADP run"; return 0; }
  pgrep -f 'pull_breezy_jobs.py|apply_breezy_job.py|verify_breezy_applications.py' >/dev/null && { echo "a Breezy run"; return 0; }
  pgrep -f 'run_full_pipeline.py|apply_workday_jobs.py' >/dev/null && { echo "the Workday run"; return 0; }
  pgrep -f 'run_easy_apply_firefox.py|run_double_prove_cycles.sh' >/dev/null && { echo "LinkedIn"; return 0; }
  pgrep -f 'src/naukri_apply_jobs.py' >/dev/null && { echo "a Naukri run"; return 0; }
  pgrep -f 'run_other_states_campaign.py' >/dev/null && { echo "Twitter"; return 0; }
  pgrep -f 'apply_teamtailor_job.py|apply_manatal_job.py|apply_zoho_job.py|apply_phenom_job.py' >/dev/null && { echo "a guest ATS run"; return 0; }
  pgrep -f 'apply_portal.py' >/dev/null && { echo "a job-portal run"; return 0; }
  # 2026-12-20: certificate posting uses the same InternSafar Brave
  pgrep -f 'post_certificates.py' >/dev/null && { echo "the certificate posting"; return 0; }
  # 2026-12-16: the 22:30 evening run starts after these evening jobs
  pgrep -f 'post_msedcl_complaint.py|scheduled_msedcl_tweet.sh' >/dev/null && { echo "the complaint tweets"; return 0; }
  pgrep -f 'scheduled_telegram_cleanup.sh|scheduled_inbox_hiring.sh|Zinbox_hiring_suite.py' >/dev/null && { echo "Telegram cleanup / Inbox Hiring"; return 0; }
  return 1
}
# 2026-12-12 user: while the Karwaan Instagram campaign runs, scheduled jobs are not run (today only; nothing else changes).
pgrep -f 'college_suite_karwaan.py|Run_Karwaan_Jaipur_Campaign|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run today: Instagram event campaign running (user request)"; exit 0; }
waited=0
while what="$(busy)"; do
  if [ $(date +%s) -ge $((deadline - 3600)) ]; then
    echo "SKIPPED: $what still running and less than 1 h left before $DEADLINE_HHMM."
    ntfy "Instagram run SKIPPED" "$what was still running; not enough time before $DEADLINE_HHMM." warning
    exit 1
  fi
  [ $((waited % 15)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60; waited=$((waited + 1))
done

DB="$IG/campaigns/placementhub_bcc_2026/data/college_comments.db"
c_before=$(sqlite3 "$DB" "select count(*) from college_comments" 2>/dev/null || echo 0)
m_before=$(sqlite3 "$DB" "select count(*) from college_messages where messaging_went_through=1" 2>/dev/null || echo 0)
ap_before=$(sqlite3 "$DB" "select count(*) from college_dm_steps" 2>/dev/null || echo 0)
co_before=$(sqlite3 "$DB" "select count(*) from college_dm_steps where competition_status='sent'" 2>/dev/null || echo 0)
ntfy "Instagram college comments started (@jain35, @internsafar2026)" "Accounts: @jain35 (Firefox), then @internsafar2026 (Brave). $COMMENTS_EACH comments each. Hard stop $DEADLINE_HHMM." camera

step() {  # $1 = launcher, $2 = max, $3 = label. Runs it with a time limit (the deadline).
  local left=$(( deadline - $(date +%s) ))
  if [ "$left" -lt 600 ]; then echo "$(date '+%H:%M') not enough time left for $3 - skipped"; return 9; fi
  echo "$(date '+%H:%M:%S') START $3 (max $2, ${left}s left)"
  zsh "$L/$1" --max "$2" < /dev/null &
  local pid=$!
  while kill -0 $pid 2>/dev/null; do
    if [ $(date +%s) -ge $deadline ]; then
      echo "$(date '+%H:%M') hard stop reached during $3 - stopping it"
      pkill -TERM -P $pid 2>/dev/null; kill -TERM $pid 2>/dev/null; sleep 5
      pkill -f -- "-profile /Volumes/Seagate/Claudes/shared/firefox_profile_jain35" 2>/dev/null
      pkill -f -- "--user-data-dir=$HOME/Downloads/Claudes/Instagram_Internsafar/brave_profile" 2>/dev/null
      rm -f /Volumes/Seagate/Claudes/shared/ig_run.lock
      return 8
    fi
    sleep 20
  done
  wait $pid; local rc=$?
  echo "$(date '+%H:%M:%S') END $3 exit $rc"
  return $rc
}

rc1=0; rc2=0
if [ "$COMMENTS_EACH" -gt 0 ]; then
  step 01_College_Comments_PlacementHub.command "$COMMENTS_EACH" "comments jain35"; rc1=$?
  c_mid=$(sqlite3 "$DB" "select count(*) from college_comments" 2>/dev/null || echo 0)
  [ "$rc1" -eq 2 ] && echo "Instagram block on jain35 - remaining steps skipped (45 min cool-down)"
  if [ "$rc1" -ne 2 ]; then
    sleep 90
    step 03_College_Competition_Internsafar.command "$COMMENTS_EACH" "comments internsafar"; rc2=$?
    c_mid2=$(sqlite3 "$DB" "select count(*) from college_comments" 2>/dev/null || echo 0)
  fi
fi
if [ "$DMS" -gt 0 ] && [ "$rc1" -ne 2 ] && [ "$rc2" -ne 2 ]; then
  [ "$COMMENTS_EACH" -gt 0 ] && sleep 90
  step 04_College_DM_Internsafar.command "$DMS" "DMs internsafar"; rc3=$?
fi

c_after=$(sqlite3 "$DB" "select count(*) from college_comments" 2>/dev/null || echo 0)
m_after=$(sqlite3 "$DB" "select count(*) from college_messages where messaging_went_through=1" 2>/dev/null || echo 0)
j=$(sqlite3 "$DB" "select count(*) from college_comments where commented_at >= datetime('now','localtime','-4 hours')" 2>/dev/null)
ap_after=$(sqlite3 "$DB" "select count(*) from college_dm_steps" 2>/dev/null || echo 0)
co_after=$(sqlite3 "$DB" "select count(*) from college_dm_steps where competition_status='sent'" 2>/dev/null || echo 0)
# 2026-12-15 user: no short forms (IG, DMs), and name the account for every number.
status() {  # $1 = exit code -> words
  case "$1" in 0) echo "OK";; 1) echo "FAILED (error)";; 2) echo "STOPPED (Instagram block, 45 min pause)";;
    8) echo "STOPPED (hard stop $DEADLINE_HHMM reached)";; 9) echo "SKIPPED (not enough time left)";; "") echo "not run";; *) echo "exit $1";; esac
}
n_jain=$(( ${c_mid:-$c_before} - c_before )); n_isf=$(( ${c_mid2:-${c_mid:-$c_before}} - ${c_mid:-$c_before} ))
total=$((c_after - c_before))
# 2026-12-16 user: Telegram = status only (and actions). One line per account.
msg="@jain35: $n_jain comments - $(status $rc1)
@internsafar2026: $n_isf comments - $( [ "$rc1" -eq 2 ] && echo "not run (block on @jain35)" || status $rc2 )"
echo "$(date '+%Y-%m-%d %H:%M:%S') DONE. $msg"
ntfy "Instagram college comments finished: $total posted" "$msg" white_check_mark
exit 0

# 2026-12-12 user: Instagram DM project STOPPED (messages reach only recipients who approve message requests; most college
# accounts do not react). The 21:00 DM schedule is unloaded; plist kept in ~/Library/LaunchAgents/_disabled/.
# The 05:20 comments run is unchanged.
