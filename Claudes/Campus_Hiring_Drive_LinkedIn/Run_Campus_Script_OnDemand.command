#!/bin/zsh
# CAMPUS SCRIPT - on demand only (user 2026-12-24). Google searches for campus / TPO LinkedIn posts, then extraction,
# report and the clean CSV on Telegram. Run it ONLY when the Mac is on MOBILE DATA (phone hotspot): the home Wi-Fi IP
# gets Google blocks. Best time 19:00-24:00 (kept free of other jobs). Start before 22:45 (hard stop 75 min).
# Same steps as the old 16:35 schedule (Launchers/scheduled_campus_hiring.sh, now with on-demand times).
NET="$(networksetup -getairportnetwork en0 2>/dev/null | sed 's/^Current Wi-Fi Network: //')"
IP="$(/usr/bin/curl -s -m 8 https://api.ipify.org || echo '?')"
echo "Network: ${NET:-?} | public IP: $IP"
echo "Is the Mac on MOBILE DATA (phone hotspot)? Starting in 10 s - press Ctrl+C to stop."
sleep 10
FLAG=/Volumes/Seagate/Launchers/MOBILE_DATA_RUN.flag      # every other scheduled job skips while this exists
printf '%s\nCampus Script\n' $$ > "$FLAG"
trap 'rm -f "$FLAG"' EXIT
END="$(date -v+75M '+%H:%M')"; LATEST="$(date -v+10M '+%H:%M')"
echo "Running the Campus Script now (hard stop $END). Log: /Volumes/Seagate/Launchers/logs/scheduled_campus_hiring.log"
echo "$(date '+%Y-%m-%d %H:%M:%S') on demand, network ${NET:-?}, public IP $IP" >> /Volumes/Seagate/Launchers/logs/scheduled_campus_hiring.log
/bin/zsh /Volumes/Seagate/Launchers/scheduled_campus_hiring.sh "$END" "$LATEST"
rc=$?
tail -5 /Volumes/Seagate/Launchers/logs/scheduled_campus_hiring.log
echo "Finished (exit $rc). Switch the Mac back to the home Wi-Fi."
exit $rc
