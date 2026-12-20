#!/bin/zsh
# ON-DEMAND RERUN (user 2026-12-17) - phone 2 (8275472153), campaign gpt_guru_2027.
# The last 20 numbers this phone attempted TODAY: opens each chat; where the message and/or the image is missing
# (incl. numbers skipped as "no RCS" - waits up to 30 s for RCS), sends what is missing. RCS only: a chat that stays
# "Text message" is left. Numbers that now get through are marked sent and taken off the block list.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
cd "/Volumes/Seagate/Claudes/Mumbai_Colleges_RCS" || { echo "Seagate disk not connected"; sleep 20; exit 1; }
if pgrep -f -- 'rcs_sender_mumbai_colleges.py.*--sender 2' >/dev/null; then
  echo "Phone 2's campaign run is still going - run the rerun after it has finished."; sleep 20; exit 1
fi
echo "================================================="
echo "  RERUN last 20 numbers - phone 2 (8275472153), gpt_guru_2027"
echo "================================================="
caffeinate -i python3 -u rcs_sender_mumbai_colleges.py --live --sender 2 --campaign gpt_guru_2027 --rerun --hard-stop-minutes 45 < /dev/null
rc=$?
pkill -f -- "$( [ 2 = 1 ] && echo Mumbai_Colleges_RCS/user_data_sms || echo RCS_8275472153/edge_profile )" 2>/dev/null   # close its browser
echo "Finished (exit $rc). This window closes in 20 seconds."
sleep 20
exit $rc
