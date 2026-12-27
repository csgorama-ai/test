#!/bin/bash
# Auto-generated Mac launcher from run_extract_emails.bat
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
echo "  Company website email extractor"
echo "  Folder: %CD%"
echo "============================================================"
echo
echo "  Uses companies already saved in wellfound.db"
echo "  (run run_wellfound_scraper.bat first if the DB is empty)"
echo

if [ ! -e "venv/Scripts/python.exe" ]; then
  echo "[ERROR] Virtual environment not found. Please run setup first."
  # exit /b 1
fi

echo "Ready to scrape emails from company websites."
read -r -p "Press Enter to continue..." _

echo
echo "[1/2] Extracting emails from company websites..."
# BAT: .\venv\Scripts\python.exe extract_wellfound_emails.py "$@"
# BAT: if !ERRORLEVEL! NEQ 0 (
echo "[ERROR] extract_wellfound_emails.py failed."
read -r -p "Press Enter to continue..." _
# BAT: exit /b !ERRORLEVEL!
# BAT: )

echo
echo "[2/2] Exporting results to CSV..."
# BAT: .\venv\Scripts\python.exe export_csv.py
# BAT: if !ERRORLEVEL! NEQ 0 (
echo "[ERROR] export_csv.py failed."
read -r -p "Press Enter to continue..." _
# BAT: exit /b !ERRORLEVEL!
# BAT: )

echo
echo "============================================================"
echo "  Email extraction done. Results: wellfound_exported.csv"
echo "============================================================"
read -r -p "Press Enter to continue..." _

