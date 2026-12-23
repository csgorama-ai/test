#!/bin/zsh
cd "$(dirname "$0")" || exit 1
/Library/Frameworks/Python.framework/Versions/3.13/bin/python3 send_posters.py --report
