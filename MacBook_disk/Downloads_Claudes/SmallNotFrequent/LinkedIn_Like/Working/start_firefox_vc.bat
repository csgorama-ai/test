@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 09
echo.
echo ============================================
echo  Starting Firefox for LinkedIn VC Bot
echo  Keep this window open while bot is running
echo ============================================
echo.
"C:\Program Files\Mozilla Firefox\firefox.exe" --marionette --marionette-port 2828 --profile "C:\Users\sandeep\AppData\Roaming\Mozilla\Firefox\Profiles\DvUA0K9i.Profile 2" --no-remote
