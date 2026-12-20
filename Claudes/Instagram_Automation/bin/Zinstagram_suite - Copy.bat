@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0D
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..
set FIREFOX=C:\Program Files\Mozilla Firefox\firefox.exe
set INSTAGRAM_URL=https://www.instagram.com/

echo ============================================================
echo   Zinstagram_suite - Instagram Like ^& Comment
echo ============================================================
echo.
echo   This batch file will:
echo   - Start Firefox with --marionette and open Instagram
echo   - Wait 15 seconds for the page to load
echo   - Run Zinstagram_suite.py (like + comment on target handles)
echo.
echo   Firefox must already be logged in to Instagram.
echo.

if not exist "%FIREFOX%" (
    echo ERROR: Firefox not found at:
    echo   %FIREFOX%
    echo Edit FIREFOX in this .bat if installed elsewhere.
    pause
    exit /b 1
)

echo Killing any leftover geckodriver processes...
taskkill /f /im geckodriver.exe >nul 2>&1

echo Starting Firefox with Marionette + Instagram...
start "" "%FIREFOX%" --marionette "%INSTAGRAM_URL%"

echo Waiting 15 seconds for Instagram to load...
timeout /t 15 /nobreak >nul

cd /d "%BASE_DIR%\src"
python -X utf8 "%BASE_DIR%\src\Zinstagram_suite.py"

echo.
echo ============================================================
echo   Batch finished. Browser closed; check logs_and_reports\
echo ============================================================
pause
endlocal
