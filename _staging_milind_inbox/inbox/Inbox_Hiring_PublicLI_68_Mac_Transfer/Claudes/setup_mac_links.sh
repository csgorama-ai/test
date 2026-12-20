#!/bin/zsh
# Create Claudes-root links to shared/ so existing Python imports keep working.
set -euo pipefail
cd "$(dirname "$0")"
CLAUDES_DIR="$(pwd)"
export CLAUDES_DIR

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
link_one "Job_Application_FAQs" "Job_Application_FAQs"
link_one "Brevo" "Brevo"
link_one "_archived_hiring_emailers" "_archived_hiring_emailers"
link_one "LinkedIn_JobsAutomation" "LinkedIn_JobsAutomation"
link_one "ntfy_notifier.py" "ntfy_notifier.py"

# Rewrite absolute Windows Claudes paths inside shared configs to this unzip location.
python3 - <<'PY'
from pathlib import Path
import os
root = Path(os.environ.get("CLAUDES_DIR") or Path.cwd()).resolve()
replacements = [
    ("E:\\\\Claudes", str(root)),
    ("E:/Claudes", str(root)),
    ("E:\\Claudes", str(root)),
]
targets = list((root / "shared").rglob("*.json"))
targets += list((root / "shared").rglob("*.py"))
# also project-local browser config
targets += list((root / "LinkedIn_Inbox_Hiring_Emailer_PublicLI_68").rglob("*.json"))
n = 0
for path in targets:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except Exception:
        continue
    orig = text
    for a, b in replacements:
        text = text.replace(a, b)
    if text != orig:
        path.write_text(text, encoding="utf-8")
        n += 1
        print(f"patched paths: {path.relative_to(root)}")
print(f"Done. Patched {n} file(s). Claudes dir = {root}")
PY

echo
echo "Done. Verify with: ls -la"
