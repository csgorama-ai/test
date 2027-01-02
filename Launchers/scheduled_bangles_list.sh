#!/bin/zsh
# @bangles65: add investor accounts to the X List "Investors" (user 2027-01-01), x_add_to_list.py, 10 per cycle, 6 cycles a day.
# Cycles 07:20 10:00 12:50 16:20 18:55 22:20 (35 min each). Same @bangles65 Firefox (port 2830) as the other X jobs.
# launchd com.sandeep.twitter.bangles.list.HHMM -> helper_scripts/bangles_list_HHMM.command.
# Done when x_add_to_list.py says "nothing left to add" - then unload the 6 plists.
PROJECT="/Volumes/Seagate/Claudes/Twitter_Campaigns"
RUN_LABEL="${1:-16:00}"
END_BY="${2:-16:50}"
MAXN="${3:-10}"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"
mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_bangles_list.log" 2>&1
source /Volumes/Seagate/Launchers/preflight.sh
preflight "X list (@bangles65)" "$PROJECT/firefox_profile" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') X list @bangles65 run $RUN_LABEL (max $MAXN, ends $END_BY)"
busy() {
  pgrep -f 'run_easy_apply_firefox.py|run_double_prove_cycles.sh' >/dev/null && { echo "LinkedIn daily job"; return 0; }
  pgrep -f 'run_other_states_campaign.py|reply_to_mps.py|delete_tweets_once.py|like_founders.py' >/dev/null && { echo "another Twitter run"; return 0; }
  pgrep -f 'x_follow_investors.py|x_find_investors.py|x_investor_likes_special.py|x_unfollow_below_marker.py|x_add_to_list.py' >/dev/null && { echo "another @bangles65 X run"; return 0; }
  pgrep -f 'engage_x.py|scheduled_x_engage.sh' >/dev/null && { echo "the @AppKiAawaz X run (one X activity at a time)"; return 0; }
  return 1
}
source /Volumes/Seagate/Launchers/hard_stop.sh
while what="$(busy)"; do
  if [ "$(minutes_until $END_BY)" -lt 15 ]; then
    echo "SKIPPED: $what still running and less than 15 min left before $END_BY."; exit 0
  fi
  echo "$(date '+%H:%M') waiting: $what is running..."
  sleep 60
done
cd "$PROJECT/Python_Scripts" || { echo "ERROR: $PROJECT not found (Seagate connected?)"; exit 1; }
left=$(minutes_until $END_BY)
[ "$left" -lt 15 ] && { echo "SKIPPED: less than 15 min left before $END_BY."; exit 0; }
echo "$(date '+%H:%M') hard stop in $left min (window ends $END_BY)"
hard_stop_watchdog "$left"
caffeinate -i python3 -u x_add_to_list.py --max "$MAXN" --until "$END_BY" < /dev/null
rc=$?
pkill -f -- "-profile $PROJECT/firefox_profile" 2>/dev/null
pkill -f "geckodriver.*--marionette-port 2830" 2>/dev/null
echo "$(date '+%Y-%m-%d %H:%M:%S') X list run finished, exit $rc"
exit $rc
