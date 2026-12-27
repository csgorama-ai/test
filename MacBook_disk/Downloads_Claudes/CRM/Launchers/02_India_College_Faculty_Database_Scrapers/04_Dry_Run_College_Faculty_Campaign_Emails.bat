@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
title "Dry-Run College and Faculty Campaign Emails Preview"

cd /d "%~dp0..\..\Colleges\India\FacultyScraper"

python campaign_email_sender.py --dry-run

pause
