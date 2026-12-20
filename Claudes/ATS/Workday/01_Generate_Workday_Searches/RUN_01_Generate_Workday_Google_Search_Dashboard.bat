@echo off
setlocal
title Generate Workday Google search dashboard
cd /d "%~dp0..\.."
echo.
echo === Script 1: Generate Google searches that find Workday career sites ===
echo Project: %CD%
echo Opens workday_searches.html in Edge. Save each result page as "Workday-Search (n).html" here.
echo.
python "%~dp0generate_workday_searches.py" %*
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" (
  echo Script 1 finished with error code %ERR%.
  pause
  exit /b %ERR%
)
echo Script 1 finished.
pause
endlocal
