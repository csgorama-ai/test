#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --no-index --find-links=shared/wheels -r shared/requirements.txt || \
  python -m pip install -r shared/requirements.txt
python -m playwright install chromium
echo "Done. Activate with: source .venv/bin/activate"
echo "Then pair: python open_messages_ui.py"
echo "Test:     python rcs_sender_mumbai_colleges.py --test"
