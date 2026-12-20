@echo off
title Twitter Campaigns - Status
cd /d E:\Claudes\Twitter_Campaigns\Python_Scripts
python -u run_campaign_tweet.py --status
echo.
echo Script finished. This window closes in 2 minutes.
ping -n 121 127.0.0.1 >nul
