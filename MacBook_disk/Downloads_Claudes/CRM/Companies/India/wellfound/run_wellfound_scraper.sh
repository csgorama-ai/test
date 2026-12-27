#!/bin/bash
# Auto-generated Mac launcher from run_wellfound_scraper.bat
set +e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_NAME="$(basename "$0" .sh)"
ROOT="/Users/sandeepjain/Downloads/Claudes"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/bin/python" ]; then
    PYTHON="$ROOT/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi
TMPDIR="${TMPDIR:-/tmp}"


echo "============================================================"
echo "  Wellfound company scraper (names + websites only)"
echo "  Folder: %CD%"
echo "============================================================"
echo
echo "  Emails are NOT collected here."
echo "  After this finishes, run: run_extract_emails.bat"
echo

if [ ! -e "venv/Scripts/python.exe" ]; then
  echo "[ERROR] Virtual environment not found. Please run setup first."
  # exit /b 1
fi

echo "Ready to scrape Wellfound."
read -r -p "Press Enter to continue..." _

echo
echo "Scraping Wellfound startups into wellfound.db ..."
# BAT: .\venv\Scripts\python.exe scrape_wellfound.py "$@"
# BAT: if !ERRORLEVEL! NEQ 0 (
echo "[ERROR] scrape_wellfound.py failed."
read -r -p "Press Enter to continue..." _
# BAT: exit /b !ERRORLEVEL!
# BAT: )

echo
echo "============================================================"
echo "  Wellfound scrape done. Companies saved in wellfound.db"
echo "  Next step for emails: run_extract_emails.bat"
echo "============================================================"
read -r -p "Press Enter to continue..." _

