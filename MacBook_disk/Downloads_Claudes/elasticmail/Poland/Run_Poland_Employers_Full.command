#!/bin/bash
# Double-click to send ALL pending Poland employer GCC emails.
# Same flow as Gulf / international: verify -> send Valid only;
# pauses every 100 emails. Uses shared do_not_email list.
# Source: europe_company_scrape/Poland/data/companies_poland.db
cd "$(dirname "$0")" || exit 1

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "python3 not found. Install Python 3 or set PYTHON."
  read -r -p "Press Enter to close..."
  exit 1
fi

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

echo "=============================================="
echo " Poland Employers - GCC (international-style)"
echo " Flow: verify -> send Valid only"
echo " Source: europe_company_scrape/Poland companies DB"
echo " Rate limit: pause every 100 emails"
echo " Folder: $(pwd)"
echo " Sleep prevention: caffeinate (AC power recommended)"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --no-prompt
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."

exit "$EXIT_CODE"
