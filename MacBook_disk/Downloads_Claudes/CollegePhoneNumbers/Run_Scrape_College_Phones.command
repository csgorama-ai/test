#!/bin/bash
# Scrape phone numbers of India colleges from their own websites (homepage + contact /
# about pages); each number labelled mobile / landline / toll_free. No search engine used.
# College list read from the AISHE colleges DB; results -> data/college_phones.db.
# Resumable: Ctrl+C any time, run again. Colleges with faculty emails go first.
# Emails jainsandeep729@gmail.com at 50% / 75% / finish (Jobs/email_notify.py).
#
# Extra args pass through, e.g.:  --state Maharashtra --limit 500
#
# Double-click or: open this .command from Finder.
set +e
cd "$(dirname "$0")" || exit 1

CLAUDES="/Users/sandeepjain/Downloads/Claudes"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$CLAUDES/.venv/bin/python" ]; then
    PYTHON="$CLAUDES/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

echo "=============================================="
echo " India colleges — phone number scrape"
echo " Python: $PYTHON"
echo " Folder: $(pwd)"
echo "=============================================="
echo ""

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

"${CAFFEINATE[@]}" "$PYTHON" scrape_college_phones.py "$@"
RC=$?

echo ""
echo "Exit code: $RC"
echo "Export:  $PYTHON scrape_college_phones.py --export output/college_phones.csv"
read -r -p "Press Enter to close..."
exit "$RC"
