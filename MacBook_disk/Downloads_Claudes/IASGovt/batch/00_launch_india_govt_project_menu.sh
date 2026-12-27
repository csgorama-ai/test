#!/bin/bash
# Auto-generated Mac launcher from 00_launch_india_govt_project_menu.bat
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

cd "$SCRIPT_DIR/.."

echo
read -r -p "Press Enter to continue..." _

# --- label:menu ---
clear
echo
echo "============================================================"
echo "  India.gov.in project — Batch operations menu"
echo "============================================================"
echo
echo "  1. Scrape central ministry/department officer contacts"
echo "     batch\scrape_india_govt_ministry_officer_contacts.bat"
echo
echo "  2. Scrape state/UT department officer contacts"
echo "     batch\scrape_india_govt_state_officer_contacts.bat"
echo
echo "  3. Send outreach emails via Brevo (officer queue)"
echo "     batch\send_govt_officer_outreach_emails_brevo.bat"
echo
echo "  4. Test send one email to sandeepjain200019@gmail.com"
echo "     batch\send_test_outreach_email_to_sandeepjain200019.bat"
echo
echo "  --- quick options ---"
echo "  S  Scrape status (Central)"
echo "  T  Scrape status (State)"
echo "  L  Email send queue status"
echo "  Q  Quit"
echo
read -r -p ""Choose 1-4, S, T, L, or Q: "" CHOICE

# BAT: if /I "${CHOICE}"=="1" call "$SCRIPT_DIR/scrape_india_govt_ministry_officer_contacts.bat" & goto :menu
# BAT: if /I "${CHOICE}"=="2" call "$SCRIPT_DIR/scrape_india_govt_state_officer_contacts.bat" & goto :menu
# BAT: if /I "${CHOICE}"=="3" call "$SCRIPT_DIR/send_govt_officer_outreach_emails_brevo.bat" & goto :menu
# BAT: if /I "${CHOICE}"=="4" call "$SCRIPT_DIR/send_test_outreach_email_to_sandeepjain200019.bat" & goto :menu
# BAT: if /I "${CHOICE}"=="S" call "$SCRIPT_DIR/scrape_india_govt_ministry_officer_contacts.bat" status & pause & goto :menu
# BAT: if /I "${CHOICE}"=="T" call "$SCRIPT_DIR/scrape_india_govt_state_officer_contacts.bat" status & pause & goto :menu
# BAT: if /I "${CHOICE}"=="L" call "$SCRIPT_DIR/send_govt_officer_outreach_emails_brevo.bat" list & pause & goto :menu
if [[ "${CHOICE}" == "Q" ]]; then
  # echo.
  # pause
  # exit /b 0
fi

echo "Invalid choice."
read -r -p "Press Enter to continue..." _
# BAT: goto :menu

