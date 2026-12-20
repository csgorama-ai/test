@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 03
cd /d "%~dp0"
echo ============================================================
echo   FACEBOOK COMMENT BOT (DRY RUN)  —  v1.0
echo   Navigates to random search URLs and simulates comments
echo ============================================================
echo.
echo   Log file   : %~dp0facebook_bot.log
echo   Config file: %~dp0config.json
echo   Mode       : DRY RUN (no modifications or DB updates)
echo.

python facebook_comment.py --dry-run

echo.
echo [%time%] Dry run complete.
pause
