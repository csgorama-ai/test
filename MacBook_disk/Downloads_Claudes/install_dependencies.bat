@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0F
setlocal EnableExtensions

REM Install Python, Node, and Playwright dependencies for Claudes projects.
REM Run from /Users/sandeepjain/Downloads/Claudes or double-click this file.

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

echo.
echo Claudes dependency installer
echo Root: %ROOT%
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found on PATH. Install Python 3 first.
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\install_dependencies.ps1" -Root "%ROOT%" %*
set "EXIT_CODE=%ERRORLEVEL%"

echo.
if not "%EXIT_CODE%"=="0" (
    echo Install failed with exit code %EXIT_CODE%.
) else (
    echo Install completed successfully.
)

pause
exit /b %EXIT_CODE%
