#!/bin/zsh
# Double-click: back up the whole Seagate disk to github.com/csgorama-ai/test (public).
# Leaves out keys, passwords, credentials and browser profiles (/Volumes/Seagate/.gitignore); gitleaks checks first.
# Log: /Volumes/Seagate/Launchers/github_backup/logs/backup_<time>.log
cd "/Volumes/Seagate/Launchers/github_backup" || exit 1
/usr/bin/env python3 backup_seagate_to_github.py "$@"
