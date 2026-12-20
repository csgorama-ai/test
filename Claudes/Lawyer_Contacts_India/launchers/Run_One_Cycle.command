#!/bin/zsh
# One cycle (50 new lawyers) - Lawyer_Contacts_India. Human pace; stops on any block. Output: data/lawyers.csv
cd "$(dirname "$0")/.." || exit 1
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin${PATH:+:$PATH}"
caffeinate -i python3 -u src/run_cycle.py "$@"
read -r -t 60 "?Finished. Press Enter to close..." _
