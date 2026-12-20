@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0" >nul
title Twitter Campaigns - Campaign-2 - InternSafar cascade (20 tweets)
cd /d E:\Claudes\Twitter_Campaigns\Python_Scripts
echo =============================================
echo   Posting ONE cycle (20 tweets) of the
echo   InternSafar cascade-to-colleges campaign
echo   2 handles per tweet + state CM handle(s);
echo   Punjab first, then original sequence
echo =============================================
python -u run_other_states_campaign.py --campaign internsafar_cascade_to_colleges
echo.
echo Script finished. This window closes in 2 minutes.
ping -n 121 127.0.0.1 >nul
exit
