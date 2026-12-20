#!/bin/zsh
# Double-click: delete cache and temporary files in THIS folder only (browser caches, __pycache__, ._* / .DS_Store,
# old *.tmp). Never touches logins, databases, logs or code. Engine and rules: /Volumes/Seagate/Launchers/cleanup_caches.py
# Extra rules for this folder (optional): cleanup.json {"extra": ["glob"], "keep": ["glob"]}. Add --dry-run to only list.
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin"
python3 /Volumes/Seagate/Launchers/cleanup_caches.py --folder "$(cd "$(dirname "$0")" && pwd)" "$@"
