@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
setlocal EnableDelayedExpansion
call "%~dp0_env.bat"
set "RC=0"

echo.
echo ============================================================
echo   Reset failed and running companies to pending
echo   Folder: %CD%
echo ============================================================
echo.

python scrape_company_emails.py --reset-failed
set "RC=!ERRORLEVEL!"

echo.
pause
exit /b !RC!
