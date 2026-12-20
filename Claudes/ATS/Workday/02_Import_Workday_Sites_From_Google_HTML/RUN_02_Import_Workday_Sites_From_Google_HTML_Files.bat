@echo off
setlocal
title Import Workday sites from saved Google HTML
cd /d "%~dp0..\.."
echo.
echo === Script 2: Import Workday sites from "Workday-Search*.html" and list their open jobs ===
echo Project: %CD%
echo.
python "%~dp0import_workday_sites.py" --expand %*
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" (
  echo Script 2 finished with error code %ERR%.
  pause
  exit /b %ERR%
)
echo Script 2 finished.
pause
endlocal
