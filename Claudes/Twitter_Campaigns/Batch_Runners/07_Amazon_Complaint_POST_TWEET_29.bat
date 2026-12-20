@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0" >nul 2>&1
title Twitter - Amazon Complaint Tweet (@AmazonHelp @amazonIN)
cd /d E:\Claudes\Twitter_Campaigns\Python_Scripts
echo =============================================
echo   Posting Amazon complaint tweet
echo   @AmazonHelp @amazonIN - IFB washing machine
echo   installation technician complaint
echo =============================================
python -u post_amazon_complaint_tweet.py
echo.
echo Script finished. This window closes in 2 minutes.
ping -n 121 127.0.0.1 >nul
exit /b 0
