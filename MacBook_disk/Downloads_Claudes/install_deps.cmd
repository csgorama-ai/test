@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0install_dependencies.ps1" -Root "/Users/sandeepjain/Downloads/Claudes" -SkipNode -SkipPlaywrightBrowsers %*
