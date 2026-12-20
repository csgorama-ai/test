@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0" >nul
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0D
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..
set LINKEDIN_URL=https://www.linkedin.com/feed/

echo ============================================================
echo   hiring_email_suite_sandeep
echo   LinkedIn Hiring Post Emailer - Sandeep's account
echo   Scans hiring posts, emails CV for relevant posts
echo   Uses send-and-rest: closes Chrome between emails to
echo   reduce continuous LinkedIn uptime and avoid rate limits.
echo   Browser: Chrome, Profile 2 (sandeepjain200019), port 9333
echo ============================================================
echo.
echo   Config: config\hiring_email_settings.json
echo     max_applications_per_cycle  (how many emails per run)
echo     posts_per_batch             (profiles before Firefox restart)
echo     rest_between_batches_seconds (pause between batches)
echo.
echo   Options (pass after the .bat name):
echo     --dry-run           do everything except send / record
echo     --test-email        sample post, email to test_recipient
echo     --test-post URL     real post, email to test_recipient
echo     --check-smtp        verify Gmail app password only
echo.

if /I "%~1"=="--test-email" goto run_python
if /I "%~1"=="--check-smtp" goto run_python

echo Killing any leftover chromedriver processes...
taskkill /f /im chromedriver.exe >nul 2>&1

echo Chrome will be launched automatically by the script (Profile 2 - sandeepjain200019).
echo.

:run_python
cd /d "%BASE_DIR%\src"

echo Hard stop: 45 minutes from now.
rem One-line -Command only: caret-continued lines put ^ inside quotes, so cmd then tries to run $p as a command.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p = Start-Process -FilePath python -ArgumentList '-X','utf8','%BASE_DIR%\src\Zhiring_suite.py' -PassThru -NoNewWindow; if (-not $p.WaitForExit(2700000)) { Write-Host '[HardStop] 45-minute limit reached. Killing process tree.'; Get-CimInstance Win32_Process | Where-Object { $_.ParentProcessId -eq $p.Id -or $_.ProcessId -eq $p.Id } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; exit 1 } else { exit $p.ExitCode }"

:finished
echo.
echo ============================================================
echo   Batch finished. This window closes in 2 minutes.
echo ============================================================
timeout /t 120 /nobreak
endlocal
exit /b 0
