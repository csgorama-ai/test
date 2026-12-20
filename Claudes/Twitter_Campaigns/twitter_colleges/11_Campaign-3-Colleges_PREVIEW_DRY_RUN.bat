@echo off
title Twitter Campaigns - Campaign-3-Colleges - Preview next tweet (dry run)
cd /d E:\Claudes\Twitter_Campaigns\Python_Scripts
python -u run_other_states_campaign.py --campaign internsafar_colleges --dry-run
echo.
echo Script finished. This window closes in 2 minutes.
ping -n 121 127.0.0.1 >nul
