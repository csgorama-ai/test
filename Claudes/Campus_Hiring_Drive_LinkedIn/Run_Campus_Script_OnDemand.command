#!/bin/zsh
# CAMPUS SCRIPT - on demand only (user 2026-12-24). Google searches for campus / TPO LinkedIn posts, then extraction,
# report and the clean CSV on Telegram. Run it ONLY when the Mac is on MOBILE DATA (phone hotspot): the home Wi-Fi IP
# gets Google blocks. Best time 22:00-23:00 (kept free of other jobs; user 29 Dec, was 19:00-20:00). Hard stop 60 min.
# Same steps as the old 16:35 schedule (Launchers/scheduled_campus_hiring.sh, now with on-demand times).
# 2026-12-29 (user): the launcher switches the Wi-Fi itself: START -> phone hotspot "Cookie" (no hotspot found = the
# Campus Script does NOT run), END (also after Ctrl+C / hard stop) -> home broadband "Misty_5G". A Telegram at both
# switches. Switching: /Volumes/Seagate/Launchers/Switch_WiFi.command (saved passwords, waits for the internet).
# 2026-12-29: ONE copy only. On 29 Dec 20:24 the launcher started twice; the second copy skipped and, on its way
# out, switched the Wi-Fi back to Misty_5G in the middle of the first copy's run (Google CAPTCHA at 20:31).
# A second copy now stops here - before any Wi-Fi switch, Telegram or trap.
LOCKDIR=/tmp/campus_launcher.lock
if ! mkdir "$LOCKDIR" 2>/dev/null; then
  other="$(cat "$LOCKDIR/pid" 2>/dev/null)"
  if [ -n "$other" ] && kill -0 "$other" 2>/dev/null; then
    echo "The Campus Script is ALREADY running (pid $other) - this second copy stops now (no Wi-Fi switch)."
    exit 0
  fi
  rm -rf "$LOCKDIR"; mkdir "$LOCKDIR" 2>/dev/null || { echo "could not take the Campus lock - not started"; exit 1; }
fi
echo $$ > "$LOCKDIR/pid"
# 2026-12-29 (user): also no Campus run that was started some other way (the old schedule, a script by hand ...)
running="$(pgrep -fl 'scheduled_campus_hiring.sh|09_Full_Automation/run_full_automation.py|search_unattended.py|move_and_extract.py' | grep -v "^$$ " | head -3)"
if [ -n "$running" ]; then
  echo "A Campus run is ALREADY going - this copy stops now (no Wi-Fi switch):"; print -r -- "$running" | cut -c1-120
  rm -rf "$LOCKDIR"; exit 0
fi
SWITCH=/Volumes/Seagate/Launchers/Switch_WiFi.command
tg() { /usr/bin/python3 -c 'import sys; sys.path.insert(0,"/Volumes/Seagate/Claudes/shared"); from ntfy_gate import _telegram; _telegram(sys.argv[1], sys.argv[2])' "$1" "$2" || echo "(Telegram not sent)"; }
echo "Switching the Wi-Fi to the phone hotspot (Cookie) ..."
if ! /bin/zsh "$SWITCH" mobile; then
  echo "The hotspot 'Cookie' was not found / no internet on it - the Campus Script does NOT run. Turn the phone hotspot on and start again."
  /bin/zsh "$SWITCH" home >/dev/null 2>&1      # make sure the Mac is back on the home broadband
  rm -rf "$LOCKDIR"
  tg "⚠️ Campus Script NOT run" "The phone hotspot 'Cookie' was not found (or had no internet). The Mac stays on the home broadband (Misty_5G).
ACTION - turn the phone hotspot on and start the Campus Script again."
  exit 1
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
  echo "Switching the Wi-Fi back to the home broadband (Misty_5G) ..."
  if /bin/zsh "$SWITCH" home; then
    tg "Internet switched: home broadband" "Campus Script finished: the Mac is back on the home broadband 'Misty_5G' (public IP $(/usr/bin/curl -s -m 8 https://api.ipify.org || echo '?'))."
  else
    tg "⚠️ Internet NOT switched back" "Campus Script finished, but the Mac could not switch back to the home broadband 'Misty_5G'.
ACTION - pick Misty_5G in the Wi-Fi menu (scheduled jobs need the home broadband)."
  fi
}
trap 'rm -f "$FLAG"; resume_email; back_home; rm -rf "$LOCKDIR"' EXIT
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
/bin/zsh /Volumes/Seagate/Launchers/scheduled_campus_hiring.sh "$END" "$LATEST"
rc=$?
tail -5 /Volumes/Seagate/Launchers/logs/scheduled_campus_hiring.log
echo "Finished (exit $rc). You can switch the Mac back to the home Wi-Fi."
exit $rc
