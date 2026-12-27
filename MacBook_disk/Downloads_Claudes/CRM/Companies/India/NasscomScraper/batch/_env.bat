@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
rem Shared setup: cd to project root, ensure folders exist.
cd /d "%~dp0.."
if not exist "data" mkdir "data"
if not exist "logs" mkdir "logs"
if not exist "output" mkdir "output"
if not exist "debug" mkdir "debug"
if not exist "tools" mkdir "tools"
