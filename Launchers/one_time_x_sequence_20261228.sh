#!/bin/zsh
# ONE-TIME (user 2026-12-28 night): run both X accounts in sequence. The @bangles65 likes run (started 23:46) goes
# first; when it has finished, @AppKiAawaz engagement runs (2 cycles, 3 likes + 1 follow each) and stops by 00:45,
# before the 00:50 Instagram run. Not scheduled again - delete after 29 Dec.
PROJECT="/Volumes/Seagate/Claudes/Twitter_AppKiAawaz_Engage"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
exec >> /Volumes/Seagate/Launchers/logs/scheduled_x_engage.log 2>&1
echo "================ $(date '+%Y-%m-%d %H:%M:%S') ONE-TIME X engagement @AppKiAawaz (after the @bangles65 likes run)"
for i in $(seq 1 30); do
  pgrep -f 'like_founders.py|scheduled_bangles_likes.sh' >/dev/null || break
  sleep 30
done
pgrep -f 'like_founders.py|scheduled_bangles_likes.sh' >/dev/null && { echo "SKIPPED: @bangles65 run still going after 15 min"; exit 0; }
sleep 20                                            # let the @bangles65 Firefox close
source /Volumes/Seagate/Launchers/preflight.sh
preflight "X engagement (@AppKiAawaz) one-time" "$HOME/Downloads/Claudes/Twitter_AppKiAawaz/edge_profile" || exit 0
source /Volumes/Seagate/Launchers/hard_stop.sh
HS=40; left=$(minutes_until 00:45)
[ "$left" -lt 15 ] && { echo "SKIPPED: less than 15 min left before 00:45"; exit 0; }
[ "$left" -lt "$HS" ] && HS=$left
echo "$(date '+%H:%M') hard stop in $HS min (ends by 00:45, Instagram at 00:50)"
cd "$PROJECT" || exit 1
hard_stop_watchdog "$HS"
caffeinate -i python3 -u engage_x.py --cycles 2 --likes 3 --follows 1 < /dev/null
rc=$?
pkill -f -- "--user-data-dir=$HOME/Downloads/Claudes/Twitter_AppKiAawaz/edge_profile" 2>/dev/null
echo "$(date '+%Y-%m-%d %H:%M:%S') ONE-TIME X engagement finished, exit $rc"
exit "$rc"
