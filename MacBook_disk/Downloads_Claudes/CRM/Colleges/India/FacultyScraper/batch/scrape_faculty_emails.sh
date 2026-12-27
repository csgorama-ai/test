#!/bin/bash
# Mac launcher: scrape faculty emails by sequential state priority
# Uses caffeinate so the Mac does not sleep without keyboard/mouse activity.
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

# batch/ -> project root
cd "$SCRIPT_DIR/.." || exit 1
if [ -f "$SCRIPT_DIR/_env.sh" ]; then
  # shellcheck disable=SC1091
  source "$SCRIPT_DIR/_env.sh"
fi

RC=0

echo
echo "============================================================"
echo "  Scrape faculty emails (Sequential State Priority)"
echo "  Folder: $PWD"
echo "  Parallel workers + short timeouts (see config/scrape_config.json)"
echo "  Sleep prevention: caffeinate (lid can stay closed on AC power)"
echo "============================================================"
echo

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

while true; do
  NEXT_STATE="$("$PYTHON" get_next_state.py | tr -d '\r' | tail -n 1 | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
  if [ -z "$NEXT_STATE" ]; then
    echo
    echo "============================================================"
    echo "All specified states have been completely processed!"
    echo "============================================================"
    break
  fi

  echo
  echo "------------------------------------------------------------"
  echo "Next state to scrape: $NEXT_STATE"
  echo "------------------------------------------------------------"
  "${CAFFEINATE[@]}" "$PYTHON" scrape_faculty_emails.py --state "$NEXT_STATE"
  RC=$?

  if [ "$RC" -ne 0 ]; then
    echo
    echo "[ERROR] Scraper failed or crashed with code $RC"
    break
  fi

  echo
  echo "Finished $NEXT_STATE. Moving to the next state automatically..."
  sleep 3
done

echo
read -r -p "Press Enter to continue..." _
exit "$RC"
