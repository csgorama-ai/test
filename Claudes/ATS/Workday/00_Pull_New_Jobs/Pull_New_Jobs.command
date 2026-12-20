#!/bin/bash
# Mac launcher: pull newly posted Workday jobs (applies to nothing). Make it clickable once: chmod +x Pull_New_Jobs.command
cd "$(dirname "$0")/../.." || exit 1
echo
echo "=== Pull new jobs: new companies (Brave search) + new postings at every known company ==="
echo "Project: $(pwd)"
echo "Nothing is applied. Afterwards run the pipeline to apply."
echo
read -r -p "Also search for NEW companies in Brave? This opens a browser window. [Y/N]: " SEARCH
if [[ "$SEARCH" =~ ^[Yy]$ ]]; then
  python3 Workday/00_Pull_New_Jobs/pull_new_jobs.py "$@"
else
  python3 Workday/00_Pull_New_Jobs/pull_new_jobs.py --no-search "$@"
fi
echo
read -r -p "Pull finished (exit $?). Press Enter to close."
