@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" "%~f0"
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0A
title PlacementHub - Import India Colleges Mobile Numbers

cd /d "E:\Claudes\Mumbai_Colleges_RCS"
echo =================================================
echo   Importing next 100 colleges (mobile only) from
echo   india_college_phones_all_2026-10-15.csv into
echo   mumbai_colleges_tracker.db
echo =================================================
python import_india_colleges.py
echo =================================================
echo   Import completed.
echo =================================================
pause
