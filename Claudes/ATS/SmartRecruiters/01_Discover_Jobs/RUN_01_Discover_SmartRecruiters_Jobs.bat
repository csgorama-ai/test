@echo off
cd /d "%~dp0\.."
python 01_Discover_Jobs\discover_jobs.py %*
pause
