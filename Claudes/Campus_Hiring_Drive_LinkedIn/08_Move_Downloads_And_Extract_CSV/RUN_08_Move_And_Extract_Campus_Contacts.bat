@echo off
setlocal
title Script 8 - move SingleFile downloads and extract campus CSV
cd /d "%~dp0"
echo.
echo === Script 8: move downloads + extract CSV ===
echo Moves campus SingleFile HTML from the LinkedIn 07\downloads folder into inbox\
echo then opens LinkedIn posts and profiles, saves each as HTML under
echo saved_linkedin_posts\ and saved_linkedin_profiles\,
echo and extracts Name, College, Email, Phone, Profile URL into csv\campus_contacts_HHMM.csv.
echo No emails are sent.
echo Close any open csv\campus_*.csv in Excel before running.
echo.
python "%~dp0move_and_extract.py" %*
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" echo Script 8 finished with code %ERR%.
pause
endlocal
