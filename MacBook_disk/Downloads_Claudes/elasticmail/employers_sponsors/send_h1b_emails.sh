#!/bin/bash
# Send US H1B sponsor outreach emails via Elastic Email
# Keeps Mac awake with caffeinate while the send script runs.
cd "$(dirname "$0")" || exit 1
PYTHON="${PYTHON:-python3}"

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

echo "Sleep prevention: caffeinate (lid can stay closed on AC power)"
exec "${CAFFEINATE[@]}" "$PYTHON" send_h1b_emails.py "$@"
