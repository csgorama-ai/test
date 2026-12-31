#!/bin/zsh
# ONE-TIME (user 2026-12-30 17:52): after the running @AppKiAawaz run, ONE more cycle with the new order
# (3 likes straight away, then 1-2 min scrolling, then the follow). LinkedIn Easy Apply wave 3 (18:30) is held back
# until this cycle is done, then started (no overlap). Hard stop 15 min. Delete after 31 Dec.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
exec >> /Volumes/Seagate/Launchers/logs/scheduled_x_engage.log 2>&1
LA=~/Library/LaunchAgents/com.sandeep.linkedin.easyapply.wave3.plist
held=""
if [ "$(date +%H%M)" -lt 1830 ] && launchctl list | grep -q "com.sandeep.linkedin.easyapply.wave3$"; then
  launchctl unload "$LA" && held=1 && echo "$(date '+%H:%M:%S') ONE-TIME b: LinkedIn Easy Apply wave 3 held back until the X cycle is done"
fi
while pgrep -f 'one_time_x_engage_20261230.sh|engage_x.py' >/dev/null; do sleep 15; done
sleep 20
echo "================ $(date '+%Y-%m-%d %H:%M:%S') ONE-TIME X engagement @AppKiAawaz - NEW ORDER (1 cycle: likes first, then scroll, then follow)"
pgrep -f send_posters.py >/dev/null && echo "WhatsApp sending - waiting" && while pgrep -f send_posters.py >/dev/null; do sleep 30; done
source /Volumes/Seagate/Launchers/hard_stop.sh
cd /Volumes/Seagate/Claudes/Twitter_AppKiAawaz_Engage || exit 1
hard_stop_watchdog 15
caffeinate -i python3 -u engage_x.py --cycles 1 --likes 3 --follows 1 < /dev/null
pkill -f -- "-profile $HOME/Downloads/Claudes/Twitter_AppKiAawaz/firefox_profile" 2>/dev/null
pkill -f "geckodriver.*--marionette-port 2833" 2>/dev/null
echo "$(date '+%Y-%m-%d %H:%M:%S') ONE-TIME X engagement (new order) finished"
if [ -n "$held" ]; then
  sleep 20
  launchctl load "$LA" && launchctl start com.sandeep.linkedin.easyapply.wave3 && echo "$(date '+%H:%M:%S') LinkedIn Easy Apply wave 3 started now (was held back)"
fi
