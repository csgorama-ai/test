@echo off
REM Do not call register_runners here — renaming this bat mid-run makes Windows
REM exit immediately with "The batch file cannot be found."
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)" 2>nul
color 0E
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..

echo ============================================================
echo   inbox_hiring_emailer_PublicLI
echo   Reads jainsandeep729 Gmail (subject Jobs or blank),
echo   opens LinkedIn post links from that mail in Edge InPrivate,
echo   saves post text to temp JSON, then drafts/sends offline.
echo   Browser: Microsoft Edge InPrivate (logged-out), port 9342
echo ============================================================
echo.
echo   Options (pass after the .bat name):
echo     --dry-run           do everything except send / record
echo     --list-inbox        show matching links only
echo     --check-imap        verify Gmail app password (IMAP) only
echo     --self-test         subject and link checks, no network
echo.

if /I "%~1"=="--list-inbox" goto run_python
if /I "%~1"=="--check-imap" goto run_python
if /I "%~1"=="--self-test" goto run_python

echo Edge InPrivate will be launched by the script for post URLs only.
echo.

:run_python
cd /d "%BASE_DIR%\src"
if not exist "%BASE_DIR%\src\Zinbox_hiring_suite.py" (
  echo ERROR: suite not found: "%BASE_DIR%\src\Zinbox_hiring_suite.py"
  pause
  exit /b 1
)
python -X utf8 "%BASE_DIR%\src\Zinbox_hiring_suite.py" %*
set "RC=%ERRORLEVEL%"

echo.
echo ============================================================
echo   Batch finished (exit %RC%). This window closes in 2 minutes.
echo ============================================================
timeout /t 120 /nobreak
endlocal
exit /b %RC%
