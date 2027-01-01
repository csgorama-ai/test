#!/usr/bin/env bash
# One-time VPS setup (Debian 12 / Ubuntu 22.04+): system packages, Firefox (not Snap), geckodriver, Python venv.
# Run from anywhere:  bash Claudes/Instagram_College_Comments/linux/setup.sh
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; IG="$(dirname "$HERE")"; CLAUDES="$(dirname "$IG")"
[ "$(basename "$CLAUDES")" = "Claudes" ] || { echo "The top folder must be named 'Claudes' (the code looks for it)."; exit 1; }
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"

echo "== system packages"
$SUDO apt-get update -y
$SUDO apt-get install -y python3 python3-venv python3-pip xvfb x11vnc sqlite3 curl wget tar bzip2 procps util-linux coreutils \
  fonts-noto-color-emoji fonts-dejavu-core libgtk-3-0 libdbus-glib-1-2 libasound2 2>/dev/null \
  || $SUDO apt-get install -y python3 python3-venv python3-pip xvfb x11vnc sqlite3 curl wget tar bzip2 procps util-linux coreutils \
       fonts-noto-color-emoji fonts-dejavu-core libgtk-3-0 libdbus-glib-1-2 libasound2t64

echo "== Firefox"
. /etc/os-release
if command -v firefox-esr >/dev/null || { command -v firefox >/dev/null && ! readlink -f "$(command -v firefox)" | grep -q snap; }; then
  echo "Firefox already installed: $(firefox-esr --version 2>/dev/null || firefox --version)"
elif [ "$ID" = "debian" ]; then
  $SUDO apt-get install -y firefox-esr
else
  # Ubuntu ships Firefox as a Snap, which breaks '-profile' + Marionette. Use Mozilla's own apt repository.
  $SUDO snap remove firefox 2>/dev/null || true
  $SUDO install -d -m 0755 /etc/apt/keyrings
  wget -q https://packages.mozilla.org/apt/repo-signing-key.gpg -O- | $SUDO tee /etc/apt/keyrings/packages.mozilla.org.asc >/dev/null
  echo "deb [signed-by=/etc/apt/keyrings/packages.mozilla.org.asc] https://packages.mozilla.org/apt mozilla main" \
    | $SUDO tee /etc/apt/sources.list.d/mozilla.list >/dev/null
  printf 'Package: *\nPin: origin packages.mozilla.org\nPin-Priority: 1000\n' | $SUDO tee /etc/apt/preferences.d/mozilla >/dev/null
  $SUDO apt-get update -y && $SUDO apt-get install -y firefox
fi

echo "== geckodriver"
if ! command -v geckodriver >/dev/null; then
  arch="$(uname -m)"; case "$arch" in x86_64) ga=linux64;; aarch64|arm64) ga=linux-aarch64;; *) echo "unknown CPU $arch"; exit 1;; esac
  ver="$(curl -fsSL https://api.github.com/repos/mozilla/geckodriver/releases/latest | grep -m1 '"tag_name"' | cut -d'"' -f4)"
  curl -fsSL "https://github.com/mozilla/geckodriver/releases/download/$ver/geckodriver-$ver-$ga.tar.gz" | $SUDO tar -xz -C /usr/local/bin
  $SUDO chmod 755 /usr/local/bin/geckodriver
fi
geckodriver --version | head -1

echo "== Python venv ($CLAUDES/venv)"
python3 -m venv "$CLAUDES/venv"
"$CLAUDES/venv/bin/pip" install -q --upgrade pip
"$CLAUDES/venv/bin/pip" install -q -r "$HERE/requirements.txt"

echo "== folders, links, permissions"
cd "$CLAUDES"
# The code looks for these names next to the project; they all point into shared/ (same layout as the Mac).
for l in scripts keysai nvidia_keys ntfy_notifier.py; do
  [ -L "$l" ] || ln -s "shared/$l" "$l"
done
mkdir -p "$IG/firefox_profiles" "$IG/logs_and_reports/linux" "$IG/campaigns/gpt_guru_2027/logs_and_reports"
chmod 700 shared/secrets shared/keysai shared/nvidia_keys "shared/nvidia keys2" "$IG/firefox_profiles"
chmod 600 shared/secrets/* shared/keysai/* shared/nvidia_keys/* "shared/nvidia keys2"/*
chmod +x "$HERE"/*.sh

echo "== check: Python imports and the campaign database"
cd "$IG/src"
set -a; . "$HERE/vps.env"; set +a
"$CLAUDES/venv/bin/python" -c "import college_config as c, college_utils, college_prompts; print('lane', c.BROWSER_NAME, 'profile', c.BROWSER_PROFILE_DIR, 'port', c.BROWSER_DEBUG_PORT, 'firefox', c.USE_FIREFOX)"
"$CLAUDES/venv/bin/python" -c "import sqlite3; c=sqlite3.connect('../campaigns/gpt_guru_2027/data/college_comments.db'); print('comments already posted:', c.execute('select count(*) from college_comments').fetchone()[0])"
echo
"$CLAUDES/venv/bin/python" "$CLAUDES/shared/ntfy_notifier.py" "VPS setup done" "Test email from the GPT Guru VPS setup." \
  || echo "Email not sent yet: fill in $CLAUDES/shared/secrets/email_config.json (README step 3), then: $CLAUDES/venv/bin/python $CLAUDES/shared/ntfy_notifier.py"
echo "Setup done. Next: the one-time login for each account (README step 5):"
echo "   bash $HERE/login.sh placementhub     and     bash $HERE/login.sh internsafar"
