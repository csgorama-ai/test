@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0F
setlocal EnableExtensions
cd /d "%~dp0\.."

REM Bulk Apify validation — use plan quota before it expires.
REM Config: config\pipeline_config.json (validation_bulk_per_cycle, etc.)
REM
REM   scripts\run_validate_all.bat              Loop until done or quota hit
REM   scripts\run_validate_all.bat 5000         Stop after 5000 validations
REM   scripts\run_validate_all.bat status       Counts only

if not exist "logs" mkdir "logs"

if /I "%~1"=="status" (
  python validate_all_emails.py --status
  goto :done
)

set "MAX_TOTAL=%~1"
if "%MAX_TOTAL%"=="" set "MAX_TOTAL=0"

echo.
echo ============================================================
echo   AISHE bulk email validation (Apify)
echo   Folder: %CD%
echo   Per cycle: see config\pipeline_config.json validation_bulk_per_cycle
if not "%MAX_TOTAL%"=="0" (
  echo   Session cap: %MAX_TOTAL% validations
) else (
  echo   Session cap: unlimited ^(loop until done or quota^)
)
echo   Log: logs\validate_all_*.log
echo ============================================================
echo.
echo Press Ctrl+C to stop. Apify may take several minutes per cycle.
echo.

if "%MAX_TOTAL%"=="0" (
  python validate_all_emails.py --loop
) else (
  python validate_all_emails.py --loop --max-total %MAX_TOTAL%
)
set "RC=%ERRORLEVEL%"

:done
echo.
pause
exit /b %RC%
