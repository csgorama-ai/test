#!/bin/zsh
# RCS watchdog (user 2026-12-17: "continuous monitor - restart if it crashes"). ONE background loop, checks every
# 5 minutes, ends by itself when no keep-running file is active. Start: rcs_watchdog.sh --loop (nohup), or the
# helper ~/Downloads/Claudes/helper_scripts/rcs_watchdog_start.command (Terminal: needed for the Seagate disk).
# For each phone with a keep-running file, if its campaign run is NOT running, start it again.
#   Keep-running file: /Volumes/Seagate/Launchers/rcs_keep_running/phone1 (or phone2), one line:
#       UNTIL=2026-12-17T22:00  LIMIT=200
#   No file, or past UNTIL -> the watchdog does nothing for that phone (normal schedules only).
# Human pace: a restart only 10 min after the last run ended (the phone gets time to recover), at most
# MAX_RESTARTS per phone per day. Above that: ONE Telegram with the action for Sandeep, then no more restarts.
# Each run keeps its own pace / RCS-only / daily limit (300) / phone sync; the wrappers skip if the profile is busy.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
L=/Volumes/Seagate/Launchers
KEEP="$L/rcs_keep_running"
STATE="$L/logs/rcs_watchdog_state"
LOG="$L/logs/rcs_watchdog.log"
MAX_RESTARTS=12
GAP_MIN=10
STALL_MIN=10      # no new log line for this long while the run is up = stuck (user 2026-12-17)
mkdir -p "$STATE"
[ -d "$KEEP" ] || exit 0
exec >> "$LOG" 2>&1
if [[ "$1" == "--loop" ]]; then
  pgrep -f "rcs_watchdog.sh --loop" | grep -qv "^$$\$" && { echo "$(date '+%H:%M') watchdog already running"; exit 0; }
  echo "$(date '+%Y-%m-%d %H:%M') watchdog loop started"
  while [ -f "$KEEP/phone1" -o -f "$KEEP/phone2" -o -f "$KEEP/phone3" ]; do /bin/zsh "$0"; sleep 300; done
  echo "$(date '+%Y-%m-%d %H:%M') watchdog loop ended (no keep-running file left)"; exit 0
fi
today=$(date '+%Y%m%d'); now=$(date +%s)

tg() {  # one Telegram line (status or action only)
  ( cd /Volumes/Seagate/Claudes/ATS && python3 -c "
import sys; sys.path.insert(0, '/Volumes/Seagate/Claudes/shared')
from ntfy_gate import _telegram
_telegram(sys.argv[1], sys.argv[2])" "$1" "$2" )
}

for phone in phone1 phone2 phone3; do
  f="$KEEP/$phone"; [ -f "$f" ] || continue
  UNTIL=""; LIMIT=200
  eval "$(grep -E '^(UNTIL|LIMIT)=' "$f" | tr ' ' '\n' | grep -E '^(UNTIL|LIMIT)=[0-9T:-]+$')"
  [ -n "$UNTIL" ] || continue
  until_s=$(date -j -f '%Y-%m-%dT%H:%M' "$UNTIL" +%s 2>/dev/null) || continue
  if [ "$now" -ge "$until_s" ]; then                      # window over: one summary, then retire the file
    if [ ! -f "$STATE/$phone.done_$today" ]; then
      n=$(cat "$STATE/$phone.restarts_$today" 2>/dev/null || echo 0)
      case $phone in phone1) name="Bizathon (phone 7249072620)" sender=7249072620;; phone2) name="GPT GURU (phone 8275472153)" sender=8275472153;; *) name="Bizathon (phone 3, 9860090620)" sender=9860090620;; esac
      sent=$(python3 -c "import sqlite3; print(sqlite3.connect('/Volumes/Seagate/Claudes/Mumbai_Colleges_RCS/mumbai_colleges_tracker.db').execute(\"select count(*) from campaign_deliveries where status='sent_sms' and sender_number='$sender' and date(sent_time)=date('now','localtime')\").fetchone()[0])")
      tg "RCS $name: long run over" "Sent today $sent of 300. The run was restarted $n time(s)."
      touch "$STATE/$phone.done_$today"; mv "$f" "$f.ended_$today"
      echo "$(date '+%H:%M') $phone: window $UNTIL over - summary sent, keep file retired"
    fi
    continue
  fi
  if [ "$phone" = phone1 ]; then
    running=$(pgrep -fl 'rcs_sender_mumbai_colleges.py|open_messages_ui.py|delete_sent_messages.py|delete_campaign_messages.py' | grep -v -e '--sender 2' -e 'RCS_8275472153')
    wrapper="$L/scheduled_rcs.sh"; hsvar=RCS_HARD_STOP_MIN; wlog="$L/logs/scheduled_rcs.log"
  elif [ "$phone" = phone2 ]; then
    running=$(pgrep -fl 'rcs_sender_mumbai_colleges.py.*--sender 2')
    wrapper="$L/scheduled_rcs_phone2.sh"; hsvar=RCS2_HARD_STOP_MIN; wlog="$L/logs/scheduled_rcs_phone2.log"
  else
    running=$(pgrep -fl 'rcs_sender_mumbai_colleges.py.*--sender 3|open_messages_ui.py.*user_data_phone3')
    wrapper="$L/scheduled_rcs_phone3.sh"; hsvar=RCS3_HARD_STOP_MIN; wlog="$L/logs/scheduled_rcs_phone3.log"
  fi
  # 2026-12-17 user: "Telegram if it doesn't restart" - a restart that sent nothing within 10 min = failed restart
  rs="$STATE/$phone.restart_at"
  if [ -f "$rs" ] && [ $(( now - $(cat "$rs") )) -ge 600 ]; then
    since=$(awk -v t="$(date -r $(cat "$rs") '+%Y-%m-%d %H:%M')" '/^================ /{d=$2" "substr($3,1,5)} d>=t && /Sending SMS to/ && !/TEST - Sandeep/{n++} END{print n+0}' "$wlog")
    if [ "$since" -eq 0 ]; then
      case $phone in phone1) num=7249072620;; phone2) num=8275472153;; *) num=9860090620;; esac
      tg "RCS phone $num did not restart" "ACTION: the campaign on phone $num was restarted at $(date -r $(cat "$rs") '+%H:%M') but has sent nothing to a college since. Check the phone and the browser window, then tell me."
      echo "$(date '+%H:%M') $phone: restart at $(date -r $(cat "$rs") '+%H:%M') sent nothing - Telegram sent"
    fi
    rm -f "$rs"
  fi
  if [ -n "$running" ]; then
    # 2026-12-17 user: "no update for 10 minutes = also a reason to restart". The run writes to its log on every
    # send, skip, sync wait, sleep and every minute of a long break; the longest normal silence is ~4 min (poster
    # check 120 s + gap 100 s). No new line for STALL_MIN -> the browser / run is stuck: stop it, restart below.
    age=$(( now - $(stat -f %m "$wlog") ))
    if [ "$age" -lt $(( STALL_MIN * 60 )) ]; then
      echo "$now" > "$STATE/$phone.last_seen"; continue
    fi
    pid=$(echo "$running" | grep rcs_sender_mumbai_colleges.py | grep -v caffeinate | awk '{print $1}' | head -1)
    [ -n "$pid" ] || { echo "$now" > "$STATE/$phone.last_seen"; continue; }   # cleanup/other RCS script: leave it
    echo "$(date '+%H:%M') $phone: no progress for $((age / 60)) min - stopping run $pid"
    kill -INT "$pid" 2>/dev/null; sleep 30                    # clean stop: the browser closes, the DB is saved
    if kill -0 "$pid" 2>/dev/null; then
      kill -9 "$pid" 2>/dev/null
      case $phone in phone1) prof="Mumbai_Colleges_RCS/user_data_sms";; phone2) prof="RCS_8275472153/edge_profile";; *) prof="Mumbai_Colleges_RCS/user_data_phone3_oneplus13";; esac
      pkill -f "user-data-dir=.*$prof"                        # its browser only
    fi
    echo "================ $(date '+%Y-%m-%d %H:%M:%S') watchdog: stopped after $((age / 60)) min without progress" >> "$wlog"
    echo $(( now - (GAP_MIN - 5) * 60 )) > "$STATE/$phone.last_seen"   # restart at the next check (5 min)
    continue
  fi
  case $phone in phone1) snd=7249072620;; phone2) snd=8275472153;; *) snd=9860090620;; esac
  sent=$(python3 -c "import sqlite3; print(sqlite3.connect('/Volumes/Seagate/Claudes/Mumbai_Colleges_RCS/mumbai_colleges_tracker.db').execute(\"select count(*) from campaign_deliveries where status='sent_sms' and sender_number='$snd' and date(sent_time)=date('now','localtime')\").fetchone()[0])")
  [ "${sent:-0}" -ge 300 ] && continue                               # daily limit reached: nothing to restart
  last=$(cat "$STATE/$phone.last_seen" 2>/dev/null || echo 0)
  [ $(( now - last )) -lt $(( GAP_MIN * 60 )) ] && continue          # let the phone recover first
  n=$(cat "$STATE/$phone.restarts_$today" 2>/dev/null || echo 0)
  if [ "$n" -ge "$MAX_RESTARTS" ]; then
    if [ ! -f "$STATE/$phone.gaveup_$today" ]; then
      case $phone in phone1) num=7249072620;; phone2) num=8275472153;; *) num=9860090620;; esac
      tg "RCS phone $num keeps stopping" "ACTION: the campaign run on phone $num stopped $n times today and is no longer restarted. Check that the phone is on the charger, awake and online, then tell me to start it again."
      touch "$STATE/$phone.gaveup_$today"
      echo "$(date '+%H:%M') $phone: $n restarts today - gave up, Telegram sent"
    fi
    continue
  fi
  mins=$(( (until_s - now) / 60 )); [ "$mins" -lt 15 ] && continue   # too little time left for a run
  [ "$mins" -gt 600 ] && mins=600                                   # open-ended window: one run max 10 h, then restart
  echo $((n + 1)) > "$STATE/$phone.restarts_$today"
  echo "$now" > "$STATE/$phone.last_seen"
  echo "$(date '+%H:%M') $phone: not running - restart $((n + 1)) (limit $LIMIT, hard stop $mins min)"
  echo "================ $(date '+%Y-%m-%d %H:%M:%S') watchdog restart $((n + 1)) ($LIMIT)" >> "$wlog"
  env RCS_QUIET=1 "$hsvar=$mins" nohup "$wrapper" "$LIMIT" >> "$wlog" 2>&1 &
  echo "$now" > "$STATE/$phone.restart_at"
done
exit 0
