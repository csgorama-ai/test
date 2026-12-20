#!/bin/zsh
# 2026-12-17 user: after the current batch of 10, one LONG phone 1 run of 200 (Bizathon), to see whether the missing
# text / image on phone 1 depends on the numbers or on something else. Telegram at the start.
LOG=/Volumes/Seagate/Launchers/logs/scheduled_rcs.log
while pgrep -f 'rcs_sender_mumbai_colleges.py --live --limit 10 ' >/dev/null; do sleep 20; done
sleep 30
cd /Volumes/Seagate/Claudes/ATS && python3 -c "
import sys; sys.path.insert(0, '/Volumes/Seagate/Claudes/shared')
from ntfy_gate import _telegram
_telegram('RCS phone 7249072620 (Bizathon): long run of 200 started',
          'Batch of 10 finished. Long run of 200 started now, plus the copy to 9860090620.')"
echo "================ $(date '+%Y-%m-%d %H:%M:%S') long run (200), user request" >> "$LOG"
RCS_HARD_STOP_MIN=540 /Volumes/Seagate/Launchers/scheduled_rcs.sh 200 >> "$LOG" 2>&1
