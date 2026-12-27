@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 09

cd /d /Users/sandeepjain/Downloads/Claudes/CVL

echo =========================
echo Git Status
echo =========================
git status

echo.
set /p msg="Enter commit message: "

git add .

git commit -m "%msg%"

git push origin main

echo.
echo =========================
echo Push Complete
echo =========================

pause
