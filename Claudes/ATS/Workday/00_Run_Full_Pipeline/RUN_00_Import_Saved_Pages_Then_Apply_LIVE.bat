@echo off
setlocal
title ATS pipeline: import saved Google pages, list jobs, apply (LIVE)
cd /d "%~dp0..\.."
echo.
echo === Script 00 (LIVE): import Workday-Search*.html -^> list open jobs -^> register/apply ===
echo Project: %CD%
echo Applies to up to max_per_run jobs per run, max per_site_per_run per company (set in config\settings.json).
echo Real accounts and real applications. Each job has a 5-minute limit; stuck jobs are skipped.
echo The run takes about 2 hours. Leave the browser window alone while it works.
echo (For a rehearsal that submits nothing: TEST_ONLY_Dry_Run_Nothing_Is_Submitted.bat)
echo.
set /p OK=Type YES to continue: 
if /i not "%OK%"=="YES" exit /b 1
python "%~dp0run_full_pipeline.py" %*
set ERR=%ERRORLEVEL%
echo.
if exist "data\reports\pipeline_latest.html" start "" "data\reports\pipeline_latest.html"
if not "%ERR%"=="0" (
  echo Pipeline finished with error code %ERR%.
  pause
  exit /b %ERR%
)
echo Pipeline finished.
pause
endlocal
