#!/bin/zsh
# Sends the GPT Guru text message (text only, no poster) to real college contacts.
# Change ONLY these two numbers; never edit send_posters.py for this.
RECIPIENTS=1     # how many new recipients in this run
DAY_LIMIT=10     # safety cap of real messages per day
# Input: normally the Campus project output (csv/campus_contacts_clean.csv, the default).
# Test override for today only: a different file. Leave empty for the regular run.
TEST_CSV=""

cd "$(dirname "$0")" || exit 1
PY=/Library/Frameworks/Python.framework/Versions/3.13/bin/python3
if pgrep -f send_posters.py >/dev/null; then echo "Another sender is running. Stop."; exit 1; fi
mkdir -p logs
CSV_ARGS=()
[ -n "$TEST_CSV" ] && CSV_ARGS=(--csv "$TEST_CSV")
$PY -u send_posters.py --real "$RECIPIENTS" --day-limit "$DAY_LIMIT" "${CSV_ARGS[@]}" 2>&1 | tee -a "logs/launcher_$(date +%Y%m%d).log"
echo; echo "--- Who we have sent to so far ---"
$PY send_posters.py --report
