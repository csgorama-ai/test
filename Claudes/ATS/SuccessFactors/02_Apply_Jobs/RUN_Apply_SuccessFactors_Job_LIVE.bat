@echo off
setlocal
title SuccessFactors - LIVE apply (SUBMITS a real application)
cd /d "%~dp0.."
echo.
echo === LIVE: fills the form and clicks Apply (a real application in your name) ===
echo It refuses to apply if a required field is empty, a question is unanswered or a captcha appears.
echo.
set "JOB=%~1"
if "%JOB%"=="" set /p JOB=Paste the job URL: 
if "%JOB%"=="" exit /b 1
set /p OK=Type YES to submit an application to this job: 
if /i not "%OK%"=="YES" exit /b 1
python "%~dp0apply_sf_job.py" --job "%JOB%" --live
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" (
  echo Not applied ^(code %ERR%^). See the STATUS line above and logs\.
  pause
  exit /b %ERR%
)
echo Applied.
pause
endlocal
