@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0" >nul
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0D
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..

echo ============================================================
echo   college_suite - Competition DMs (PlacementHub, Avast)
echo ============================================================
echo.
echo   This batch file will:
echo   - Start Avast (own profile: avast_profile, port 9251) and open Instagram
echo   - Send the PlacementHub competition pitch as a direct message
echo   - Up to 20 messages per cycle (config\run_settings_dm.json)
echo.
echo   Shares campaigns\placementhub_bcc_2026 DB with the comment suites.
echo   Records messaging_went_through (1/0) per college in college_messages.
echo   Prefers colleges marked comments-limited, then other unmessaged handles.
echo.
echo   Tip: run "college_suite_13_placementhub_dm.bat --preview" to print the
echo   DM template without opening the browser.
echo.

cd /d "%BASE_DIR%\src"
python -X utf8 "%BASE_DIR%\src\college_suite_dm.py" %*

echo.
echo ============================================================
echo   Batch finished. This window closes in 2 minutes.
echo ============================================================
ping -n 121 127.0.0.1 >nul
endlocal
exit /b 0
