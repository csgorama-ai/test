#!/bin/bash
# Auto-generated Mac launcher from 01_Run_LinkedIn_International_Interactive_Menu.bat
set +e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_NAME="$(basename "$0" .sh)"
ROOT="/Users/sandeepjain/Downloads/Claudes"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/bin/python" ]; then
    PYTHON="$ROOT/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi
TMPDIR="${TMPDIR:-/tmp}"

cd "%~dp0../../CVL-ScraperLinkedIn_SendMails"
bash "CVL_Menu.sh" "$@"
read -r -p "Press Enter to continue..." _

