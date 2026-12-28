#!/bin/zsh
# CAMPUS SCRIPT - on demand only (user 2026-12-24). Google searches for campus / TPO LinkedIn posts, then extraction,
# report and the clean CSV on Telegram. Run it ONLY when the Mac is on MOBILE DATA (phone hotspot): the home Wi-Fi IP
# gets Google blocks. Best time 19:00-20:00 (kept free of other jobs; user 27 Dec). Hard stop 60 min.
# Same steps as the old 16:35 schedule (Launchers/scheduled_campus_hiring.sh, now with on-demand times).
# 2026-12-25 (user): no network check and no question here - Sandeep checks the mobile data himself.
IP="$(/usr/bin/curl -s -m 8 https://api.ipify.org || echo '?')"    # written to the log and shown on Telegram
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
trap 'rm -f "$FLAG"; resume_email' EXIT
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
