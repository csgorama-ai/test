#!/bin/zsh
# RCS campaign 2 - GPT GURU text + poster (user 2026-12-17; was image only) from the SECOND phone 8275472153 (Microsoft Edge, own profile).
# User 2026-12-16: same college numbers as Bizathon, from the beginning of the list; a number that failed / had no RCS
# in ANY campaign is skipped (table failed_numbers).
# 2026-12-16 user (later): runs AT THE SAME TIME as phone 1 (7249072620, Chrome) - the longest process - so both
# phones send in parallel. Exception to the one-activity-per-site rule, for RCS only.
# launchd 3 times a day: 08:15, 13:15, 18:15 = 15 min after phone 1 (user 2026-12-16: if trouble starts once both
# run, the offset shows it). Each run: up to 100, hard stop 195 min (ends with phone 1's run). TRIAL: decide after
# the first co-scheduled runs (17 Dec).
# Pace 80-100 s (random) between messages, same as phone 1 (sms_config.json; user 2026-12-16). Daily limit 100 (sms_config.json).
PROJECT="/Volumes/Seagate/Claudes/Mumbai_Colleges_RCS"
ATS="/Volumes/Seagate/Claudes/ATS"
CAMPAIGN="gpt_guru_2027"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_rcs_phone2.log" 2>&1
# 2026-12-17 user: the batch size is a parameter - scheduled_rcs_phone2.sh [count] (default 100)
LIMIT="${1:-100}"
echo "================ $(date '+%Y-%m-%d %H:%M:%S') RCS GPT GURU run (phone 8275472153, up to $LIMIT)"
ntfy() {  # $1 = title, $2 = message, $3 = tags  (Telegram through the shared gate)
  ( cd "$ATS" && python3 -c "import sys; sys.path.insert(0, '.'); from shared import common as C; C.notify(sys.argv[1], sys.argv[2], tags=sys.argv[3])" "$1" "$2" "${3:-}" )
}
pgrep -f 'college_suite_karwaan.py|run_event_campaign.py|college_suite_event.py' >/dev/null && { echo "$(date '+%H:%M') not run: Instagram event campaign running (user request)"; exit 0; }
# only phone 2's own browser counts (phone 1 may run at the same time): wait up to 10 min for it, else skip this slot
waited=0
while pgrep -fl 'rcs_sender_mumbai_colleges.py|open_messages_ui.py' | grep -e '--sender 2' -e 'RCS_8275472153' | grep -q .; do
  if [ "$waited" -ge 10 ]; then
    echo "$(date '+%H:%M') SKIPPED: the previous phone 2 run is still going after 10 min."
    exit 0
  fi
  [ "$waited" -eq 0 ] && echo "$(date '+%H:%M') waiting: the previous phone 2 run is still going..."
  sleep 60; waited=$((waited + 1))
done
cd "$PROJECT" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
count() {  # $1 = today | left
  python3 - "$1" "$CAMPAIGN" <<'PY'
import sqlite3, sys
c = sqlite3.connect("mumbai_colleges_tracker.db")
if sys.argv[1] == "today":
    print(c.execute("select count(*) from campaign_deliveries where status='sent_sms' and sender_number='8275472153' "
                    "and date(sent_time)=date('now','localtime')").fetchone()[0])
else:
    print(c.execute("select count(*) from candidates where is_test=0 and is_landline=0 and status not in ('invalid_number','failed_sms') "
                    "and source='india_college_phones_all_2026-10-15' and trim(mobile_formatted) not in (select phone from failed_numbers) "
                    "and id not in (select candidate_id from campaign_deliveries where campaign_name=?)", (sys.argv[2],)).fetchone()[0])
PY
}
# 2026-12-17 user: if phone 1 cannot send, phone 2 does BOTH campaigns - GPT GURU first to the end of the list,
# then Bizathon. Switched on by the file rcs_keep_running/phone2_then_bizathon (no file = GPT GURU only, as before).
CAMP_ARGS=(--campaign "$CAMPAIGN")
if [ -f /Volumes/Seagate/Launchers/rcs_keep_running/phone2_then_bizathon ] && [ "$(count left)" -eq 0 ]; then
  CAMPAIGN="bizathon_jan27"; CAMP_ARGS=()                 # no --campaign = Bizathon text + poster
  echo "$(date '+%H:%M') GPT GURU list complete - phone 2 continues with Bizathon"
fi
before=$(count today)
# 2026-12-17 user: GPT GURU jumps to the first college Bizathon attempted on 17 Dec (record 1011) so both phones reach
# the same numbers (comparison). Records 245-1010 stay pending. Set RCS2_START_ID=0 to go back to the normal order.
caffeinate -i python3 -u rcs_sender_mumbai_colleges.py --live --sender 2 "${CAMP_ARGS[@]}" --limit "$LIMIT" --hard-stop-minutes ${RCS2_HARD_STOP_MIN:-195} --start-id ${RCS2_START_ID:-1011} < /dev/null
rc=$?
after=$(count today); left=$(count left)
echo "$(date '+%Y-%m-%d %H:%M:%S') RCS GPT GURU run finished, exit $rc: sent this run $((after - before)), today $after, colleges left $left"
[ -n "$RCS_QUIET" ] || ntfy "RCS GPT GURU (phone 8275472153): $((after - before)) sent" "$( [ "$rc" -eq 0 ] && echo OK || echo "FAILED (exit $rc)" ). Today $after of 300." white_check_mark
exit "$rc"
