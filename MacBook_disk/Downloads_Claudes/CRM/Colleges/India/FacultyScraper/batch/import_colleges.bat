@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
setlocal EnableExtensions
call "%~dp0_env.bat"
set "RC=0"

echo.
echo ============================================================
echo   Import colleges from AISHE into faculty DB
echo   Folder: %CD%
echo ============================================================
echo.

python import_colleges.py
set "RC=%ERRORLEVEL%"

echo.
pause
exit /b %RC%
