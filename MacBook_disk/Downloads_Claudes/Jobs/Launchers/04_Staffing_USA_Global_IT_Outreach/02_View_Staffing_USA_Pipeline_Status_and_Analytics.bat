@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
title "02 - View Staffing USA and Global IT Outreach Pipeline Status and Analytics"

cd /d "%~dp0..\..\StaffingUSA"
python -m staffing.staffing_pipeline status
echo.
pause
