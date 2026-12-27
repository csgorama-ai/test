@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0A
setlocal EnableExtensions
cd /d "%~dp0.."
set "RC=0"

echo.
pause

rem Send PlacementHub outreach emails to india.gov.in officers via Brevo (FIFO queue).
rem
rem Usage:
rem   batch\send_govt_officer_outreach_emails_brevo.bat
rem   batch\send_govt_officer_outreach_emails_brevo.bat loop
rem   batch\send_govt_officer_outreach_emails_brevo.bat list
rem   batch\send_govt_officer_outreach_emails_brevo.bat dry
rem   batch\send_govt_officer_outreach_emails_brevo.bat test your@email.com
rem   batch\send_govt_officer_outreach_emails_brevo.bat audit

if not exist "data" mkdir "data"
if not exist "logs" mkdir "logs"

if not exist "config\mail_config.json" (
  if exist "config\mail_config.example.json" (
    echo Creating config\mail_config.json from example...
    copy /Y config\mail_config.example.json config\mail_config.json >nul
  ) else (
    echo ERROR: config\mail_config.example.json not found.
    set "RC=1"
    goto :finish
  )
)

if not exist "config\pipeline_config.json" (
  if exist "config\pipeline_config.example.json" (
    copy /Y config\pipeline_config.example.json config\pipeline_config.json >nul
  )
)

if /I "%~1"=="list" goto :list
if /I "%~1"=="dry" goto :dry
if /I "%~1"=="test" goto :test
if /I "%~1"=="audit" goto :audit
if /I "%~1"=="loop" goto :loop

echo.
echo ============================================================
echo   Send govt officer outreach emails via Brevo
echo   Folder: %CD%
echo   Config: config\mail_config.json + config\pipeline_config.json
echo ============================================================
echo.

call :do_send
goto :finish

:loop
echo.
echo ============================================================
echo   Email send loop — until daily limit or queue empty
echo ============================================================
echo.
:loop_again
call :do_send
if not "%ERRORLEVEL%"=="0" set "RC=%ERRORLEVEL%" & goto :finish
call :has_remaining
if errorlevel 1 goto :finish
goto :loop_again

:list
python send_govt_emails.py --list
set "RC=%ERRORLEVEL%"
goto :finish

:dry
python send_govt_emails.py --dry-run
set "RC=%ERRORLEVEL%"
goto :finish

:test
if "%~2"=="" (
  echo Usage: send_govt_officer_outreach_emails_brevo.bat test your@email.com
  set "RC=1"
  goto :finish
)
python send_govt_emails.py --test-send "%~2"
set "RC=%ERRORLEVEL%"
goto :finish

:audit
python send_govt_emails.py --audit-brevo
set "RC=%ERRORLEVEL%"
goto :finish

:do_send
python send_govt_emails.py --send-only
set "RC=%ERRORLEVEL%"
exit /b %RC%

:has_remaining
python "%~dp0check_send_remaining.py"
exit /b %ERRORLEVEL%

:finish
echo.
pause
exit /b %RC%
