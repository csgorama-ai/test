@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0" >nul
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..
set FIREFOX=C:\Program Files\Mozilla Firefox\firefox.exe
set LINKEDIN_URL=https://www.linkedin.com/feed/

echo ============================================================
echo   hiring_email_suite - LinkedIn Hiring Post Emailer
echo   Reads hiring posts of configured profiles, and emails the CV
echo   for relevant posts with an email ID (max_applications_per_cycle),
echo   then runs the keyword search, including 2 new liked posts
echo   (Me - Manage - Posts and Activity - More - Reactions)
echo ============================================================
echo.
echo   Options (pass after the .bat name):
echo     --dry-run           do everything except send / record
echo     --test-email        sample post, email to test_recipient
echo     --test-post URL     real post, email to test_recipient
echo     --check-smtp        verify Gmail app password only
echo.

if /I "%~1"=="--test-email" goto run_python
if /I "%~1"=="--check-smtp" goto run_python

if not exist "%FIREFOX%" (
    echo ERROR: Firefox not found at:
    echo   %FIREFOX%
    echo Edit FIREFOX in this .bat if installed elsewhere.
    echo.
    echo Script finished. This window closes in 2 minutes.
    timeout /t 120 /nobreak
    exit /b 1
)

echo Killing any leftover geckodriver processes...
taskkill /f /im geckodriver.exe >nul 2>&1

echo Starting Firefox with Marionette...
start "" "%FIREFOX%" --marionette "%LINKEDIN_URL%"

echo Waiting 15 seconds for LinkedIn to load...
timeout /t 15 /nobreak >nul

:run_python
cd /d "%BASE_DIR%\src"

echo Hard stop: 5 minutes from now.
rem One-line -Command: caret-continued lines put ^ inside quotes, which PowerShell then tries to run.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$a=[System.Collections.Generic.List[string]]@('-X','utf8','%BASE_DIR%\src\Zhiring_suite.py'); '%*' -split ' ' | Where-Object { $_ } | ForEach-Object { [void]$a.Add($_) }; $p=Start-Process -FilePath python -ArgumentList $a.ToArray() -PassThru -NoNewWindow; if (-not $p.WaitForExit(300000)) { Write-Host '[HardStop] 5-minute limit reached. Killing process tree.'; Get-CimInstance Win32_Process | Where-Object { $_.ParentProcessId -eq $p.Id -or $_.ProcessId -eq $p.Id } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; exit 1 } else { exit $p.ExitCode }"

rem The keyword search runs only for a normal cycle or --dry-run (it has no --test-email / --test-post).
if not "%~1"=="" if /I not "%~1"=="--dry-run" goto finished

echo.
echo ============================================================
echo   Now running the keyword search (hiring_search_suite)...
echo ============================================================
echo Waiting 5 seconds for the previous Firefox to close...
timeout /t 5 /nobreak >nul

echo Killing any leftover geckodriver processes...
taskkill /f /im geckodriver.exe >nul 2>&1

echo Starting Firefox with Marionette...
start "" "%FIREFOX%" --marionette "%LINKEDIN_URL%"

echo Waiting 15 seconds for LinkedIn to load...
timeout /t 15 /nobreak >nul

echo Hard stop: 5 minutes from now (keyword search).
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p=Start-Process -FilePath python -ArgumentList '-X','utf8','%BASE_DIR%\src\Zhiring_search_suite.py' -PassThru -NoNewWindow; if (-not $p.WaitForExit(300000)) { Write-Host '[HardStop] 5-minute limit reached. Killing process tree.'; Get-CimInstance Win32_Process | Where-Object { $_.ParentProcessId -eq $p.Id -or $_.ProcessId -eq $p.Id } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; exit 1 } else { exit $p.ExitCode }"

:finished
echo.
echo ============================================================
echo   Batch finished. This window closes in 2 minutes.
echo ============================================================
timeout /t 120 /nobreak
endlocal
exit /b 0
