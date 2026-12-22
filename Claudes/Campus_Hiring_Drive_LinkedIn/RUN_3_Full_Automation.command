#!/bin/zsh
# DAILY RUN (Mac; was RUN_09_Full_Automation_Unattended.bat): 8 Google searches -> open the LinkedIn posts ->
# contacts CSV -> HTML report -> CSV on Telegram. Unattended; also what the schedule starts.
# A Google block stops the searches for this run (45-min cool-down); the rest still runs.
cd "/Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn" || { echo "Seagate disk not connected"; exit 1; }
/Library/Frameworks/Python.framework/Versions/3.13/bin/python3 -u 09_Full_Automation/run_full_automation.py "$@"
