#!/bin/bash
# One-time: re-open employer contacts skipped as verify:Unknown (campaign 3, since
# 2026-10-13) so the next batch re-verifies them and sends only the Valid ones.
# Run only AFTER the current employer batch has finished.
cd "$(dirname "$0")" || exit 1

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "python3 not found. Install Python 3 or set PYTHON."
  read -r -p "Press Enter to close..."
  exit 1
fi

echo "=============================================="
echo " InternSafari Hire Interns - reset verify Unknown"
echo " Folder: $(pwd)"
echo "=============================================="
echo ""

"$PYTHON" reset_verify_unknown.py "$@"
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
echo "Next: run Run_Hire_Interns_Batch_10000.command"
read -r -p "Press Enter to close this window..."

exit "$EXIT_CODE"
