@echo off
title Twitter Campaigns - Post Next Tweet
cd /d E:\Claudes\Twitter_Campaigns\Python_Scripts
echo =============================================
echo   Posting ONE campaign tweet (next handle)
echo =============================================
python -u run_campaign_tweet.py
echo.
echo Script finished. This window closes in 2 minutes.
ping -n 121 127.0.0.1 >nul
