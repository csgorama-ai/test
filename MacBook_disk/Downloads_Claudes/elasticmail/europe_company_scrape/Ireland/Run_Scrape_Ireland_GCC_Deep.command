#!/bin/bash
# Ireland GCC deep scrape: product/service keywords x major cities + nationwide,
# top 20 results per query, Irish (.ie) company sites only.
# Adds to the same companies_ireland.db that the Ireland GCC sender reads.
# Keeps Mac awake with caffeinate so lid can stay closed on AC power.
cd "$(dirname "$0")" || exit 1

CLAUDES="$(cd ../../.. && pwd)"
if [ -x "$CLAUDES/.venv/bin/python" ]; then
  PYTHON="$CLAUDES/.venv/bin/python"
elif [ -n "${PYTHON:-}" ]; then
  :
else
  PYTHON="python3"
fi

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

echo "=============================================="
echo " Europe scrape — Ireland GCC DEEP (keywords)"
echo " keywords × (Dublin, Cork, Galway, Limerick, Waterford + nationwide)"
echo " → top 20 results → .ie company sites → emails"
echo " Python: $PYTHON"
echo " Folder: $(pwd)"
echo " Sleep prevention: caffeinate (AC power recommended)"
echo "=============================================="
echo ""

"${CAFFEINATE[@]}" "$PYTHON" scrape.py --config config_gcc_deep.json "$@"
EXIT_CODE=$?

echo ""
echo "Exit code: $EXIT_CODE"
read -r -p "Press Enter to close this window..."
exit "$EXIT_CODE"
