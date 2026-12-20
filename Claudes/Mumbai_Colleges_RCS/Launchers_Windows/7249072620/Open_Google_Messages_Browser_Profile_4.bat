@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" "%~f0"
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0A
title PlacementHub - Open Google Messages Browser Profile (7249072620)

set "LOCKFILE=%TEMP%\%~n0.lock"
if not exist "%LOCKFILE%" goto lock_acquired
echo ============================================================
echo WARNING: This launcher [%~n0] might already be running.
echo If it was closed unexpectedly, this lock file still exists.
echo ============================================================
set /p "OVERRIDE=Do you want to proceed anyway? (Y/N): "
if /I "%OVERRIDE%"=="Y" goto lock_acquired
echo Exiting...
exit /b 1
:lock_acquired
echo Lock > "%LOCKFILE%"

cd /d "E:\Claudes\Mumbai_Colleges_RCS"
echo =================================================
echo   Opening Google Messages Session Browser...
echo   Profile: 7249072620 (shared with Whatsapp\RCS)
echo   Close the browser window when finished.
echo =================================================
python open_messages_ui.py "E:\Claudes\Whatsapp\RCS\user_data_sms"
echo =================================================

if exist "%LOCKFILE%" del "%LOCKFILE%"
pause
