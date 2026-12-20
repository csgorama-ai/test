@echo off
setlocal
title Run Workday searches in Brave and save result pages
cd /d "%~dp0..\.."
echo.
echo === Script 1B: run searches in Brave, save each results page into downloaded\ ===
echo Project: %CD%
echo Settings: config\settings.json -^> search_automation (engine, pages_per_query, max_queries_per_run, pauses)
echo Stops at any captcha. Afterwards run 00_Run_Full_Pipeline\RUN_00_... to import and apply.
echo.
python "%~dp0run_searches_in_brave.py" %*
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" (
  echo Script 1B finished with error code %ERR%.
  pause
  exit /b %ERR%
)
echo Script 1B finished.
pause
endlocal
