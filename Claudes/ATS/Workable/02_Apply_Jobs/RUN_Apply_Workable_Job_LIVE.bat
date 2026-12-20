@echo off
setlocal
title Workable - LIVE apply (SUBMITS real applications)
cd /d "%~dp0.."
echo.
echo === LIVE: fills forms and clicks Submit (real applications in your name) ===
echo No URL: goes through the saved search, ONE job per employer, skipping employers
echo already tried live, until 5 jobs reach Submit. Jobs with unanswered questions are
echo skipped and do not count. A captcha is never solved; that job is recorded and the
echo next employer is tried.
echo.
rem Usage: this.bat [job_url]   (a URL = apply to that one job only)
set "JOB=%~1"
set /p OK=Type YES to submit real applications: 
if /i not "%OK%"=="YES" exit /b 1
if "%JOB%"=="" (
  python "%~dp0apply_workable_job.py" --submits 5 --live
) else (
  python "%~dp0apply_workable_job.py" --job "%JOB%" --live
)
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" (
  echo Script error ^(code %ERR%^). See logs\.
  pause
  exit /b %ERR%
)
echo Finished: see the SUMMARY above. applied = sent, captcha_at_submit = NOT sent.
pause
endlocal
