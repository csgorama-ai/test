@echo off
title Send VIT Student Internship Form Outreach Emails (Brevo)
chcp 65001 >nul
cls

echo ====================================================================
echo      VIT INTERNSHIP SELECTION FORM EMAIL OUTREACH CAMPAIGN
echo ====================================================================
echo.
echo Sender Account : placementhubsupport@gmail.com (College_Only)
echo Data Source    : /Users/sandeepjain/Downloads/Claudes/VITInternships/Students/Students1.xlsx
echo Database       : /Users/sandeepjain/Downloads/Claudes/VITInternships/Students/vit_students_outreach.db
echo.
echo Press ANY KEY to START sending student outreach emails...
echo ====================================================================
pause

cd /d "%~dp0"
python send_vit_internship_emails.py

echo.
echo ====================================================================
echo Campaign execution finished.
echo Press ANY KEY to exit...
echo ====================================================================
pause
