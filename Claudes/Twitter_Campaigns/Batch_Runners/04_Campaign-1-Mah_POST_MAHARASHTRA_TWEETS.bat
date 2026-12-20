@echo off
title Twitter Campaigns - Campaign-1-Mah - Post to all Maharashtra handles
cd /d E:\Claudes\Twitter_Campaigns\Python_Scripts
echo =============================================
echo   Posting campaign tweets to ALL remaining
echo   Maharashtra handles (pause between tweets)
echo =============================================
python -u run_state_campaign.py --state Maharashtra --campaign internsafar_merchandiser_navi_mumbai
echo.
echo Script finished. This window closes in 2 minutes.
ping -n 121 127.0.0.1 >nul
