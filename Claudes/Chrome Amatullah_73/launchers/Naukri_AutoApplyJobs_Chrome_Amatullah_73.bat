@echo off
setlocal EnableExtensions
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0" >nul 2>nul

set "PROJECT_ROOT=%~dp0.."
cd /d "%PROJECT_ROOT%"
if errorlevel 1 (
    echo ERROR: could not cd to project root
    pause
    exit /b 1
)

set "LOG_DIR=%PROJECT_ROOT%\logs_and_reports"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "TS=%%I"
for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd"') do set "TODAY=%%I"
set "LAUNCH_LOG=%LOG_DIR%\launcher_%TS%.log"
rem Hard cap: at most one crash auto-retry per calendar day (no perpetual reruns).
set "CRASH_RETRY_FLAG=%LOG_DIR%\crash_auto_retry_%TODAY%.flag"

echo Starting Naukri Automation (Amatullah / Chrome)...
echo PROJECT_ROOT=%PROJECT_ROOT%
echo LAUNCH_LOG=%LAUNCH_LOG%
echo.
echo === Log file for this run ===
echo %LAUNCH_LOG%
echo =============================
echo.

echo Starting Naukri Automation (Amatullah / Chrome)...> "%LAUNCH_LOG%"
echo PROJECT_ROOT=%PROJECT_ROOT%>> "%LAUNCH_LOG%"
echo LAUNCH_LOG=%LAUNCH_LOG%>> "%LAUNCH_LOG%"
echo Started at %DATE% %TIME%>> "%LAUNCH_LOG%"

rem Resolve Chrome without if-blocks that break on Program Files (x86).
set "CHROME="
if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" set "CHROME=C:\Program Files\Google\Chrome\Application\chrome.exe"
if not defined CHROME if exist "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe" set "CHROME=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
if not defined CHROME (
    echo ERROR: Google Chrome not found!
    echo ERROR: Google Chrome not found!>> "%LAUNCH_LOG%"
    goto :fail
)
rem Short 8.3 path avoids (x86) parentheses breaking later lines.
for %%I in ("%CHROME%") do set "CHROME=%%~sI"

where python >nul 2>nul
if errorlevel 1 (
    echo ERROR: python not found on PATH.
    echo ERROR: python not found on PATH.>> "%LAUNCH_LOG%"
    goto :fail
)

echo Using Chrome: %CHROME%
echo Dedicated profile + remote debugging port 9255.
echo First run: log in to Naukri in the Chrome window that opens.
set "START_URL=https://www.naukri.com/mnjuser/homepage"
set "NAUKRI_URL=%START_URL%"
set "PROFILE_DIR=%PROJECT_ROOT%\chrome_profile"
if not exist "%PROFILE_DIR%" mkdir "%PROFILE_DIR%"
echo NAUKRI_URL=%NAUKRI_URL%>> "%LAUNCH_LOG%"
echo CHROME=%CHROME%>> "%LAUNCH_LOG%"
echo PROFILE_DIR=%PROFILE_DIR%>> "%LAUNCH_LOG%"

call :run_cycle
set "EXITCODE=%ERRORLEVEL%"
if "%EXITCODE%"=="0" goto :success

echo.
echo Crash/failure detected (exit %EXITCODE%).
echo Crash/failure detected (exit %EXITCODE%).>> "%LAUNCH_LOG%"
if exist "%CRASH_RETRY_FLAG%" (
    echo Crash auto-retry already used today ^(%TODAY%^). Not rerunning.
    echo Crash auto-retry already used today (%TODAY%). Not rerunning.>> "%LAUNCH_LOG%"
    goto :fail
)

echo Auto-retry once today: writing %CRASH_RETRY_FLAG% and relaunching...
echo Auto-retry once today: %CRASH_RETRY_FLAG%>> "%LAUNCH_LOG%"
echo %DATE% %TIME% crash auto-retry> "%CRASH_RETRY_FLAG%"
ping -n 6 127.0.0.1 >nul
call :run_cycle
set "EXITCODE=%ERRORLEVEL%"
if "%EXITCODE%"=="0" goto :success

echo Auto-retry also failed (exit %EXITCODE%). Stopping for today.
echo Auto-retry also failed (exit %EXITCODE%).>> "%LAUNCH_LOG%"
goto :fail

:success
echo.
echo Script finished successfully.
echo Full log: %LAUNCH_LOG%
echo This window closes in 2 minutes.
ping -n 121 127.0.0.1 >nul
exit /b 0

:fail
echo.
echo Script FAILED.
echo Full log: %LAUNCH_LOG%
echo Window stays open so you can read the error. Press any key to close.
pause
exit /b 1

:run_cycle
echo Closing any leftover Chrome using this Amatullah profile (avoids file-in-use)...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'chrome\.exe' -and $_.CommandLine -like '*Chrome Amatullah*chrome_profile*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
rem Use ping, not timeout: suite AttachConsole freezes "timeout" at "Waiting for 0 seconds" and kills this window.
ping -n 4 127.0.0.1 >nul

echo Clearing Chrome crash-restore state so "Restore pages?" does not appear...
rem Use >> log 2>&1 (same as working LinkedIn/Protocol Chrome bats).
rem Do NOT use 1>> and 2>> on the same file — Windows locks it and Python never runs.
python -u -X utf8 "src\prepare_chrome_profile.py" "%PROFILE_DIR%" >> "%LAUNCH_LOG%" 2>&1
if errorlevel 1 (
    echo WARNING: prepare_chrome_profile had an error - see log. Continuing...
    echo WARNING: prepare_chrome_profile had an error>> "%LAUNCH_LOG%"
)

echo Launching Chrome with remote debugging...
start "AmatullahChromeNaukri" "%CHROME%" --remote-debugging-port=9255 --remote-allow-origins=* --no-first-run --no-default-browser-check --disable-session-crashed-bubble --hide-crash-restore-bubble --disable-features=InfiniteSessionRestore --user-data-dir="%PROFILE_DIR%" "%START_URL%"
ping -n 9 127.0.0.1 >nul

echo Running Python script...
echo Running: python -u -X utf8 src\naukri_apply_jobs.py>> "%LAUNCH_LOG%"
echo.
rem Tee: job/Q&A lines on terminal + full stream in launcher log (not log-only silence).
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "& { $ErrorActionPreference='Continue'; python -u -X utf8 'src\naukri_apply_jobs.py' 2>&1 | Tee-Object -FilePath '%LAUNCH_LOG%' -Append; exit $LASTEXITCODE }"
set "RC=%ERRORLEVEL%"

echo Closing the Amatullah Naukri Chrome window...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'chrome\.exe' -and $_.CommandLine -like '*Chrome Amatullah*chrome_profile*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"

echo Python exit code: %RC%
echo Python exit code: %RC% >> "%LAUNCH_LOG%"
echo Finished cycle at %DATE% %TIME% >> "%LAUNCH_LOG%"
exit /b %RC%
