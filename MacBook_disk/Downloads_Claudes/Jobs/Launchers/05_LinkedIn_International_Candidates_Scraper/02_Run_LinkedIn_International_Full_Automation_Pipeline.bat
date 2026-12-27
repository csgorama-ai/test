@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 09
title "02 - Run LinkedIn International Full Automation Scraper and Campaign Pipeline"
cd /d "%~dp0..\..\CVL-ScraperLinkedIn_SendMails"
call run_full_pipeline.bat
pause
