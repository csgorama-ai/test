#!/bin/bash
# Source from any .command / shell script:
#   source "/Users/sandeepjain/Downloads/Claudes/ntfy/run_helpers.sh"
#   run_notified "Campaign 4 send" -- python3 send_emails.py --limit 10000 ...
#
# Sends ntfy start + finish (with exit code). Uses caffeinate on macOS when available.

_NTFY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_NTFY_PY="${_NTFY_DIR}/ntfy_notify.py"

_ntfy_python() {
  if [ -x "/Users/sandeepjain/Downloads/Claudes/.venv/bin/python" ]; then
    echo "/Users/sandeepjain/Downloads/Claudes/.venv/bin/python"
  else
    echo "python3"
  fi
}

ntfy_ping() {
  local title="$1"
  local message="${2:-}"
  local tags="${3:-}"
  local priority="${4:-default}"
  "$(_ntfy_python)" "$_NTFY_PY" --title "$title" --message "$message" --tags "$tags" --priority "$priority" >/dev/null 2>&1 || true
}

run_notified() {
  # run_notified "Label" -- cmd args...
  local label="$1"
  shift
  if [ "${1:-}" = "--" ]; then
    shift
  fi
  if [ "$#" -eq 0 ]; then
    echo "run_notified: missing command" >&2
    return 2
  fi

  local caff=()
  if command -v caffeinate >/dev/null 2>&1; then
    caff=(caffeinate -dims)
  fi

  ntfy_ping "Started: ${label}" "Running on MacBook." "hourglass_flowing_sand" "default"
  echo "[ntfy] started: ${label}"

  # Inner Python notifiers (e.g. send_emails) skip start/finish when this is set.
  export NTFY_OUTER_WRAP=1
  "${caff[@]}" "$@"
  local rc=$?
  unset NTFY_OUTER_WRAP

  if [ "$rc" -eq 0 ]; then
    ntfy_ping "Finished: ${label}" "Exit code 0" "white_check_mark" "default"
  else
    ntfy_ping "Failed: ${label}" "Exit code ${rc}" "x" "high"
  fi
  echo "[ntfy] finished: ${label} (exit ${rc})"
  return "$rc"
}
