@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
rem Shared setup: cd to project root, ensure folders + config exist.
cd /d "%~dp0.."
if not exist "data" mkdir "data"
if not exist "logs" mkdir "logs"
if not exist "output" mkdir "output"
if not exist "config\scrape_config.json" (
  if exist "config\scrape_config.example.json" (
    echo Creating config\scrape_config.json from example...
    copy /Y config\scrape_config.example.json config\scrape_config.json >nul
  )
)
