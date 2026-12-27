@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0D
rem Renamed for clarity - forwards to harvest_ca_from_icai.bat
echo NOTE: Use scripts\harvest_ca_from_icai.bat  (this old name still works)
echo.
call "%~dp0harvest_ca_from_icai.bat" %*
exit /b %ERRORLEVEL%
