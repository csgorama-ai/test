@echo off
rem Per-developer Pumble reports (developers and chats are listed in team.json). No prompts.
rem   Double-click        -> last DEFAULT_DAYS days
rem   run_team.bat 30     -> last 30 days

set "DEFAULT_DAYS=14"

cd /d "%~dp0"
title Pumble Developer Reports

set "DAYS=%~1"
if "%DAYS%"=="" set "DAYS=%DEFAULT_DAYS%"

python run_digest.py --team --days %DAYS% --open
if errorlevel 1 (
    echo.
    echo Run failed. See the message above.
)

echo.
pause
