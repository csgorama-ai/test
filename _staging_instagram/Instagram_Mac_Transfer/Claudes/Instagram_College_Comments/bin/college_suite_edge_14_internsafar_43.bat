@echo off
python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0" >nul
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0A
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..

echo ============================================================
echo   college_suite_edge - Instagram College Comments (Internsafar, second account, Edge)
echo ============================================================
echo.
echo   This batch file will:
echo   - Start Microsoft Edge (own profile: edge_profile, port 9227) and open Instagram
echo   - Run college_suite_edge.py (fresh AI comment per post, in varied styles)
echo.
echo   Input CSV and number of comments come from config\run_settings_edge.json
echo   Shares data\college_comments.db with the Brave account, so a college
echo   commented on by one account is skipped by the other.
echo.
echo   First time: log in to the second Instagram account in the Edge window that opens.
echo   Tip: run "college_suite_edge_14_internsafar.bat --preview" to only print AI comment
echo   variants without opening the browser.
echo.

cd /d "%BASE_DIR%\src"
python -X utf8 "%BASE_DIR%\src\college_suite_edge.py" %*

echo.
echo ============================================================
echo   Batch finished. This window closes in 2 minutes.
echo ============================================================
timeout /t 120 /nobreak
endlocal
exit /b 0
