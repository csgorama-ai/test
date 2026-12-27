@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
setlocal EnableExtensions
title Internship — Full Demo (Auto)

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

cd /d "%~dp0"

set "PY=python"
where py >nul 2>&1 && set "PY=py -3"

echo ============================================================
echo   AUTO DEMO — all four roles, continuous with timed pauses
echo     1. Employer  — create
echo     2. Approver  — publish
echo     3. Student   — apply
echo     4. Selector  — select
echo.
echo   Pauses: internship_config.json -^> auto_run section
echo ============================================================

%PY% internship_pipeline.py run-all --auto %*
%PY% internship_pipeline.py export-voice


if exist "%LOCKFILE%" del "%LOCKFILE%"
endlocal
