@echo off
setlocal
title TEST ONLY - dry run, NOTHING is submitted
rem this launcher lives in Workday\00_Run_Full_Pipeline\dry run\  -> ATS root is three levels up
cd /d "%~dp0..\..\.."
echo.
echo ================================================================
echo   TEST ONLY - DRY RUN.  NO APPLICATIONS WILL BE SUBMITTED.
echo   It only rehearses forms (and stops at employers that need an account).
echo.
echo   To APPLY to jobs, close this window and run instead:
echo   00_Run_Full_Pipeline\RUN_00_Import_Saved_Pages_Then_Apply_LIVE.bat
echo ================================================================
echo.
set /p OK=Type DRY to run the test anyway (anything else cancels): 
if /i not "%OK%"=="DRY" exit /b 1
python "%~dp0..\run_full_pipeline.py" --dry-run %*
set ERR=%ERRORLEVEL%
echo.
if exist "data\reports\pipeline_latest.html" start "" "data\reports\pipeline_latest.html"
if not "%ERR%"=="0" (
  echo Dry run finished with error code %ERR%.
  pause
  exit /b %ERR%
)
echo Dry run finished. Nothing was submitted.
pause
endlocal
