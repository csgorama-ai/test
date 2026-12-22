#!/bin/zsh
# ONE TIME (Mac, 2026-12-21; was RUN_07A_Setup_Browser.bat): opens the project's own Edge
# (profile ~/Downloads/Claudes/Campus_Hiring_Drive/edge_profile, port 9333) with the SingleFile add-on page and Google.
#   1. Add SingleFile to Edge.  2. Sign in to Google (and LinkedIn) in this Edge.  3. Follow the steps in this window.
cd "/Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn" || { echo "Seagate disk not connected"; read -k1; exit 1; }
mkdir -p "$HOME/Downloads/Claudes/Campus_Hiring_Drive"
/Library/Frameworks/Python.framework/Versions/3.13/bin/python3 -u 07_Automated_Search_Launcher/run_search_and_save.py --setup
echo; echo "Setup finished - press any key to close."; read -k1
