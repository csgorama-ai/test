@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0F
rem Send a real test email to sandeepjain200019@gmail.com to verify API keys and layout
python "%~dp0send_emails.py" --test-email sandeepjain200019@gmail.com --test-name Sandeep
pause
