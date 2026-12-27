#!/bin/zsh
# Investor-only scrape, all countries outside India (one at a time, human pace), then DeepSeek cleanup per country.
# Resume-safe: Ctrl+C stops; double-click again to continue. Progress: python3 run_countries.py --status
cd "$(dirname "$0")" || exit 1
mkdir -p logs
caffeinate -dims /Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u run_countries.py "$@" 2>&1 | tee -a "logs/all_countries_$(date +%Y%m%d_%H%M).log"
echo "Finished. This window closes in 2 minutes (or press Enter)."; read -r -t 120 _
