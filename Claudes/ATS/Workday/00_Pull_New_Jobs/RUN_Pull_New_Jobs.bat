@echo off
setlocal
title ATS: pull newly posted Workday jobs (applies to nothing)
cd /d "%~dp0..\.."
echo.
echo === Pull new jobs: new companies (Brave search) + new postings at every known company ===
echo Project: %CD%
echo Nothing is applied. Afterwards run 00_Run_Full_Pipeline\RUN_00_... to apply.
echo.
set /p SEARCH=Also search for NEW companies in Brave? This opens a browser window. [Y/N]: 
if /i "%SEARCH%"=="Y" (
  python "%~dp0pull_new_jobs.py" %*
) else (
  python "%~dp0pull_new_jobs.py" --no-search %*
)
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" (
  echo Pull finished with error code %ERR%. See the messages above.
  pause
  exit /b %ERR%
)
echo Pull finished.
pause
endlocal
