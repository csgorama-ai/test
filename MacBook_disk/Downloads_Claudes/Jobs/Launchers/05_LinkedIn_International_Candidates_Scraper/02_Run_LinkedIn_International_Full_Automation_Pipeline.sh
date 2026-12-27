#!/bin/bash
# Auto-generated Mac launcher from 02_Run_LinkedIn_International_Full_Automation_Pipeline.bat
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
bash "run_full_pipeline.sh" "$@"
read -r -p "Press Enter to continue..." _

