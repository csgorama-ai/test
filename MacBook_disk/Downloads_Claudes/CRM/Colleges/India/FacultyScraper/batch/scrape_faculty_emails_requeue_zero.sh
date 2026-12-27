#!/bin/bash
# Re-queue colleges marked done/failed/skipped that still have zero emails
set +e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="/Users/sandeepjain/Downloads/Claudes"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/bin/python" ]; then
    PYTHON="$ROOT/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

cd "$SCRIPT_DIR/.." || exit 1

echo
echo "============================================================"
echo "  Re-queue colleges with zero emails"
echo "  Folder: $PWD"
echo "============================================================"
echo

"$PYTHON" scrape_faculty_emails.py --requeue-zero-emails
RC=$?

echo
read -r -p "Press Enter to continue..." _
exit "$RC"
