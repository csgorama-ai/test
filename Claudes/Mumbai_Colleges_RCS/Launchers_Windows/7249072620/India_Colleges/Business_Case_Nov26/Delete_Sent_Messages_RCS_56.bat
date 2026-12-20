@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" "%~f0"
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0A
title PlacementHub - Delete ALL Sent Messages (7249072620) AD-HOC

set "LOCKFILE=%TEMP%\%~n0.lock"
if not exist "%LOCKFILE%" goto lock_acquired
:: Lock file exists — check if it is stale (older than 2 hours)
powershell -NoProfile -Command ^
  "$f='%LOCKFILE%'; $age=(Get-Date)-(Get-Item $f).LastWriteTime; if($age.TotalHours -gt 2){Remove-Item $f -Force; exit 0} else {exit 1}"
if errorlevel 1 (
    echo This launcher is already running. Exiting.
    echo This window closes in 2 minutes.
    ping -n 121 127.0.0.1 >nul
    exit /b 1
)
echo Stale lock file removed. Proceeding.
:lock_acquired
echo Lock > "%LOCKFILE%"

cd /d "E:\Claudes\Mumbai_Colleges_RCS"
echo =================================================
echo   AD-HOC ONLY — not part of the daily suite
echo   Google Messages: delete ALL conversations
echo   Number : 7249072620
echo   Limit  : NONE — keeps deleting until list is empty
echo =================================================
python delete_sent_messages.py
echo =================================================
echo   Process completed or interrupted.
echo =================================================

if exist "%LOCKFILE%" del "%LOCKFILE%"
echo This window closes in 2 minutes.
ping -n 121 127.0.0.1 >nul
