#!/bin/zsh
# LinkedIn (Easy Apply account, Sandeep Jain): like at most 2 posts about investment / founders / builders / grants /
# startups / incubation / accelerators (user 2026-12-26). Daily 05:12 (launchd com.sandeep.linkedin.likes.daily0315, moved from 03:15 on 26 Dec),
# at least 1 h from every Easy Apply wave (03:10, 10:45, 18:30, 23:50). Hard stop 5 min (script) + 6 min (watchdog).
P="/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG_DIR="/Volumes/Seagate/Launchers/logs"; mkdir -p "$LOG_DIR"
exec >> "$LOG_DIR/scheduled_linkedin_likes.log" 2>&1
source /Volumes/Seagate/Launchers/preflight.sh
preflight "LinkedIn likes" "$P/firefox_user_data" || exit 0
echo "================ $(date '+%Y-%m-%d %H:%M:%S') LinkedIn likes (max 2, 5 min)"
# never together with Easy Apply, Instagram, or the X jobs (the X Firefox uses the same automation port 2830)
for i in $(seq 1 20); do
  pgrep -f 'run_easy_apply_firefox.py|run_single_wave.sh|run_double_prove_cycles.sh|scheduled_instagram.sh|college_suite|reply_to_mps.py|like_founders.py|run_other_states_campaign.py' >/dev/null || break
  [ "$i" -eq 20 ] && { echo "SKIPPED: another automation still running after 20 min"; exit 0; }
  sleep 60
done
cd "$P" || exit 1
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 6
caffeinate -i python3 -u src/like_founder_posts.py --max 2 < /dev/null
rc=$?
pkill -f -- "-profile $P/firefox_user_data" 2>/dev/null
echo "$(date '+%Y-%m-%d %H:%M:%S') LinkedIn likes finished, exit $rc"
exit $rc
