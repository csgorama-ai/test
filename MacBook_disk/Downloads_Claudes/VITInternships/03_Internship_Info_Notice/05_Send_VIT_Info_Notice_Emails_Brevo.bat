@echo off
title Send VIT Internship Info Emails (Brevo)
chcp 65001 >nul
cls

echo ====================================================================
echo      VIT INTERNSHIP - INFORMATION EMAIL CAMPAIGN
echo ====================================================================
echo.
echo Subject        : Information about internship
echo Sender Account : placementhubsupport@gmail.com (College_Only)
echo Data Source    : /Users/sandeepjain/Downloads/Claudes/VITInternships/Students/Students1.xlsx
echo Database       : /Users/sandeepjain/Downloads/Claudes/VITInternships/Students/vit_students_outreach.db
echo.
echo Press ANY KEY to START sending info emails...
echo ====================================================================
pause

cd /d "%~dp0"
python send_vit_info_notice_emails.py

echo.
echo ====================================================================
echo Campaign execution finished.
echo Press ANY KEY to exit...
echo ====================================================================
pause
