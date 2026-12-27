@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0A
setlocal EnableExtensions
cd /d "%~dp0.."

echo.
pause

rem Send one real test email to verify Brevo + template (no bulk queue, no DB update).
rem Recipient is fixed below for safe dry-run testing.

set "TEST_TO=sandeepjain200019@gmail.com"

echo.
echo ============================================================
echo   Test send — PlacementHub govt outreach email (Brevo)
echo   To: %TEST_TO%
echo ============================================================
echo.

python send_govt_emails.py --test-send "%TEST_TO%"
set "RC=%ERRORLEVEL%"

if "%RC%"=="0" (
  echo Done — check inbox for %TEST_TO%
) else (
  echo Failed ^(exit %RC%^).
)
echo.
pause
exit /b %RC%
