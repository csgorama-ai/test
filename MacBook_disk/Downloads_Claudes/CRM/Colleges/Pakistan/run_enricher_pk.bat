@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
echo Starting Pakistan Website Enricher Script...
echo This will search for and add missing websites for colleges in colleges_pakistan.db
echo Please wait, this may take a few hours for 3,800+ colleges due to search delays...
python enrich_websites_pk.py --limit 99999
echo.
echo Website enrichment complete!
pause
