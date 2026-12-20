@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0" >nul
echo Starting Naukri Automation (Firefox)...

set "PROJECT_ROOT=%~dp0.."
cd /d "%PROJECT_ROOT%"

set "FIREFOX=C:\Program Files\Mozilla Firefox\firefox.exe"
if not exist "%FIREFOX%" (
    set "FIREFOX=C:\Program Files (x86)\Mozilla Firefox\firefox.exe"
)

if not exist "%FIREFOX%" (
    echo ERROR: Mozilla Firefox not found!
    echo.
    echo Script finished. This window closes in 2 minutes.
    ping -n 121 127.0.0.1 >nul
    exit /b 1
)

echo Using dedicated Firefox profile (Marionette).
echo First run: log in to Naukri in the Firefox window (credentials are in config).
set "START_URL=https://www.naukri.com/"
set "NAUKRI_URL=%START_URL%"
set "PROFILE_DIR=%PROJECT_ROOT%\firefox_profile"
if not exist "%PROFILE_DIR%" mkdir "%PROFILE_DIR%"

echo Launching Firefox with Marionette...
start "" "%FIREFOX%" -marionette -no-remote -profile "%PROFILE_DIR%" "%START_URL%"

echo Waiting 8 seconds for Firefox to start...
timeout /t 8 /nobreak >nul

echo Running Python script...
python "src\naukri_apply_jobs.py"
set "RC=%ERRORLEVEL%"

echo Closing the Naukri Firefox window...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'firefox\.exe' -and $_.CommandLine -like '*Naukri_Automation*firefox_profile*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'geckodriver\.exe' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"

echo.
echo Script finished. This window closes in 2 minutes.
ping -n 121 127.0.0.1 >nul
exit /b %RC%
