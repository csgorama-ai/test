@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 09
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..
set FIREFOX=C:\Program Files\Mozilla Firefox\firefox.exe
set LINKEDIN_URL=https://www.linkedin.com/feed/

echo ============================================================
echo   Zlinkedin_suite (Repost with thoughts Edition)
echo   LinkedIn Option 43 with Repost-with-thoughts flag
echo ============================================================
echo.
echo   This batch file will:
echo   - Start Firefox with --marionette and open LinkedIn feed
echo   - Wait 15 seconds for the page to load
echo   - Run Zlinkedin_suite.py with --repost-with-thoughts flag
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

echo Starting Firefox with Marionette + LinkedIn...
start "" "%FIREFOX%" --marionette "%LINKEDIN_URL%"

echo Waiting 15 seconds for LinkedIn to load...
timeout /t 15 /nobreak >nul

cd /d "%SUITE_DIR%"
python -X utf8 "%SUITE_DIR%\Zlinkedin_suite.py" --repost-with-thoughts

echo.
echo ============================================================
echo   Batch finished. Browser closed; check logs_and_reports\
echo ============================================================
pause
endlocal
