@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0A
setlocal EnableExtensions
cd /d "%~dp0.."

echo.
pause

:menu
cls
echo.
echo ============================================================
echo   India.gov.in project — Batch operations menu
echo ============================================================
echo.
echo   1. Scrape central ministry/department officer contacts
echo      batch\scrape_india_govt_ministry_officer_contacts.bat
echo.
echo   2. Scrape state/UT department officer contacts
echo      batch\scrape_india_govt_state_officer_contacts.bat
echo.
echo   3. Send outreach emails via Brevo (officer queue)
echo      batch\send_govt_officer_outreach_emails_brevo.bat
echo.
echo   4. Test send one email to sandeepjain200019@gmail.com
echo      batch\send_test_outreach_email_to_sandeepjain200019.bat
echo.
echo   --- quick options ---
echo   S  Scrape status (Central)
echo   T  Scrape status (State)
echo   L  Email send queue status
echo   Q  Quit
echo.
set /p CHOICE="Choose 1-4, S, T, L, or Q: "

if /I "%CHOICE%"=="1" call "%~dp0scrape_india_govt_ministry_officer_contacts.bat" & goto :menu
if /I "%CHOICE%"=="2" call "%~dp0scrape_india_govt_state_officer_contacts.bat" & goto :menu
if /I "%CHOICE%"=="3" call "%~dp0send_govt_officer_outreach_emails_brevo.bat" & goto :menu
if /I "%CHOICE%"=="4" call "%~dp0send_test_outreach_email_to_sandeepjain200019.bat" & goto :menu
if /I "%CHOICE%"=="S" call "%~dp0scrape_india_govt_ministry_officer_contacts.bat" status & pause & goto :menu
if /I "%CHOICE%"=="T" call "%~dp0scrape_india_govt_state_officer_contacts.bat" status & pause & goto :menu
if /I "%CHOICE%"=="L" call "%~dp0send_govt_officer_outreach_emails_brevo.bat" list & pause & goto :menu
if /I "%CHOICE%"=="Q" (
  echo.
  pause
  exit /b 0
)

echo Invalid choice.
pause
goto :menu
