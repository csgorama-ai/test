@echo off
setlocal
title TEST ONLY - SuccessFactors dry run, NOTHING is submitted
cd /d "%~dp0.."
echo.
echo ================================================================
echo   TEST ONLY - DRY RUN.  THE APPLICATION IS NOT SUBMITTED.
echo   Signs in (or registers + emailed passcode), uploads the CV,
echo   fills the form and stops before Apply. Screenshots: logs\^<time^>\
echo ================================================================
echo.
set "JOB=%~1"
if "%JOB%"=="" set /p JOB=Paste the job URL (e.g. https://careers.sap.com/job/...): 
if "%JOB%"=="" exit /b 1
python "%~dp0apply_sf_job.py" --job "%JOB%"
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" (
  echo Dry run did NOT pass ^(code %ERR%^). See the STATUS line above and logs\.
  pause
  exit /b %ERR%
)
echo Dry run passed: form complete, Apply not clicked.
pause
endlocal
