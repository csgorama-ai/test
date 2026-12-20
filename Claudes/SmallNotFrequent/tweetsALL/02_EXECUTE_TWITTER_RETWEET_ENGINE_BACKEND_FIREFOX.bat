@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title Retweet Engine Backend Runner
color 0F
cd /d /Users/sandeepjain/Downloads/Claudes/SmallNotFrequent/tweetsALL

echo =======================================================
echo          Executing Retweets from Backend
echo =======================================================
echo.

python -u run_retweets_backend.py

echo.
echo =======================================================
echo Retweet process finished.
echo =======================================================
echo.
pause
