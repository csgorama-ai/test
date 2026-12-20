@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0D
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..

echo ============================================================
echo   college_test_edge - Edge + Instagram login test (second account)
echo ============================================================
echo.
echo   This batch file will:
echo   - Start Microsoft Edge (own profile: edge_profile, port 9227)
echo   - Wait for you to log in / solve a human check if needed
echo   - Open your own Instagram handle and confirm it is logged in
echo   - NOT like or comment on anything
echo.
echo   Edge is left running. Run "college_test_edge.bat --close"
echo   to close it at the end instead.
echo.

cd /d "%BASE_DIR%\src"
python -X utf8 "%BASE_DIR%\src\college_test_edge.py" %*

echo.
echo ============================================================
echo   Test finished. Check logs_and_reports\
echo ============================================================
pause
endlocal
