#!/bin/zsh
# CAMPUS SCRIPT - on demand only (user 2026-12-24). Google searches for campus / TPO LinkedIn posts, then extraction,
# report and the clean CSV on Telegram. Run it ONLY when the Mac is on MOBILE DATA (phone hotspot): the home Wi-Fi IP
# gets Google blocks. Start it any time 19:00-22:00: the jobs due after it are postponed (dynamic rescheduling, 30 Dec). Hard stop 60 min.
# Same steps as the old 16:35 schedule (Launchers/scheduled_campus_hiring.sh, now with on-demand times).
# 2026-12-29 (user): the launcher switches the Wi-Fi itself: START -> phone hotspot "Cookie" (no hotspot found = the
# Campus Script does NOT run), END (also after Ctrl+C / hard stop) -> home broadband "Misty_5G". A Telegram at both
# switches. 2026-12-31 (user): the switch back to Misty_5G now happens as soon as the Google searches (Step 1) are
# done; the LinkedIn part (Step 2) and the report run on the home broadband. The end switch stays as the safety net. Switching: /Volumes/Seagate/Launchers/Switch_WiFi.command (saved passwords, waits for the internet).
# 2026-12-29: ONE copy only. On 29 Dec 20:24 the launcher started twice; the second copy skipped and, on its way
# out, switched the Wi-Fi back to Misty_5G in the middle of the first copy's run (Google CAPTCHA at 20:31).
# A second copy now stops here - before any Wi-Fi switch, Telegram or trap.
LOCKDIR=/tmp/campus_launcher.lock
if ! mkdir "$LOCKDIR" 2>/dev/null; then
  other="$(cat "$LOCKDIR/pid" 2>/dev/null)"
  if [ -n "$other" ] && kill -0 "$other" 2>/dev/null; then
    echo "The Campus Script is ALREADY running (pid $other) - this second copy stops now (no Wi-Fi switch)."
    /usr/bin/python3 -c 'import sys; sys.path.insert(0,"/Volumes/Seagate/Claudes/shared"); from ntfy_gate import _telegram; _telegram("Campus Script NOT started", "It is already running (pid " + sys.argv[1] + ") - the second start was ignored.")' "$other" 2>/dev/null
    exit 0
  fi
  rm -rf "$LOCKDIR"; mkdir "$LOCKDIR" 2>/dev/null || { echo "could not take the Campus lock - not started"; exit 1; }
fi
echo $$ > "$LOCKDIR/pid"
# 2026-12-29 (user): also no Campus run that was started some other way (the old schedule, a script by hand ...)
# 2026-12-30: only REAL Campus processes count (from the Campus folder / its wrapper), and not processes that are
# exiting (state E) - on 30 Dec a stuck test process named search_unattended.py blocked the start without a word.
running=""
for _p in $(pgrep -f 'Launchers/scheduled_campus_hiring\.sh|Campus_Hiring_Drive_LinkedIn/.*(run_full_automation|search_unattended|move_and_extract)\.py'); do
  [ "$_p" = "$$" ] && continue
  ps -o stat= -p "$_p" 2>/dev/null | grep -q E && continue
  running="$running$(ps -o pid=,command= -p "$_p" 2>/dev/null | cut -c1-120)
"
done
if [ -n "$running" ]; then
  echo "A Campus run is ALREADY going - this copy stops now (no Wi-Fi switch):"; print -r -- "$running"
  rm -rf "$LOCKDIR"
  /usr/bin/python3 -c 'import sys; sys.path.insert(0,"/Volumes/Seagate/Claudes/shared"); from ntfy_gate import _telegram; _telegram("Campus Script NOT started", "Another Campus run seems to be going:\n" + sys.argv[1] + "\nACTION - if no Campus run is going, tell the agent.")' "$running" 2>/dev/null
  exit 0
fi
SWITCH=/Volumes/Seagate/Launchers/Switch_WiFi.command
tg() { /usr/bin/python3 -c 'import sys; sys.path.insert(0,"/Volumes/Seagate/Claudes/shared"); from ntfy_gate import _telegram; _telegram(sys.argv[1], sys.argv[2])' "$1" "$2" || echo "(Telegram not sent)"; }
# 2026-12-30 (user, option A): DYNAMIC RESCHEDULING. Started between 19:00 and 22:00: every job due from now until
# midnight is held (today only); a job that is already running is allowed to finish first; then the hotspot + the
# Campus run; at the end all held jobs run again, each at its normal time + 45 min (or + the real time taken, if
# longer). Launchers/campus_reschedule.py does the holding; its runner starts the jobs later.
RESCHED=/Volumes/Seagate/Launchers/campus_reschedule.py
held=""
release_held() {
  [ -z "$held" ] && return 0
  local out; out="$(/usr/bin/python3 "$RESCHED" release 2>&1)"; held=""
  echo "$out"
  [ -n "$(print -r -- "$out" | grep -v '^DELAY')" ] && tg "Campus Script: postponed jobs - new times" "$(print -r -- "$out" | sed 's/^DELAY \([0-9]*\)/Everything moved by \1 min:/')"
}
if [ -z "$CAMPUS_DRY_RUN" ]; then
  hold_out="$(/usr/bin/python3 "$RESCHED" hold 2>&1)"
  if [ "$hold_out" != "NONE" ] && [ -n "$hold_out" ]; then held=1; fi
  trap 'release_held; rm -rf "$LOCKDIR"' EXIT
  trap 'exit 130' INT TERM HUP
  JOBS_RE='Launchers/scheduled_(instagram|whatsapp_posters|bangles_likes|mp_replies|twitter|x_engage|linkedin_likes|designer_comment|suneelcoach_comment|weekly_instagram_comments|responses|email_actions|email_reply_needed|archive_job_mails|telegram_cleanup|inbox_hiring|pumble_digest)\.sh|run_single_wave\.sh|send_posters\.py|college_suite|engage_x\.py|like_founders\.py|reply_to_mps\.py|comment_designer\.py|comment_weekly\.py'
  busy="$(pgrep -fl "$JOBS_RE" | sed -E 's|^[0-9]+ ||; s|.*/||' | sort -u | head -5)"
  tg "Campus Script started - other jobs postponed" "$( [ -n "$held" ] && echo "Postponed (today only, at least 45 min):
$hold_out" || echo "Nothing postponed (started at $(date +%H:%M), outside 19:00-22:00 or nothing due).")$( [ -n "$busy" ] && echo "

Waiting for the running job(s) to finish first:
$busy
The hotspot switch and the searches start after that." )"
  w=0
  while pgrep -f "$JOBS_RE" >/dev/null; do
    [ $((w % 10)) -eq 0 ] && echo "$(date +%H:%M) waiting for running job(s) to finish: $(pgrep -fl "$JOBS_RE" | sed -E 's|^[0-9]+ ||; s|.*/||' | sort -u | tr '\n' ' ')"
    if [ "$w" -ge 200 ]; then                      # 100 min
      tg "⚠️ Campus Script NOT run" "Other jobs were still running after 100 min - the Campus Script gave up. The postponed jobs run again now (+45 min)."
      exit 1
    fi
    sleep 30; w=$((w + 1))
  done
  [ "$w" -gt 0 ] && echo "$(date +%H:%M) running job(s) finished after $((w / 2)) min - starting the Campus Script"
fi
echo "Switching the Wi-Fi to the phone hotspot (Cookie) ..."
if ! /bin/zsh "$SWITCH" mobile; then
  echo "The hotspot 'Cookie' was not found / no internet on it - the Campus Script does NOT run. Turn the phone hotspot on and start again."
  /bin/zsh "$SWITCH" home >/dev/null 2>&1      # make sure the Mac is back on the home broadband
  tg "⚠️ Campus Script NOT run" "The phone hotspot 'Cookie' was not found (or had no internet). The Mac stays on the home broadband (Misty_5G).
ACTION - turn the phone hotspot on and start the Campus Script again.$( [ -n "$held" ] && echo " The postponed jobs run again (+45 min).")"
  exit 1                                              # the EXIT trap releases the held jobs and the lock
fi
IP="$(/usr/bin/curl -s -m 8 https://api.ipify.org || echo '?')"    # written to the log and shown on Telegram
tg "Internet switched: phone hotspot" "Campus Script${CAMPUS_DRY_RUN:+ DRY RUN}: the Mac is now on the phone hotspot 'Cookie' (public IP $IP). It switches back to the home broadband (Misty_5G) when the run ends."
if [ -n "$CAMPUS_DRY_RUN" ]; then   # 2026-12-29: test of the Wi-Fi switches only - no searches, no IP line in the log
  echo "DRY RUN: on the hotspot (IP $IP). No Campus searches. Switching back in 20 s ..."
  trap 'rm -rf "$LOCKDIR"; /bin/zsh "$SWITCH" home && tg "Internet switched: home broadband" "Campus Script DRY RUN finished: the Mac is back on the home broadband Misty_5G (public IP $(/usr/bin/curl -s -m 8 https://api.ipify.org || echo "?"))." || tg "⚠️ Internet NOT switched back" "DRY RUN: could not switch back to Misty_5G. ACTION - pick Misty_5G in the Wi-Fi menu."' EXIT
  sleep 20
  exit 0
fi
export CAMPUS_PUBLIC_IP="$IP"
export CAMPUS_HOME_AFTER_GOOGLE=1   # 2026-12-31 user: back to Misty_5G as soon as the Google searches are done
HOME_MARK=/tmp/campus_home_switched; rm -f "$HOME_MARK"
export MOBILE_RUN_SELF=1       # this run's own jobs ignore the flag below (other scheduled jobs still skip)
FLAG=/Volumes/Seagate/Launchers/MOBILE_DATA_RUN.flag      # every other scheduled job skips while this exists
printf '%s\nCampus Script\n' $$ > "$FLAG"
# 2026-12-25 (user): a running email campaign (elasticmail send_emails.py) is PAUSED for the mobile-data run and
# resumed when this launcher ends (also on Ctrl+C). Each email is recorded as sent, so nothing is lost or repeated.
EMAIL_PIDS="$(pgrep -f 'send_emails.py' | tr '\n' ' ')"
if [ -n "$EMAIL_PIDS" ]; then
  kill -STOP ${=EMAIL_PIDS} 2>/dev/null && echo "Email campaign PAUSED (pid $EMAIL_PIDS) - it resumes when the Campus Script ends."
fi
resume_email() { [ -n "$EMAIL_PIDS" ] && kill -CONT ${=EMAIL_PIDS} 2>/dev/null && echo "Email campaign RESUMED (pid $EMAIL_PIDS)."; }
back_home() {   # 2026-12-29 (user): end of the run (also Ctrl+C / hard stop) -> home broadband + Telegram
  # 2026-12-31 (user): run_full_automation.py already switches to Misty_5G right after the Google searches
  # (CAMPUS_HOME_AFTER_GOOGLE=1); then the end only checks it is still there (no second Telegram).
  if [ -f "$HOME_MARK" ]; then
    rm -f "$HOME_MARK"
    if /bin/zsh "$SWITCH" home >/dev/null 2>&1; then
      echo "Already back on the home broadband (switched after the Google searches)."; return 0
    fi
  fi
  echo "Switching the Wi-Fi back to the home broadband (Misty_5G) ..."
  if /bin/zsh "$SWITCH" home; then
    tg "Internet switched: home broadband" "Campus Script finished: the Mac is back on the home broadband 'Misty_5G' (public IP $(/usr/bin/curl -s -m 8 https://api.ipify.org || echo '?'))."
  else
    tg "⚠️ Internet NOT switched back" "Campus Script finished, but the Mac could not switch back to the home broadband 'Misty_5G'.
ACTION - pick Misty_5G in the Wi-Fi menu (scheduled jobs need the home broadband)."
  fi
}
trap 'rm -f "$FLAG"; resume_email; back_home; release_held; rm -rf "$LOCKDIR"' EXIT
trap 'exit 130' INT TERM HUP
END="$(date -v+60M '+%H:%M')"   # 2026-12-27 user: 19:00-20:00 (was 75 min); LATEST="$(date -v+10M '+%H:%M')"
echo "Running the Campus Script now (hard stop $END). Log: /Volumes/Seagate/Launchers/logs/scheduled_campus_hiring.log"
# 2026-12-27 (user): compare with the IP of the last run on an EARLIER day (yesterday's run); same IP -> Telegram
# warning (the phone kept its mobile IP, so Google may still remember it). The run itself goes on.
CLOG=/Volumes/Seagate/Launchers/logs/scheduled_campus_hiring.log
PREV_LINE="$(grep -a 'on demand, public IP' "$CLOG" 2>/dev/null | grep -av "^$(date '+%Y-%m-%d') " | tail -1)"
PREV_IP="${PREV_LINE##* }"; PREV_DAY="${PREV_LINE%% *}"
if [ "$IP" = "?" ] || [ -z "$IP" ]; then
  echo "IP check: this run's public IP could not be read - not compared."
elif [ -n "$PREV_IP" ] && [ "$IP" = "$PREV_IP" ]; then
  echo "WARNING: public IP $IP is the SAME as the last run ($PREV_DAY)."
  echo "$(date '+%Y-%m-%d %H:%M:%S') IP check: SAME as $PREV_DAY ($IP) - Telegram warning sent" >> "$CLOG"
  CAMPUS_IP_MSG="Campus Script: the public IP $IP is the SAME as on $PREV_DAY. Google may still remember this IP (more blocks). ACTION - if you want a new IP: turn the phone's mobile data (or flight mode) off and on, then start the Campus Script again. The run continues now." \
  /usr/bin/python3 -c 'import os,sys; sys.path.insert(0,"/Volumes/Seagate/Claudes/shared"); from ntfy_gate import _telegram; _telegram("⚠️ WARNING\nCampus Script: same IP as yesterday", os.environ["CAMPUS_IP_MSG"])' \
    || echo "(Telegram warning could not be sent)"
else
  echo "IP check: new public IP $IP (last run ${PREV_DAY:-none}: ${PREV_IP:-none})."
fi
echo "$(date '+%Y-%m-%d %H:%M:%S') on demand, public IP $IP" >> "$CLOG"
# 2027-01-01 (user): progress also in this window, with a percentage (the run itself writes to the log)
/bin/zsh /Volumes/Seagate/Launchers/scheduled_campus_hiring.sh "$END" "$LATEST" &
RUN_PID=$!
trap 'pkill -TERM -P $RUN_PID 2>/dev/null; kill -TERM $RUN_PID 2>/dev/null; kill $PROG_PID 2>/dev/null; exit 130' INT TERM HUP
/usr/bin/python3 -u /Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn/09_Full_Automation/campus_progress.py "$CLOG" "$RUN_PID" &
PROG_PID=$!
wait $RUN_PID
rc=$?
sleep 2; kill $PROG_PID 2>/dev/null
tail -5 /Volumes/Seagate/Launchers/logs/scheduled_campus_hiring.log
echo "Finished (exit $rc). You can switch the Mac back to the home Wi-Fi."
exit $rc
