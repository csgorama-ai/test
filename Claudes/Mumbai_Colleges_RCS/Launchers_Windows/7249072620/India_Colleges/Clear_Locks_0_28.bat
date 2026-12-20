@echo off
color 0C
title PlacementHub - Clear Stale Lock Files

echo =================================================
echo   Clear Stale Launcher Lock Files
echo =================================================
echo.

set "found=0"
for %%L in (
    "%TEMP%\Send_India_Colleges_RCS_2.lock"
    "%TEMP%\Test_India_Colleges_RCS_3.lock"
    "%TEMP%\Send_Mumbai_Colleges_RCS_5.lock"
) do (
    if exist %%L (
        del %%L
        echo [Removed] %%L
        set "found=1"
    )
)

if "%found%"=="0" (
    echo [OK] No stale lock files found. Nothing to clear.
) else (
    echo.
    echo [Done] Lock files cleared. You can now re-run the launcher.
)

echo.
pause
