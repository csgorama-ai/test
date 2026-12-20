@echo off
echo Starting Naukri Automation Tests...

set "PROJECT_ROOT=%~dp0.."
cd /d "%PROJECT_ROOT%"

set /p TEST_NAME="Enter test script name (e.g. test_buttons.py or press Enter to run test_full_loop.py): "
if "%TEST_NAME%"=="" set "TEST_NAME=test_full_loop.py"

if not exist "tests\%TEST_NAME%" (
    echo ERROR: Script tests\%TEST_NAME% does not exist!
    pause
    exit /b 1
)

echo Running tests\%TEST_NAME%...
python "tests\%TEST_NAME%"

echo.
echo Test finished!
pause
