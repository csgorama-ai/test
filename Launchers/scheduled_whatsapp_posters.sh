#!/bin/zsh
# WhatsApp GPT Guru message (text only) to college contacts, daily 18:00 (user 2026-12-22: "after the project, maybe 6 pm").
#   Project /Volumes/Seagate/Claudes/WhatsApp_Posters, send_posters.py --real N.
#   Input: the Campus project output csv/campus_contacts_clean.csv (written by the 16:35 run). No test CSV here.
#   Database data/sent.db: nobody gets the message twice. 4-6 min between messages (human speed).
# Runs next to ADP / Breezy (other sites). Waits only for the Campus run (it writes the CSV) and for a manual
# WhatsApp send. Hard stop 19:10 (Instagram at 19:15).
RECIPIENTS=1        # ONE message per run (user 2026-12-24: WhatsApp is sensitive; 6 separate runs 09:00-17:45) - change it HERE, never in the script
DAY_LIMIT=7         # safety cap per day (manual runs included) = the 7 scheduled runs (user 2026-12-25; was 6)
END_HHMM="${1:-$(date -v+40M +%H:%M)}"        # hard stop: 40 min after the start (or passed as $1)
LATEST_START_HHMM="${2:-$(date -v+20M +%H:%M)}"   # skip the run if it cannot start within 20 min
PROJECT="/Volumes/Seagate/Claudes/WhatsApp_Posters"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_whatsapp_posters.log" 2>&1
# 2026-12-23 (user): wait for the internet; skip this run if its browser profile is already in use
source /Volumes/Seagate/Launchers/preflight.sh
preflight "WhatsApp posters" "$HOME/Downloads/Claudes/WhatsApp_Posters/edge_profile" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') WhatsApp posters ($RECIPIENTS recipients, end by $END_HHMM)"
to_epoch() { date -j -f "%Y-%m-%d %H:%M" "$(date '+%Y-%m-%d') $1" +%s; }
end_at=$(to_epoch "$END_HHMM"); latest=$(to_epoch "$LATEST_START_HHMM")
busy() {
  pgrep -f 'run_full_automation.py|scheduled_campus_hiring.sh' >/dev/null && { echo "the Campus run (writes the CSV)"; return 0; }
  pgrep -f 'send_posters.py' >/dev/null && { echo "another WhatsApp send"; return 0; }
  return 1
}
waited=0
while what="$(busy)"; do
  if [ "$(date +%s)" -ge "$latest" ]; then echo "SKIPPED: $what still running at $LATEST_START_HHMM."; exit 1; fi
  [ $((waited % 10)) -eq 0 ] && echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60; waited=$((waited + 1))
done
cd "$PROJECT" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
CSV="/Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn/csv/campus_contacts_clean.csv"
[ -f "$CSV" ] || { echo "ERROR: $CSV missing"; exit 1; }
echo "input: $CSV ($(stat -f '%Sm' "$CSV"))"
minutes=$(( (end_at - $(date +%s)) / 60 ))
echo "$(date '+%H:%M') running with a hard stop in ${minutes} min ($END_HHMM)"
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog "$minutes"
caffeinate -i python3 -u send_posters.py --real "$RECIPIENTS" --day-limit "$DAY_LIMIT" < /dev/null
rc=$?
pkill -f -- "--user-data-dir=$HOME/Downloads/Claudes/WhatsApp_Posters/edge_profile" 2>/dev/null   # its Edge closed after the job
python3 send_posters.py --report | head -3
echo "$(date '+%Y-%m-%d %H:%M:%S') WhatsApp posters finished, exit $rc"
exit "$rc"
