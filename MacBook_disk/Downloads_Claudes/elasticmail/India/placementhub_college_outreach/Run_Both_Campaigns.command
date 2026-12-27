#!/bin/bash
# Double-click: send both PlacementHub college outreach emails to all pending recipients.
cd "$(dirname "$0")" || exit 1

CLAUDES="$(cd ../../.. && pwd)"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$CLAUDES/.venv/bin/python" ]; then
    PYTHON="$CLAUDES/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

echo "=============================================="
echo " PlacementHub college outreach — BOTH emails"
echo " Folder: $(pwd)"
echo " campaign_1 then campaign_2 (all pending)"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" send_emails.py --campaign both --no-prompt
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."

exit "$EXIT_CODE"
