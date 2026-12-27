#!/bin/bash
# Auto-generated Mac launcher from _env.bat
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

# Shared setup: cd to project root, ensure folders exist.
cd "$SCRIPT_DIR/.."
mkdir -p "data"
mkdir -p "logs"
mkdir -p "output"
mkdir -p "debug"
mkdir -p "tools"

