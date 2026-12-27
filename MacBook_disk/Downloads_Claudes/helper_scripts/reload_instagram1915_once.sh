#!/bin/zsh
# One-shot (user 2026-12-22: cancel the 19:15 Instagram job for today only): load it again for tomorrow, then remove myself.
launchctl load ~/Library/LaunchAgents/com.sandeep.instagram.college.daily1915.plist
echo "$(date '+%Y-%m-%d %H:%M:%S') 19:15 Instagram job loaded again" >> /tmp/reload_instagram1915.log
launchctl unload ~/Library/LaunchAgents/com.sandeep.instagram.reload1915.once.plist
rm -f ~/Library/LaunchAgents/com.sandeep.instagram.reload1915.once.plist
