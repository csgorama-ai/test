@echo off
setlocal
title Apply to pending Workday jobs (LIVE - registers and submits)
cd /d "%~dp0..\.."
echo.
echo === Script 3 (LIVE): registers accounts (shared user id/password) and SUBMITS real applications ===
echo Project: %CD%
echo Default: 1 job per run (config\settings.json max_per_run). Credentials: data\ats_credentials.json
echo.
set /p OK=Type YES to continue: 
if /i not "%OK%"=="YES" exit /b 1
python "%~dp0apply_workday_jobs.py" --live %*
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" (
  echo Script 3 finished with error code %ERR%.
  pause
  exit /b %ERR%
)
echo Script 3 finished.
pause
endlocal
