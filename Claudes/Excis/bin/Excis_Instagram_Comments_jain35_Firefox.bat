@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..
set FIREFOX=C:\Program Files\Mozilla Firefox\firefox.exe
set INSTAGRAM_URL=https://www.instagram.com/

echo ============================================================
echo   Excis Instagram Comments (jain35 / Firefox)
echo ============================================================
echo.
echo   This batch file will:
echo   - Start Firefox with --marionette and open Instagram
echo   - Wait 15 seconds for the page to load
echo   - Run excis_suite.py against @excis_compliance
echo.
echo   comments_per_run is in config\run_settings.json (starts at 1)
echo   Already-commented posts are skipped via data\excis_comments.db
echo   Image-only posts: DeepSeek vision extracts on-image text
echo.
echo   Firefox must already be logged in to Instagram as jain35.
echo.

if not exist "%FIREFOX%" (
    echo ERROR: Firefox not found at:
    echo   %FIREFOX%
    echo Edit FIREFOX in this .bat if installed elsewhere.
    echo This window closes in 2 minutes.
    ping -n 121 127.0.0.1 >nul
    exit /b 1
)

echo Killing any leftover geckodriver processes...
taskkill /f /im geckodriver.exe >nul 2>&1

echo Starting Firefox with Marionette + Instagram...
start "" "%FIREFOX%" --marionette "%INSTAGRAM_URL%"

echo Waiting 15 seconds for Instagram to load...
timeout /t 15 /nobreak >nul

cd /d "%BASE_DIR%\src"
python -X utf8 "%BASE_DIR%\src\excis_suite.py" %*

echo.
echo ============================================================
echo   Batch finished. Check logs_and_reports\
echo ============================================================
ping -n 121 127.0.0.1 >nul
endlocal
exit /b 0
