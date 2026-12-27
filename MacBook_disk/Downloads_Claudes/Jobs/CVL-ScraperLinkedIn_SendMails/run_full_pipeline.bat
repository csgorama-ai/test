@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 09
setlocal EnableExtensions
title CVL Full Pipeline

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
chcp 65001 >nul 2>&1

set "PY=python"

REM ========== CONFIG ==========
REM Scraper production runs (1, 2, or 3):
set "SCRAPER_RUNS=2"
REM Resume mid-pipeline only if needed:
REM set "FROM_STEP=--from-step zeroclone"
REM ============================

%PY% scripts\run_full_pipeline.py --scraper-runs %SCRAPER_RUNS% %FROM_STEP%
exit /b %ERRORLEVEL%

if exist "%LOCKFILE%" del "%LOCKFILE%"
