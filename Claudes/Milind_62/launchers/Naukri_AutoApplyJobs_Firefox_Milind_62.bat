@echo off
setlocal EnableExtensions
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0" >nul 2>nul

set "PROJECT_ROOT=%~dp0.."
cd /d "%PROJECT_ROOT%"

set "LOG_DIR=%PROJECT_ROOT%\logs_and_reports"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "TS=%%I"
set "LAUNCH_LOG=%LOG_DIR%\launcher_%TS%.log"

echo Starting Naukri Automation (Milind / Firefox)...
echo PROJECT_ROOT=%PROJECT_ROOT%
echo LAUNCH_LOG=%LAUNCH_LOG%
echo.
echo === Log file for this run ===
echo %LAUNCH_LOG%
echo =============================
echo.

> "%LAUNCH_LOG%" echo Starting Naukri Automation (Milind / Firefox)...
>>"%LAUNCH_LOG%" echo PROJECT_ROOT=%PROJECT_ROOT%
>>"%LAUNCH_LOG%" echo LAUNCH_LOG=%LAUNCH_LOG%
>>"%LAUNCH_LOG%" echo Started at %DATE% %TIME%

set "FIREFOX=C:\Program Files\Mozilla Firefox\firefox.exe"
if not exist "%FIREFOX%" (
    set "FIREFOX=C:\Program Files (x86)\Mozilla Firefox\firefox.exe"
)

if not exist "%FIREFOX%" (
    echo ERROR: Mozilla Firefox not found!
    >>"%LAUNCH_LOG%" echo ERROR: Mozilla Firefox not found!
    goto :fail
)

where python >nul 2>nul
if errorlevel 1 (
    echo ERROR: python not found on PATH.
    >>"%LAUNCH_LOG%" echo ERROR: python not found on PATH.
    goto :fail
)

echo Using dedicated Firefox profile (Marionette).
echo First run: log in to Naukri in the Firefox window that opens.
set "START_URL=https://www.naukri.com/mnjuser/homepage"
set "NAUKRI_URL=%START_URL%"
set "PROFILE_DIR=%PROJECT_ROOT%\firefox_profile"
if not exist "%PROFILE_DIR%" mkdir "%PROFILE_DIR%"
>>"%LAUNCH_LOG%" echo NAUKRI_URL=%NAUKRI_URL%
>>"%LAUNCH_LOG%" echo FIREFOX=%FIREFOX%
>>"%LAUNCH_LOG%" echo PROFILE_DIR=%PROFILE_DIR%

echo Launching Firefox with Marionette...
start "" "%FIREFOX%" -marionette -no-remote -profile "%PROFILE_DIR%" "%START_URL%"
REM ping-wait is more reliable than timeout.exe when stdin is redirected
ping -n 9 127.0.0.1 >nul

echo Running Python script...
>>"%LAUNCH_LOG%" echo Running: python -u -X utf8 src\naukri_apply_jobs.py %*
echo.

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "& { $ErrorActionPreference='Continue'; python -u -X utf8 'src\naukri_apply_jobs.py' 2>&1 | Tee-Object -FilePath '%LAUNCH_LOG%' -Append; exit $LASTEXITCODE }"
set "EXITCODE=%ERRORLEVEL%"

echo Closing the Milind Naukri Firefox window...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'firefox\.exe' -and $_.CommandLine -like '*Milind*firefox_profile*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'geckodriver\.exe' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"

echo.
echo Python exit code: %EXITCODE%
>>"%LAUNCH_LOG%" echo Python exit code: %EXITCODE%
>>"%LAUNCH_LOG%" echo Finished at %DATE% %TIME%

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
