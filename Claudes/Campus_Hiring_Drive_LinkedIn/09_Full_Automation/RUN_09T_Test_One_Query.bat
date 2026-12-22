@echo off
setlocal
title Script 9 TEST - one campus query, then extraction
cd /d "%~dp0"
echo.
echo === Script 9 TEST: only "Calling All TPOs", full 5-day window; the days are NOT recorded as covered ===
echo Then Script 08 extraction and the Script 04 report, as in the full run.
echo.
python "%~dp0run_full_automation.py" --only "Calling All TPOs" --force %*
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" echo Test finished with code %ERR%.
pause
endlocal
