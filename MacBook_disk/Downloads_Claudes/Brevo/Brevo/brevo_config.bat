@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%~dp0brevo_config.py"
    goto :done
)

where python >nul 2>nul
if %errorlevel%==0 (
    python "%~dp0brevo_config.py"
    goto :done
)

echo Python was not found. Install Python 3 and try again.
echo https://www.python.org/downloads/
exit /b 1

:done
echo.
pause
endlocal
