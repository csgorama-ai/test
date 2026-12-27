@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B

setlocal EnableExtensions

title Internship — Full Demo (All Roles)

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

echo   FULL DEMO — all four roles in sequence:

echo     1. Employer  — create internship

echo     2. Approver  — publish internship

echo     3. Student   — apply

echo     4. Selector  — select candidate

echo.

echo   Install voice: pip install -r requirements.txt

echo   Transcripts: voice\transcripts\

echo   Audio:       voice\audio\

echo ============================================================

echo.

pause



%PY% internship_pipeline.py run-all %*



echo.

echo Export transcripts for voice-over:

%PY% internship_pipeline.py export-voice



echo.

pause


if exist "%LOCKFILE%" del "%LOCKFILE%"
endlocal

