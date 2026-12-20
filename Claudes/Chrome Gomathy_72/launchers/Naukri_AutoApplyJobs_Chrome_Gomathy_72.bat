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
set "LAUNCH_LOG=%LOG_DIR%\launcher_%TS%.log"

echo Starting Naukri Automation (Gomathy / Chrome)...
echo PROJECT_ROOT=%PROJECT_ROOT%
echo LAUNCH_LOG=%LAUNCH_LOG%
echo.
echo === Log file for this run ===
echo %LAUNCH_LOG%
echo =============================
echo.

echo Starting Naukri Automation (Gomathy / Chrome)...> "%LAUNCH_LOG%"
echo PROJECT_ROOT=%PROJECT_ROOT%>> "%LAUNCH_LOG%"
echo LAUNCH_LOG=%LAUNCH_LOG%>> "%LAUNCH_LOG%"
echo Started at %DATE% %TIME%>> "%LAUNCH_LOG%"

set "CHROME="
if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" set "CHROME=C:\Program Files\Google\Chrome\Application\chrome.exe"
if not defined CHROME if exist "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe" set "CHROME=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
if not defined CHROME (
    echo ERROR: Google Chrome not found!
    echo ERROR: Google Chrome not found!>> "%LAUNCH_LOG%"
    goto :fail
)
for %%I in ("%CHROME%") do set "CHROME=%%~sI"

where python >nul 2>nul
if errorlevel 1 (
    echo ERROR: python not found on PATH.
    echo ERROR: python not found on PATH.>> "%LAUNCH_LOG%"
    goto :fail
)

echo Using Chrome: %CHROME%
echo Dedicated profile + remote debugging port 9257.
echo First run: log in to Naukri in the Chrome window that opens.
set "START_URL=https://www.naukri.com/mnjuser/homepage"
set "NAUKRI_URL=%START_URL%"
set "PROFILE_DIR=%PROJECT_ROOT%\chrome_profile"
if not exist "%PROFILE_DIR%" mkdir "%PROFILE_DIR%"
echo NAUKRI_URL=%NAUKRI_URL%>> "%LAUNCH_LOG%"
echo CHROME=%CHROME%>> "%LAUNCH_LOG%"
echo PROFILE_DIR=%PROFILE_DIR%>> "%LAUNCH_LOG%"

echo Closing any leftover Chrome using this Gomathy profile (avoids file-in-use)...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'chrome\.exe' -and $_.CommandLine -like '*Chrome Gomathy*chrome_profile*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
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
start "GomathyChromeNaukri" "%CHROME%" --remote-debugging-port=9257 --remote-allow-origins=* --no-first-run --no-default-browser-check --disable-session-crashed-bubble --hide-crash-restore-bubble --disable-features=InfiniteSessionRestore --user-data-dir="%PROFILE_DIR%" "%START_URL%"
ping -n 9 127.0.0.1 >nul

echo Running Python script...
echo Running: python -u -X utf8 src\naukri_apply_jobs.py>> "%LAUNCH_LOG%"
echo.
rem Tee: job/Q&A lines on terminal + full stream in launcher log (not log-only silence).
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "& { $ErrorActionPreference='Continue'; python -u -X utf8 'src\naukri_apply_jobs.py' 2>&1 | Tee-Object -FilePath '%LAUNCH_LOG%' -Append; exit $LASTEXITCODE }"
set "EXITCODE=%ERRORLEVEL%"

echo Closing the Gomathy Naukri Chrome window...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'chrome\.exe' -and $_.CommandLine -like '*Chrome Gomathy*chrome_profile*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"

echo.
echo Python exit code: %EXITCODE%
echo Python exit code: %EXITCODE% >> "%LAUNCH_LOG%"
echo Finished at %DATE% %TIME% >> "%LAUNCH_LOG%"

if not "%EXITCODE%"=="0" goto :fail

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
