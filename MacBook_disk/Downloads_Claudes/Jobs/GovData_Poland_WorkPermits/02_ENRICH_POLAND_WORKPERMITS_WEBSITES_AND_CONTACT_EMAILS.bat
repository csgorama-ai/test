@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
title "Poland Sponsors Website & Email Enricher"
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Poland_WorkPermits"
python enrich_poland_work_permits.py
echo.
echo ======================================================
echo Poland Enrichment complete.
echo ======================================================
pause
