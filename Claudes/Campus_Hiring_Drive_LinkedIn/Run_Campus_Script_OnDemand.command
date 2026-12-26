#!/bin/zsh
# CAMPUS SCRIPT - on demand only (user 2026-12-24). Google searches for campus / TPO LinkedIn posts, then extraction,
# report and the clean CSV on Telegram. Run it ONLY when the Mac is on MOBILE DATA (phone hotspot): the home Wi-Fi IP
# gets Google blocks. Best time 19:00-24:00 (kept free of other jobs). Start before 22:45 (hard stop 75 min).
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
END="$(date -v+75M '+%H:%M')"; LATEST="$(date -v+10M '+%H:%M')"
echo "Running the Campus Script now (hard stop $END). Log: /Volumes/Seagate/Launchers/logs/scheduled_campus_hiring.log"
echo "$(date '+%Y-%m-%d %H:%M:%S') on demand, public IP $IP" >> /Volumes/Seagate/Launchers/logs/scheduled_campus_hiring.log
/bin/zsh /Volumes/Seagate/Launchers/scheduled_campus_hiring.sh "$END" "$LATEST"
rc=$?
tail -5 /Volumes/Seagate/Launchers/logs/scheduled_campus_hiring.log
echo "Finished (exit $rc). You can switch the Mac back to the home Wi-Fi."
exit $rc
