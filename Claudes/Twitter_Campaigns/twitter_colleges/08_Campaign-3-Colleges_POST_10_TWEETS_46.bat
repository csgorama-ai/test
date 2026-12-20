@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0" >nul
title Twitter Campaigns - Campaign-3 - InternSafar colleges (10 tweets)
cd /d E:\Claudes\Twitter_Campaigns\Python_Scripts
echo =============================================
echo   Posting ONE cycle (10 tweets) of the
echo   InternSafar direct-to-colleges campaign
echo   2 handles per tweet + state CM handle(s);
echo   Punjab first, then original sequence
echo =============================================
python -u run_other_states_campaign.py --campaign internsafar_colleges --max 10
echo.
echo Script finished. This window closes in 2 minutes.
ping -n 121 127.0.0.1 >nul
exit
