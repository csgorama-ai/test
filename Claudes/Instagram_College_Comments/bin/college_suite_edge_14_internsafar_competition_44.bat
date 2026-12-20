@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0" >nul
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..

echo ============================================================
echo   college_suite_edge - Competition campaign (Internsafar, Edge)
echo ============================================================
echo.
echo   This batch file will:
echo   - Start Microsoft Edge (own profile: edge_profile, port 9227) and open Instagram
echo   - Run the PlacementHub Inter-College Business Case Competition 2026 campaign
echo     using the Internsafar account
echo.
echo   Shares campaigns\placementhub_bcc_2026 (campaign.json + comments DB) with
echo   college_suite_13_placementhub — colleges already commented are skipped, so
echo   this run continues the same sequence (no duplication).
echo.
echo   Internsafar default campaign is unchanged: use college_suite_edge_14_internsafar_43.bat
echo   Tip: run "college_suite_edge_14_internsafar_competition.bat --preview" to only print
echo   AI comment variants without opening the browser.
echo.

cd /d "%BASE_DIR%\src"
python -X utf8 "%BASE_DIR%\src\college_suite_edge_competition.py" %*

echo.
echo ============================================================
echo   Batch finished. This window closes in 2 minutes.
echo ============================================================
timeout /t 120 /nobreak
endlocal
exit /b 0
