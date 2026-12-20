@echo off
setlocal
title TEST ONLY - Oracle Recruiting dry run, NOTHING is submitted
cd /d "%~dp0.."
echo.
echo ================================================================
echo   TEST ONLY - DRY RUN.  THE APPLICATION IS NOT SUBMITTED.
echo   Signs in with the emailed Oracle code, fills all 3 steps,
echo   and stops before Submit. Screenshots: logs\^<time^>\
echo ================================================================
echo.
set "JOB=%~1"
if "%JOB%"=="" set /p JOB=Paste the Oracle job URL (...oraclecloud.com/hcmUI/CandidateExperience/.../job/NNN): 
if "%JOB%"=="" exit /b 1
python "%~dp0apply_oracle_job.py" --job "%JOB%"
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" (
  echo Dry run did NOT pass ^(code %ERR%^). See the STATUS line above and logs\.
  pause
  exit /b %ERR%
)
echo Dry run passed: every step filled, Submit not clicked.
pause
endlocal
