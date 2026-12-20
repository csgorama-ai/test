@echo off
setlocal
title TEST ONLY - Workable dry run, NOTHING is submitted
cd /d "%~dp0.."
echo.
echo ================================================================
echo   TEST ONLY - DRY RUN.  NO APPLICATION IS SUBMITTED.
echo   Same job choice as the LIVE launcher: one job per employer,
echo   skipping employers already tried live, until 5 jobs pass.
echo   Fills each form and stops before Submit.
echo ================================================================
echo.
rem Usage: this.bat [job_url]   (a URL = dry run that one job only)
set "JOB=%~1"
if "%JOB%"=="" (
  python "%~dp0apply_workable_job.py" --submits 5
) else (
  python "%~dp0apply_workable_job.py" --job "%JOB%"
)
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" (
  echo Script error ^(code %ERR%^). See logs\.
  pause
  exit /b %ERR%
)
echo Dry run finished: see the SUMMARY above. Submit was not clicked.
pause
endlocal
