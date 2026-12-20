#!/bin/zsh
# 2026-12-17 user: when the phone 1 approach test (--plan run) is over, do not wait for Sandeep: resume the Bizathon
# campaign from where it stopped with a batch of 10 (+ the 9860090620 control copy), and tell him on Telegram.
LOG=/Volumes/Seagate/Launchers/logs/scheduled_rcs.log
while pgrep -f -- '--plan' >/dev/null; do sleep 20; done
sleep 30
cd /Volumes/Seagate/Claudes/ATS && python3 -c "
import sys; sys.path.insert(0, '/Volumes/Seagate/Claudes/shared')
from ntfy_gate import _telegram
_telegram('RCS phone 7249072620 (Bizathon): approach test finished, campaign resumed',
          'Batch of 10 started now from where it stopped, plus the copy to 9860090620. Check the copy on your phone.')"
echo "================ $(date '+%Y-%m-%d %H:%M:%S') resume after approach test (10)" >> "$LOG"
/Volumes/Seagate/Launchers/scheduled_rcs.sh 10 >> "$LOG" 2>&1
