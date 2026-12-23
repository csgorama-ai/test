@echo off
rem Pumble DM digest launcher. No prompts.
rem   Double-click        -> runs the DEFAULT_CHANNEL below for DEFAULT_DAYS
rem   run.bat saad        -> overrides the channel
rem   run.bat saad 30     -> overrides channel and days
rem Channel names come from channels.json.

set "DEFAULT_CHANNEL=shreekar"
set "DEFAULT_DAYS=14"

cd /d "%~dp0"
title Pumble Digest

set "CH=%~1"
set "DAYS=%~2"
if "%CH%"=="" set "CH=%DEFAULT_CHANNEL%"
if "%DAYS%"=="" set "DAYS=%DEFAULT_DAYS%"

python run_digest.py "%CH%" --days %DAYS% --open
if errorlevel 1 (
    echo.
    echo Run failed. See the message above.
)

echo.
pause
