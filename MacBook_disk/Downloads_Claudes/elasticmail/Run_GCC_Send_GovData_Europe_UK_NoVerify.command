#!/bin/bash
# Unattended GCC send to the Wikidata-enriched government lists, WITHOUT
# Elastic verification (verify is blocked by the plan's contacts limit):
#   1. employers_international  - Netherlands, Norway, Denmark SIRI, Sweden,
#                                 Germany, other GovData countries (excl. US/UK)
#   2. employers_sponsors (UK)  - UK Licensed Sponsors (mail_config_uk.json),
#                                 only the Wikidata emails added 2026-09-28+
#                                 (older search-based UK matches are unreliable),
#                                 skipping government / public-sector inboxes
#
# Before each sender, block_already_sent_gcc.py adds every address already sent
# by any GCC sender to the shared do-not-email list, so nobody gets it twice.
# Junk / dead-domain addresses were already removed by prefilter_invalid_emails.py.
#
# Extra args (e.g. --limit 50) are passed to both senders.
# Plug into AC power; lid can stay closed (caffeinate).
set +e
cd "$(dirname "$0")" || exit 1

CLAUDES="$(cd .. && pwd)"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$CLAUDES/.venv/bin/python" ]; then
    PYTHON="$CLAUDES/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

echo "=============================================="
echo " GCC send - GovData Europe + UK Sponsors"
echo " Flow: NO verification -> send all pre-filtered"
echo " 1) employers_international  2) UK sponsors (Wikidata 2026-09-28+, no gov)"
echo " Python: $PYTHON"
echo " Folder: $(pwd)"
echo " Sleep prevention: caffeinate"
echo "=============================================="
echo ""
echo "Starting in 5 seconds... (Ctrl+C to cancel)"
sleep 5

if command -v caffeinate >/dev/null 2>&1; then
  CAFFEINATE=(caffeinate -dims)
else
  CAFFEINATE=()
fi

"$PYTHON" block_already_sent_gcc.py
(cd employers_international && "${CAFFEINATE[@]}" "$PYTHON" send_emails.py --no-prompt --no-verify "$@")
INTL_EXIT=$?

"$PYTHON" block_already_sent_gcc.py
(cd employers_sponsors && "${CAFFEINATE[@]}" "$PYTHON" send_h1b_emails.py --config mail_config_uk.json --no-prompt --no-verify \
  --created-since 2026-09-28 --skip-government "$@")
UK_EXIT=$?

echo ""
echo "Exit codes: international=$INTL_EXIT  uk=$UK_EXIT"
read -r -p "Press Enter to close this window..."
[ "$INTL_EXIT" -eq 0 ] && [ "$UK_EXIT" -eq 0 ]
