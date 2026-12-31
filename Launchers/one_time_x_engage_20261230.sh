#!/bin/zsh
# ONE-TIME (user 2026-12-30 17:36): full @AppKiAawaz run (3 cycles x 3 likes + 1 follow) on the new Firefox.
# Starts after the 17:45 WhatsApp send has finished; hard stop at 18:28 (LinkedIn Easy Apply 18:30). Delete after 31 Dec.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
exec >> /Volumes/Seagate/Launchers/logs/scheduled_x_engage.log 2>&1
until [ "$(date +%H%M)" -ge 1746 ]; do sleep 20; done          # the WhatsApp run starts 17:45
for i in $(seq 1 80); do pgrep -f send_posters.py >/dev/null || break; sleep 30; done
pgrep -f send_posters.py >/dev/null && { echo "$(date '+%F %T') ONE-TIME @AppKiAawaz: WhatsApp still sending - not run"; exit 0; }
sleep 20
source /Volumes/Seagate/Launchers/hard_stop.sh
left=$(minutes_until 18:28)
echo "================ $(date '+%Y-%m-%d %H:%M:%S') ONE-TIME X engagement @AppKiAawaz (3 cycles, Firefox), hard stop in $left min"
[ "$left" -lt 15 ] && { echo "SKIPPED: less than 15 min before 18:28"; exit 0; }
cd /Volumes/Seagate/Claudes/Twitter_AppKiAawaz_Engage || exit 1
hard_stop_watchdog "$left"
caffeinate -i python3 -u engage_x.py --cycles 3 --likes 3 --follows 1 < /dev/null
rc=$?
pkill -f -- "-profile $HOME/Downloads/Claudes/Twitter_AppKiAawaz/firefox_profile" 2>/dev/null
pkill -f "geckodriver.*--marionette-port 2833" 2>/dev/null
echo "$(date '+%Y-%m-%d %H:%M:%S') ONE-TIME X engagement finished, exit $rc"
