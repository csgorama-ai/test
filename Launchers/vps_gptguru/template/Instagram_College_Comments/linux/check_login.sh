#!/usr/bin/env bash
# Opens one account's Firefox profile (virtual screen), checks Instagram shows that account, closes it.
# Never likes or comments. One page load. Usage: bash check_login.sh placementhub|internsafar
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; IG="$(dirname "$HERE")"; CLAUDES="$(dirname "$IG")"
set -a; . "$HERE/vps.env"; set +a
case "${1:-}" in
  placementhub) export COLLEGE_BROWSER=brave; H="$IG_HANDLE_PLACEMENTHUB" ;;
  internsafar)  export COLLEGE_BROWSER=edge;  H="$IG_HANDLE_INTERNSAFAR" ;;
  *) echo "usage: $0 placementhub|internsafar"; exit 2 ;;
esac
export COLLEGE_LOG_PREFIX="check_login_$1"
if [ -z "${DISPLAY:-}" ] && [ "${IG_HEADLESS:-0}" != 1 ]; then
  Xvfb :99 -screen 0 1366x900x24 -nolisten tcp >/dev/null 2>&1 & XV=$!; export DISPLAY=:99; sleep 2
  trap 'kill $XV 2>/dev/null' EXIT
fi
cd "$IG/src"
"$CLAUDES/venv/bin/python" -u - "$H" <<'PY'
import sys, time
import college_config as c
from college_utils import connect_to_browser, is_instagram_logged_in, get_logged_in_username, close_browser
want = sys.argv[1].lower()
d = connect_to_browser()
if not d:
    print("FAILED: Firefox did not start / attach"); sys.exit(1)
try:
    d.get("https://www.instagram.com/"); time.sleep(10)
    me = get_logged_in_username(d)
    ok = is_instagram_logged_in(d) and me == want
    print(("OK" if ok else "NOT OK") + f": logged in = {is_instagram_logged_in(d)}, account shown = @{me or '?'}, expected @{want}")
    sys.exit(0 if ok else 1)
finally:
    close_browser(d)
PY
