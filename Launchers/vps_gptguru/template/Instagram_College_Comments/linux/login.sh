#!/usr/bin/env bash
# One-time Instagram login for one account, by hand, in its own Firefox profile on the VPS.
#   bash login.sh placementhub     |     bash login.sh internsafar
# It opens Firefox on a virtual screen and shares that screen over VNC on 127.0.0.1:5900 only (not on the internet).
# On your computer:  ssh -L 5900:127.0.0.1:5900 <user>@<vps>   then open a VNC viewer on  localhost:5900
# Log in to Instagram, answer "Save login info" with Save, then come back here and press Enter.
# Sign-ins: at most 4 per site per hour (your network rule) - including failed tries.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; IG="$(dirname "$HERE")"; CLAUDES="$(dirname "$IG")"
set -a; . "$HERE/vps.env"; set +a
case "${1:-}" in
  placementhub) H="$IG_HANDLE_PLACEMENTHUB"; PORT="$IG_PORT_PLACEMENTHUB" ;;
  internsafar)  H="$IG_HANDLE_INTERNSAFAR";  PORT="$IG_PORT_INTERNSAFAR" ;;
  *) echo "usage: $0 placementhub|internsafar"; exit 2 ;;
esac
PROFILE="$IG/firefox_profiles/$H"
if pgrep -f "run_gptguru.sh" >/dev/null; then echo "A campaign run is active - try again when it is done."; exit 1; fi
pkill -f -- "-profile $PROFILE" 2>/dev/null || true
mkdir -p "$PROFILE"
"$CLAUDES/venv/bin/python" -c "import sys; sys.path.insert(0, '$CLAUDES/shared/scripts'); import ig_linux_firefox as f; f.write_user_js('$PROFILE', $PORT)"
DISP=:98
Xvfb $DISP -screen 0 1366x900x24 -nolisten tcp >/dev/null 2>&1 & XV=$!
sleep 2
x11vnc -display $DISP -localhost -rfbport 5900 -forever -shared -nopw -quiet >/dev/null 2>&1 & VNC=$!
trap 'pkill -f -- "-profile $PROFILE" 2>/dev/null; kill $VNC $XV 2>/dev/null' EXIT
FF="${FIREFOX_BIN:-$(command -v firefox-esr || command -v firefox)}"
DISPLAY=$DISP "$FF" -no-remote -profile "$PROFILE" "https://www.instagram.com/accounts/login/" >/dev/null 2>&1 &
echo
echo "Firefox is open for @$H (profile $PROFILE)."
echo "Connect:  ssh -L 5900:127.0.0.1:5900 $(whoami)@<this VPS>   then VNC viewer -> localhost:5900"
echo "Log in as @$H, click Save on 'Save your login info?', then press Enter here."
read -r _
sleep 3
if [ -f "$PROFILE/cookies.sqlite" ] && sqlite3 "file:$PROFILE/cookies.sqlite?immutable=1" \
     "select count(*) from moz_cookies where host like '%instagram.com' and name='sessionid'" 2>/dev/null | grep -qv '^0$'; then
  echo "OK - an Instagram session is saved in the profile. Check it with:  bash $HERE/check_login.sh ${1}"
else
  echo "No Instagram session cookie found yet. Firefox may not have written it - close Firefox normally (VNC: Ctrl+Q) and run this check again:"
  echo "   bash $HERE/check_login.sh ${1}"
fi
