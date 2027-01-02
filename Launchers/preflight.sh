#!/bin/zsh
# Shared start-up checks for scheduled jobs (user 2026-12-23).
#   1. Internet down at start -> WAIT for it (check every 30 s, up to PREFLIGHT_NET_WAIT_MIN, default 60 min).
#      Still down -> the schedule is SKIPPED for this time.
#   2. The job's own browser profile already open (leftover / overrun / hung run) -> CLOSED, then the job starts
#      (2027-01-01 user). SKIPPED only when it cannot be closed.
#      "In use" = a running process has the profile path on its command line, or the profile's Firefox / Chromium
#      lock file is held by a live process. Profiles that do not exist yet count as free.
# Use in a wrapper, after its log redirect:
#     source /Volumes/Seagate/Launchers/preflight.sh
#     preflight "Instagram college comments" "/path/to/firefox_profile" "$HOME/.../brave_profile" || exit 0
# preflight returns 1 when the run must be skipped; the reason is in the log (and on Telegram for a long outage).
# A skip is not a failure: wrappers exit 0 so no FAILED message is sent.

_pf_now() { date '+%H:%M:%S'; }

# 2026-12-24 (user): while a Google-search project runs on MOBILE DATA (Campus Script / LinkedIn Job Search, on demand,
# ~0.5 Mbps), no other job may use the connection. The on-demand launcher writes its PID into this flag file.
MOBILE_FLAG="/Volumes/Seagate/Launchers/MOBILE_DATA_RUN.flag"
pf_mobile_run_active() {   # prints what is running and returns 0 while a mobile-data run is going
  [ -f "$MOBILE_FLAG" ] || return 1
  local pid="$(head -1 "$MOBILE_FLAG" 2>/dev/null)"
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then sed -n 2p "$MOBILE_FLAG"; return 0; fi
  rm -f "$MOBILE_FLAG"; return 1               # stale flag (the run ended without cleaning up)
}

pf_tg() {   # short status line on Telegram (shared helper, no token here); never fails the wrapper
  /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 - "$1" "$2" <<'PY' >/dev/null 2>&1 || true
import sys; sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
from ntfy_gate import _telegram
_telegram(sys.argv[1], sys.argv[2])
PY
}

pf_internet_ok() {
  local h
  for h in https://www.google.com https://1.1.1.1 https://api.telegram.org; do
    /usr/bin/curl -s -o /dev/null -m 8 -I "$h" && return 0
  done
  return 1
}

pf_wait_internet() {   # $1 = label
  local max_min="${PREFLIGHT_NET_WAIT_MIN:-60}" start=$(date +%s) said=0
  while ! pf_internet_ok; do
    if [ "$said" -eq 0 ]; then echo "$(_pf_now) [preflight] $1: internet is down - waiting for it (up to $max_min min)"; said=1; fi
    if [ $(( $(date +%s) - start )) -ge $(( max_min * 60 )) ]; then
      echo "$(_pf_now) [preflight] SKIPPED $1: no internet for $max_min min"
      pf_tg "$1: SKIPPED" "No internet for $max_min min at the start, so this run did not start. The next scheduled run tries again."
      return 1
    fi
    sleep 30
  done
  [ "$said" -eq 1 ] && echo "$(_pf_now) [preflight] internet is back after $(( ($(date +%s) - start) / 60 )) min - starting $1"
  return 0
}

pf_profile_user() {   # $1 = profile dir. Prints "pid command" of the process using it; returns 0 if in use.
  local dir="${1%/}" pid cmd lockf
  [ -d "$dir" ] || return 1
  # a) a running process has this profile on its command line (Chrome/Edge/Brave --user-data-dir=, Firefox -profile)
  for pid in $(pgrep -f -- "$dir" 2>/dev/null); do
    [ "$pid" -eq $$ ] && continue
    cmd="$(ps -o command= -p "$pid" 2>/dev/null)"
    case "$cmd" in *preflight*|*pgrep*|"") continue ;; esac
    echo "$pid ${cmd[1,120]}"; return 0
  done
  # b) Firefox profile lock held (Selenium may run a copy of the profile, so the path is not always on a command line)
  for lockf in "$dir/.parentlock" "$dir/parent.lock"; do
    [ -e "$lockf" ] || continue
    pid="$(/usr/sbin/lsof -t -- "$lockf" 2>/dev/null | head -1)"
    [ -n "$pid" ] && { echo "$pid $(ps -o command= -p "$pid" 2>/dev/null | cut -c1-120)"; return 0; }
  done
  # c) Chromium profile lock (symlink "host-pid") pointing at a live process
  if [ -L "$dir/SingletonLock" ]; then
    pid="$(readlink "$dir/SingletonLock" | sed 's/.*-//')"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      echo "$pid $(ps -o command= -p "$pid" 2>/dev/null | cut -c1-120)"; return 0
    fi
  fi
  return 1
}

# 2027-01-01 (user): every project has its OWN browser profile, so a browser that already holds the job's profile
# when the job starts is a leftover, an overrun or a hung run - it is CLOSED and the job starts with a fresh browser.
# Closed: every process with the profile path on its command line (the browser, its helpers, a wrapper) and the
# browser driver on the profile's Marionette port (Firefox) or remote-debugging port (Chromium).
# The job is SKIPPED only when the browser cannot be closed. Returns 0 when the profile is free.
pf_close_profile() {   # $1 = profile dir
  local dir="${1%/}" p port who
  who="$(pf_profile_user "$dir")" || return 0
  port=""
  [ -f "$dir/user.js" ] && port="$(sed -n 's/.*"marionette.port", *\([0-9]*\).*/\1/p' "$dir/user.js" | tail -1)"
  [ -z "$port" ] && port="$(ps -o command= -p "${who%% *}" 2>/dev/null | sed -n 's/.*--remote-debugging-port=\([0-9]*\).*/\1/p')"
  echo "$(_pf_now) [preflight] profile ${dir:h:t}/${dir:t} is open (pid ${who[1,110]}) - closing it (leftover / overrun / hung run)"
  for p in $(pgrep -f -- "$dir" 2>/dev/null); do
    [ "$p" -eq $$ ] && continue
    case "$(ps -o command= -p "$p" 2>/dev/null)" in *preflight*|*pgrep*|"") continue ;; esac
    kill -TERM "$p" 2>/dev/null
  done
  for p in $(seq 1 20); do pf_profile_user "$dir" >/dev/null || break; sleep 1; done
  if who="$(pf_profile_user "$dir")"; then                    # still open after 20 s: force it
    kill -KILL "${who%% *}" 2>/dev/null
    pkill -KILL -f -- "$dir" 2>/dev/null
    sleep 3
  fi
  if [ -n "$port" ]; then
    pkill -TERM -f "(geckodriver|chromedriver|msedgedriver).*(--marionette-port |--port=|debuggerAddress.*:)$port( |$)" 2>/dev/null
  fi
  # a Firefox killed hard leaves its lock files; they only count when a live process holds them
  if who="$(pf_profile_user "$dir")"; then
    echo "$(_pf_now) [preflight] could NOT close the browser on ${dir:t} (pid ${who%% *})"
    return 1
  fi
  echo "$(_pf_now) [preflight] closed - ${dir:t} is free, the job starts with a fresh browser"
  return 0
}

# 2026-12-26 (user): browser drivers (geckodriver / chromedriver / msedgedriver) left behind by finished scripts are
# stopped at the start of every scheduled job. A leftover has launchd (pid 1) as its parent: the script that started it
# has ended. A driver of a running script has that script as its parent and is never touched.
pf_reap_orphan_drivers() {
  local pid n=0
  for pid in $(pgrep -f '(geckodriver|chromedriver|msedgedriver)( |$)'); do
    [ "$(ps -o ppid= -p "$pid" 2>/dev/null | tr -d ' ')" = "1" ] || continue
    kill -TERM "$pid" 2>/dev/null && n=$((n + 1))
  done
  [ "$n" -gt 0 ] && echo "$(_pf_now) [preflight] stopped $n leftover browser driver(s) of finished runs"
  return 0
}

preflight() {   # $1 = label, $2... = browser profile dirs this job uses (none = API-only job)
  local label="$1" p who; shift
  pf_reap_orphan_drivers
  local mobile
  if [ "${MOBILE_RUN_SELF:-0}" != 1 ] && mobile="$(pf_mobile_run_active)"; then   # the on-demand run itself does not skip
    echo "$(_pf_now) [preflight] SKIPPED $label: ${mobile:-a Google-search run} is running on mobile data (no other job then)"
    return 1
  fi
  pf_wait_internet "$label" || return 1
  # 2026-12-25 (user): WhatsApp must have no conflict. A browser job does not start while a WhatsApp message is being
  # sent (a new browser window takes the focus and WhatsApp drops typed keys / loses its Edge). Wait up to 45 min
  # (a WhatsApp run stops itself after 40 min), then go ahead.
  if [ "$#" -gt 0 ] && [[ "$label" != WhatsApp* ]] && pgrep -f 'send_posters.py' >/dev/null; then
    local wa_t0=$(date +%s)
    echo "$(_pf_now) [preflight] $label: a WhatsApp send is running - waiting until it is done (up to 45 min)"
    while pgrep -f 'send_posters.py' >/dev/null && [ $(( $(date +%s) - wa_t0 )) -lt 2700 ]; do sleep 30; done
    sleep 60   # let WhatsApp's Edge close first
    echo "$(_pf_now) [preflight] WhatsApp wait over after $(( ($(date +%s) - wa_t0) / 60 )) min - starting $label"
  fi
  for p in "$@"; do
    [ -z "$p" ] && continue
    pf_close_profile "$p"                                     # 2027-01-01 user: close it, then start fresh
    if who="$(pf_profile_user "$p")"; then
      echo "$(_pf_now) [preflight] SKIPPED $label: its browser profile could not be closed - $p (pid ${who})"
      pf_tg "$label: SKIPPED" "Its browser (${p:h:t}/${p:t}, pid ${who%% *}) was open and could not be closed, so this run did not start. The next scheduled run tries again."
      return 1
    fi
  done
  echo "$(_pf_now) [preflight] OK: internet up, ${#} browser profile(s) free"
  return 0
}
