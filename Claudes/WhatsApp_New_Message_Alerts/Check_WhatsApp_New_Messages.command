#!/bin/zsh
# Double-click: check WhatsApp (Mac app) for new messages in unarchived chats; email them, or ntfy
# "no new messages" once per 4-hour quiet period. Reads WhatsApp read-only; never changes it.
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE" || exit 1
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
python3 -u whatsapp_new_message_alert.py "$@"
EXITCODE=$?
[ ! -t 0 ] && exit "$EXITCODE"   # scheduled run: no window to keep open
echo ""
read -r -t 60 "?Finished (exit $EXITCODE). Press Enter to close..." _
exit "$EXITCODE"
