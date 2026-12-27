@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0" >nul
echo Hard stop: 20 minutes from now.
rem Firefox Easy Apply (project 79). Dedicated firefox_user_data/ with saved LinkedIn session.
rem After the cycle, close automation Firefox for that profile / Marionette, then exit.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p = Start-Process -FilePath python -ArgumentList '-u','E:\Claudes\Firefox LinkedIn_JobsAutomation_Sandeep_79\src\run_easy_apply_firefox.py' -PassThru -NoNewWindow; if (-not $p.WaitForExit(1200000)) { Write-Host '[HardStop] 20-minute limit reached. Killing process tree.'; Get-CimInstance Win32_Process | Where-Object { $_.ParentProcessId -eq $p.Id -or $_.ProcessId -eq $p.Id } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; exit 1 } else { exit $p.ExitCode }"
set "RC=%ERRORLEVEL%"
echo Closing automation Firefox (Sandeep profile / Marionette) if still open...
powershell -NoProfile -ExecutionPolicy Bypass -Command "taskkill /F /IM geckodriver.exe 2>$null; $needle = 'E:\Claudes\Firefox LinkedIn_JobsAutomation_Sandeep_79\firefox_user_data'; Get-CimInstance Win32_Process -Filter \"Name='firefox.exe'\" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -and ($_.CommandLine.ToLower().Contains($needle.ToLower()) -or $_.CommandLine.ToLower().Contains('--marionette')) } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
echo Done. Window will close now.
exit /b %RC%
