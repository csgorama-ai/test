@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0" >nul
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..

echo ============================================================
echo   college_suite - Instagram College Comments (PlacementHub, Brave)
echo ============================================================
echo.
echo   This batch file will:
echo   - Start Brave (own profile: brave_profile, port 9226) and open Instagram
echo   - Run college_suite.py (fresh AI comment per post, in varied styles)
echo.
echo   Input CSV and number of comments come from config\run_settings.json
echo.
echo   Brave is used so this can run in parallel with the Firefox / Chrome suites.
echo   First time: log in to Instagram in the Brave window that opens.
echo   Tip: run "college_suite_13_placementhub.bat --preview" to only print AI comment
echo   variants without opening the browser.
echo.

cd /d "%BASE_DIR%\src"
python -X utf8 "%BASE_DIR%\src\college_suite.py" %*

echo.
echo ============================================================
echo   Batch finished. This window closes in 2 minutes.
echo ============================================================
timeout /t 120 /nobreak
endlocal
exit /b 0
