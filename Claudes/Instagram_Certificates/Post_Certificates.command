#!/bin/zsh
# Double-click: posts the certificates in input/ on @internsafar2026 (max 10 per run, fresh Brave per post).
# Runs unattended; Telegram at the end with counts + ACTION lines. Log: logs/post_certificates_<time>.log
cd "/Volumes/Seagate/Claudes/Instagram_Certificates" || exit 1
/usr/bin/env python3 post_certificates.py "$@" 2>&1 | grep -v -i -e deprecat -e trace-deprecation
