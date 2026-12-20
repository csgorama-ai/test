@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" "%~f0"
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
title PlacementHub - TEST India Colleges RCS Message (7249072620)

set "LOCKFILE=%TEMP%\%~n0.lock"
if not exist "%LOCKFILE%" goto lock_acquired
echo This launcher is already running. Exiting.
echo This window closes in 2 minutes.
timeout /t 120 /nobreak
exit /b 1
:lock_acquired
echo Lock > "%LOCKFILE%"

cd /d "E:\Claudes\Mumbai_Colleges_RCS"
echo =================================================
echo   TEST RUN - India Colleges RCS Campaign
echo   Campaign: experthire_india_colleges_intro
echo   Message : Expert Hire AI interview platform intro
echo   PDF     : Aditya_S._masked_Interview_Report.pdf
echo   Sends ONLY to test number(s) in sms_config.json (9860090620).
echo   No college contacts will be messaged.
echo =================================================
python rcs_sender_mumbai_colleges.py --test
echo =================================================
echo   Test completed or interrupted.
echo =================================================

if exist "%LOCKFILE%" del "%LOCKFILE%"
echo This window closes in 2 minutes.
timeout /t 120 /nobreak
