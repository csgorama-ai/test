@echo off
setlocal
title TEST ONLY - apply script dry run, NOTHING is submitted
rem this launcher lives in 03_Apply_Workday_Jobs\dry run\  -> project root is two levels up
cd /d "%~dp0..\..\.."
echo.
echo ================================================================
echo   TEST ONLY - DRY RUN of the apply script. NOTHING IS SUBMITTED.
echo   To APPLY, use 00_Run_Full_Pipeline\RUN_00_Import_Saved_Pages_Then_Apply_LIVE.bat
echo ================================================================
echo.
set /p OK=Type DRY to run the test anyway (anything else cancels): 
if /i not "%OK%"=="DRY" exit /b 1
python "%~dp0..\apply_workday_jobs.py" %*
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" (
  echo Dry run finished with error code %ERR%.
  pause
  exit /b %ERR%
)
echo Dry run finished. Nothing was submitted.
pause
endlocal
