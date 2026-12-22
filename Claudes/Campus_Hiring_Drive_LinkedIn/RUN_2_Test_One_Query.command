#!/bin/zsh
# TEST (Mac; was RUN_09T_Test_One_Query.bat): the full automation with ONE query ("Calling All TPOs"),
# days not recorded. Ends with the CSV on Telegram.
cd "/Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn" || { echo "Seagate disk not connected"; read -k1; exit 1; }
/Library/Frameworks/Python.framework/Versions/3.13/bin/python3 -u 09_Full_Automation/run_full_automation.py --only "Calling All TPOs" --force "$@"
echo; echo "Test finished (exit $?) - press any key to close."; read -k1
