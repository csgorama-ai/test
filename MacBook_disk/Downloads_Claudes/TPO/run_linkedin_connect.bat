@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 09
setlocal

set SCRIPTPATH=%~dp0
set "SCRIPTPATH=%SCRIPTPATH:~0,-1%"

echo ============================================================
echo   LinkedIn TPO Connect Launcher
echo ============================================================
echo.
echo   This script will:
echo   1. Ensure Firefox is running with --marionette enabled.
echo   2. Read pending email records from tpo_results.db.
echo   3. Search for the email on LinkedIn (by institution name).
echo   4. Show a 30-second preview + ask Y/N before sending invite.
echo   5. Update the invite status in the database.
echo.

:: Pause before execution starts
echo   Press any key to START the connection inviter...
pause

echo.
echo Launching Firefox on Marionette port if not already running...
start "" "C:\Program Files\Mozilla Firefox\firefox.exe" --marionette
timeout /t 5 /nobreak >nul

cd /d "%SCRIPTPATH%"
python "%SCRIPTPATH%\linkedin_connect.py"

echo.
echo ============================================================
echo   LinkedIn TPO Connect Launcher Finished
echo ============================================================
echo.

:: Flush any leftover stdin before waiting for keypress
powershell -Command "$null = $Host.UI.RawUI.FlushInputBuffer()"

echo   Press any key to EXIT...
pause

endlocal
