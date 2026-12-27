@echo off
title Dry Run - Send VIT Student Internship Form Outreach Email
chcp 65001 >nul
cls

echo ====================================================================
echo      [DRY RUN] VIT INTERNSHIP SELECTION FORM EMAIL TEST
echo ====================================================================
echo.
echo Sender Account : placementhubsupport@gmail.com (College_Only)
echo Target         : sandeepjain200019@gmail.com (Owner Test Email)
echo.
echo Press ANY KEY to START the dry-run test...
echo ====================================================================
pause

cd /d "%~dp0"
python send_vit_internship_emails.py --dry-run

echo.
echo ====================================================================
echo Dry-run execution finished.
echo Press ANY KEY to exit...
echo ====================================================================
pause
