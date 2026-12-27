@echo off
echo Starting Naukri Automation...

set "PROJECT_ROOT=%~dp0.."
cd /d "%PROJECT_ROOT%"

set "CHROME_EXE=C:\Program Files\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME_EXE%" (
    set "CHROME_EXE=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
)

if not exist "%CHROME_EXE%" (
    echo ERROR: Google Chrome not found!
    pause
    exit /b 1
)

echo Launching Chrome with remote debugging...
set "START_URL=https://www.naukri.com/head-or-vp-or-director-or-president-jobs?k=head%%20or%%20vp%%20or%%20director%%20or%%20president&nignbevent_src=jobsearchDeskGNB&ctcFilter=50to75&ctcFilter=75to100&ctcFilter=100to500&industryTypeIdGid=102&industryTypeIdGid=103&industryTypeIdGid=104&industryTypeIdGid=105&industryTypeIdGid=108&industryTypeIdGid=109&industryTypeIdGid=110&industryTypeIdGid=111&industryTypeIdGid=114&industryTypeIdGid=115&industryTypeIdGid=116&industryTypeIdGid=126&industryTypeIdGid=127&industryTypeIdGid=133"
start "" "%CHROME_EXE%" --remote-debugging-port=9222 --no-first-run --no-default-browser-check --user-data-dir="%LOCALAPPDATA%\Google\Chrome\User Data Naukri" "%START_URL%"

echo Waiting 5 seconds for Chrome to start...
timeout /t 5 /nobreak >nul

echo Running Python script...
set "NAUKRI_URL=%START_URL%"
python "src\naukri_apply_jobs.py"

echo.
echo Automation finished!
pause
