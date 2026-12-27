#!/bin/bash
# Auto-generated Mac launcher from pushgit.bat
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


cd "/Users/sandeepjain/Downloads/Claudes/CVL"

echo "========================="
echo "Git Status"
echo "========================="
# BAT: git status

echo
read -r -p ""Enter commit message: "" msg

# BAT: git add .

# BAT: git commit -m "${msg}"

# BAT: git push origin main

echo
echo "========================="
echo "Push Complete"
echo "========================="

read -r -p "Press Enter to continue..." _

