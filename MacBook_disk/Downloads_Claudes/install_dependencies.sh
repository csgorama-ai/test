#!/bin/bash
# Mac M1 dependency installer for Claudes college/company scrape + email projects.
# Scope: CRM, Jobs, Brevo, IASGovt (excludes social media / excluded folders)
# Creates/uses project venv at ROOT/.venv

set +e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${SCRIPT_DIR}"
PY_BASE="${PYTHON_BASE:-python3}"

echo "Claudes Mac dependency installer"
echo "Root: $ROOT"
echo

if ! command -v "$PY_BASE" >/dev/null 2>&1; then
  echo "ERROR: python3 not found. Install Python 3 (brew install python) and retry."
  exit 1
fi

if [ ! -d "$ROOT/.venv" ]; then
  echo "==> Creating venv at $ROOT/.venv"
  "$PY_BASE" -m venv "$ROOT/.venv" || exit 1
fi

# shellcheck disable=SC1091
source "$ROOT/.venv/bin/activate"
PYTHON=python

echo "==> Python: $($PYTHON --version) ($ROOT/.venv)"
"$PYTHON" -m pip install --upgrade pip setuptools wheel

install_req() {
  local label="$1"
  local dir="$2"
  local req="$3"
  if [ ! -f "$dir/$req" ]; then
    echo "WARN  Skipping $label -- missing $dir/$req"
    return 0
  fi
  echo
  echo "==> pip install: $label"
  (cd "$dir" && "$PYTHON" -m pip install -r "$req") || {
    echo "ERR  pip failed for $label"
    return 1
  }
  echo "OK   $label"
}

install_req "FacultyScraper" "$ROOT/CRM/Colleges/India/FacultyScraper" "requirements.txt"
install_req "StaffingUSA" "$ROOT/Jobs/StaffingUSA" "requirements.txt"
install_req "CVL-ScraperLinkedIn_SendMails" "$ROOT/Jobs/CVL-ScraperLinkedIn_SendMails" "requirements.txt"
install_req "IASGovt" "$ROOT/IASGovt" "requirements.txt"

if [ -f "$ROOT/requirements-mac-scrape.txt" ]; then
  echo
  echo "==> pip install: requirements-mac-scrape.txt"
  "$PYTHON" -m pip install -r "$ROOT/requirements-mac-scrape.txt"
else
  echo
  echo "==> pip install: shared scrape/email stack"
  "$PYTHON" -m pip install \
    "httpx>=0.27.0" \
    "urllib3>=2.0.0" \
    "requests>=2.31.0" \
    "beautifulsoup4>=4.12.0" \
    "playwright>=1.40.0" \
    "playwright-stealth>=1.0.6" \
    "selenium>=4.15.0" \
    "pandas>=2.0.0" \
    "openpyxl>=3.1.0" \
    "sib-api-v3-sdk>=7.6.0" \
    "email-validator>=2.0.0" \
    "ddgs>=9.0.0" \
    "Pillow>=10.0.0" \
    "PyMuPDF>=1.23.0" \
    "pytesseract>=0.3.10" \
    "googlesearch-python>=1.2.0" \
    "python-dotenv>=1.0.0"
fi

echo
echo "==> Installing Playwright browsers (chromium, firefox)"
# Prefer real user cache (avoid ephemeral sandbox paths)
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}"
"$PYTHON" -m playwright install chromium firefox

echo
echo "All dependency installs finished."
echo
echo "Activate before running scripts:"
echo "  source \"$ROOT/.venv/bin/activate\""
echo "Or run launchers directly (they auto-prefer .venv):"
echo "  bash \"$ROOT/00_MASTER_MAC_SCRAPE_LAUNCHER.sh\""
echo
if ! command -v tesseract >/dev/null 2>&1; then
  echo "NOTE: Optional OCR binary missing. If scrapers need it: brew install tesseract"
fi
