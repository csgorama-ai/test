@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0F
setlocal EnableExtensions
cd /d "%~dp0"

REM Manual daily email send (validate via Apify + send via Brevo).
REM Uses config/pipeline_config.json: emails_per_run (50), validation_per_run (300).

if not exist "logs" mkdir "logs"

for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd_HH-mm-ss"') do set "STAMP=%%I"
set "LOG=logs\daily_send_%STAMP%.log"

echo.
echo ========================================
echo  AISHE daily email send
echo  %DATE% %TIME%
echo  Log: %LOG%
echo ========================================
echo.

if /i "%~1"=="loop" goto :loop
call :do_send
goto :finish

:loop
set "RC=0"
:loop_again
call :do_send
if not "%ERRORLEVEL%"=="0" set "RC=%ERRORLEVEL%" & goto :finish
findstr /i /c:"Daily send limit reached" "%LOG%" >nul && goto :finish
findstr /i /c:"Send phase complete: 0 sent" "%LOG%" >nul && goto :finish
findstr /i /c:"validation_per_run is 0" "%LOG%" >nul && goto :finish
goto :loop_again

:do_send
echo --- %DATE% %TIME% --- >> "%LOG%"
echo --- %DATE% %TIME% ---
echo.
echo Please wait - Apify validation (if any) may take up to 3 minutes.
echo Send phase uses already-validated emails first (FIFO). No input required.
echo.
echo Please wait - email validation via Apify may take up to 3 minutes.>> "%LOG%"
echo No keyboard input is required. The script is working...>> "%LOG%"
echo.>> "%LOG%"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_daily_send.ps1" -LogPath "%LOG%"
set "RC=%ERRORLEVEL%"
exit /b %RC%

:finish
echo.
if "%RC%"=="0" (
  echo ========================================
  echo  Finished OK. Log: %LOG%
  echo ========================================
) else (
  echo ========================================
  echo  Exit code %RC%. Log: %LOG%
  echo ========================================
)
echo.
pause
exit /b %RC%
