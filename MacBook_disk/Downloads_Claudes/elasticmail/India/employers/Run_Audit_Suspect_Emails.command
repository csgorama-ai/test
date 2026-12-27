#!/bin/bash
# Pre-scan employer DBs for technical / junk emails (no sending).
cd "$(dirname "$0")" || exit 1

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "python3 not found. Install Python 3 or set PYTHON."
  read -r -p "Press Enter to close..."
  exit 1
fi

echo "=============================================="
echo " InternSafari Hire Interns - EMAIL AUDIT"
echo " Scans company DBs for blocked + suspect emails"
echo " Does NOT send. Report saved under logs/"
echo "=============================================="
echo ""

"$PYTHON" send_emails.py --audit
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
echo "Tip: add confirmed junk domains to blocked_domains.txt"
read -r -p "Press Enter to close this window..."

exit "$EXIT_CODE"
