#!/bin/zsh
# Create Claudes-root links to shared/ so existing Python imports keep working.
set -euo pipefail
cd "$(dirname "$0")"

link_one() {
  local target="$1"
  local linkname="$2"
  if [[ -e "$linkname" || -L "$linkname" ]]; then
    echo "skip (exists): $linkname"
    return 0
  fi
  ln -s "shared/$target" "$linkname"
  echo "linked: $linkname -> shared/$target"
}

link_one "nvidia_keys" "nvidia_keys"
link_one "nvidia keys2" "nvidia keys2"
link_one "keysai" "keysai"
link_one "scripts" "scripts"
link_one "json" "json"
link_one "Brevo" "Brevo"

echo
echo "Done. Verify with: ls -la"
