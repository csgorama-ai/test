@echo off
setlocal
title Script 7 - Campus hiring Google searches + SingleFile
cd /d "%~dp0"
echo.
echo === Script 7B: campus hiring searches ===
echo Opens campus / TPO Google searches (page 1 only) in Edge.
echo SingleFile still saves into the LinkedIn project's 07\downloads folder.
echo When every tab is open it beeps: right-click SingleFile ^> "Save all tabs".
echo Keys: S = skip, R = reload, E = accept soft-block as empty, Q = stop, D = stop waiting.
echo After this: run Script 8 to move downloads and extract CSV.
echo.
python "%~dp0run_search_and_save.py" %*
set ERR=%ERRORLEVEL%
echo.
if not "%ERR%"=="0" echo Script 7B finished with code %ERR%.
pause
endlocal
