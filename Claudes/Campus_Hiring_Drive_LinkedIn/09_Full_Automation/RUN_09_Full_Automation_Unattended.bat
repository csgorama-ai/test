@echo off
setlocal
title Script 9 - Campus Hiring Drive, fully automatic
cd /d "%~dp0"
echo.
echo === Script 9: campus searches + save + extraction, NOBODY NEEDED AT THE PC ===
echo   1. Campus Google searches (7 queries, page 1) in the automation Edge, 20-45 s apart.
echo      Each results page is saved by SingleFile auto-save, or by the script itself if auto-save is off.
echo      "No results" pages are checked with a control search; a Google block drops that query only.
echo   2. Script 08: moves the saved pages, opens the LinkedIn posts and profiles (Edge repairs itself),
echo      writes csv\campus_contacts_HHMM.csv and csv\campus_posts_HHMM.csv.
echo   3. Script 04: status report in data\reports\ (not opened).
echo A step that hangs or crashes is restarted and carries on where it stopped.
echo If LinkedIn Script 7 / 9 / 10 is running, it waits until that has finished (same Edge).
echo Close any csv\campus_*.csv open in Excel. No emails are sent.
echo Log: 09_Full_Automation\logs\full_auto_YYYY-MM-DD.log
echo.
python "%~dp0run_full_automation.py" %*
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" echo Script 9 finished with code %ERR% - see the summary above.
pause
endlocal
