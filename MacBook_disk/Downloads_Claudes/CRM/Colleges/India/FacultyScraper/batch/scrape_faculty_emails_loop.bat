@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
setlocal EnableExtensions
call "%~dp0_env.bat"
set "RC=0"

echo.
echo ============================================================
echo   Scrape loop — until pending queue is empty
echo   Folder: %CD%
echo ============================================================
echo.

:loop_again
python scrape_faculty_emails.py
if not "%ERRORLEVEL%"=="0" set "RC=%ERRORLEVEL%" & goto :finish
python "%~dp0check_scrape_remaining.py"
if errorlevel 1 goto :finish
goto :loop_again

:finish
echo.
pause
exit /b %RC%
