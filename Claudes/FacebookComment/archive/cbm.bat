@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0F
cd "C:\Users\sandeep\Downloads\CVL"

echo [%time%] Starting bounce checker...
echo. | python check_bounces.py

echo [%time%] Bounce check done. Starting email sender...
python send_linkedin_campaigns_params.py --country Austria --per-profile 5

echo [%time%] All done.
