@echo off
setlocal
title Script 7 - campus browser setup (reuses LinkedIn profile)
cd /d "%~dp0"
echo.
echo === Script 7A: browser setup ===
echo Uses the LinkedIn project's Edge profile and downloads folder
echo (download path is NOT changed).
echo If that profile is already set up for SingleFile, you can skip this.
echo.
python "%~dp0run_search_and_save.py" --setup
echo.
pause
endlocal
