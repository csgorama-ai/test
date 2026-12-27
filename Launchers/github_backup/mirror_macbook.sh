#!/bin/zsh
# 2026-12-26 (user: "everything should be on GitHub"): copy what lives on the MacBook's own disk into the Seagate
# repository before the daily GitHub backup, so it is backed up too:
#   ~/Downloads/Claudes        -> /Volumes/Seagate/MacBook_disk/Downloads_Claudes   (projects, helper_scripts ...)
#   ~/Library/LaunchAgents     -> /Volumes/Seagate/MacBook_disk/LaunchAgents         (the launchd schedules)
# Left out here (and again by /Volumes/Seagate/.gitignore + the gitleaks scan): browser profiles / logged-in
# sessions, key / token / password / credential files, .env, virtual environments, caches, macOS ._ files, files
# over 95 MB, and names exFAT cannot store. It is a one-way mirror: files deleted on the MacBook are deleted here too.
DST=/Volumes/Seagate/MacBook_disk
[ -d /Volumes/Seagate ] || { echo "Seagate not mounted - mirror skipped"; exit 0; }
mkdir -p "$DST"
EXCL=(
  --exclude='*profile*/' --exclude='*Profile*/' --exclude='*user_data*/' --exclude='*_user_data/' --exclude='*_profile/'
  --exclude='keysai/' --exclude='nvidia_keys/' --exclude='keys/' --exclude='*key*.json' --exclude='*keys*.json'
  --exclude='*token*' --exclude='*chat_id*' --exclude='*credential*' --exclude='*Credential*' --exclude='*password*'
  --exclude='.env' --exclude='.env.*' --exclude='*.env' --exclude='email_config*.json' --exclude='email1001.json'
  --exclude='naukri_credentials.json' --exclude='*.pem' --exclude='*.p12' --exclude='cookies*.sqlite' --exclude='key4.db'
  --exclude='.venv/' --exclude='venv/' --exclude='__pycache__/' --exclude='node_modules/' --exclude='.cache/'
  --exclude='.git/' --exclude='.git_local_history/' --exclude='._*' --exclude='.DS_Store'
  --exclude='*\\*' --exclude='*:*' --exclude='*\"*' --exclude='*<*' --exclude='*>*' --exclude='*|*' --exclude='*\?*'
)
# Browser profiles are found by their CONTENT (any name, e.g. ".chrome_jainsandeep729"): a folder with
# "Local State" (Chromium user data), "Cookies" / "Login Data" (a Chromium profile) or prefs.js + cookies.sqlite
# (Firefox) is left out as a whole - the same test as cleanup_caches.py.
PROFILES=/tmp/mirror_profiles_exclude.txt
/Library/Frameworks/Python.framework/Versions/3.13/bin/python3 - "$HOME/Downloads/Claudes" "$PROFILES" <<'PY'
import os, sys
root, out = sys.argv[1], sys.argv[2]
found = []
for d, dirs, files in os.walk(root):
    f = set(files)
    if "Local State" in f or "Cookies" in f or "Login Data" in f or ("prefs.js" in f and ("cookies.sqlite" in f or "places.sqlite" in f)):
        rel = os.path.relpath(d, root)
        top = rel
        # exclude the user-data root (the parent that holds "Local State") when the hit is a profile inside it
        par = os.path.dirname(d)
        if os.path.isfile(os.path.join(par, "Local State")):
            top = os.path.relpath(par, root)
        found.append("/" + top.rstrip("/") + "/")
        dirs[:] = []
open(out, "w").write("\n".join(sorted(set(found))) + "\n")
print(f"{len(set(found))} browser profile folder(s) left out")
PY
EXCL+=( --exclude-from="$PROFILES" --exclude='.chrome*/' --exclude='*chrome_*/' --exclude='Cookies*' --exclude='Login Data*'
        --exclude='Web Data*' --exclude='Local State' --exclude='logins.json' --exclude='Trust Tokens*' )
# 2026-12-26 (user): the LinkedIn scraper project is big only because of its data - push ONLY its code
# (scripts, SQL, docs, small configs); data/, logs/, CSV / Excel / saved pages stay on the MacBook.
CODE_ONLY=/Jobs/CVL-ScraperLinkedIn_SendMails
EXCL+=( --filter="- $CODE_ONLY/data/" --filter="- $CODE_ONLY/logs/" --filter="- $CODE_ONLY/tmp/"
        --filter="+ $CODE_ONLY/**/" --filter="+ $CODE_ONLY/**.py" --filter="+ $CODE_ONLY/**.sh"
        --filter="+ $CODE_ONLY/**.bat" --filter="+ $CODE_ONLY/**.command" --filter="+ $CODE_ONLY/**.sql"
        --filter="+ $CODE_ONLY/**.md" --filter="+ $CODE_ONLY/**requirements*.txt" --filter="+ $CODE_ONLY/**.sample"
        --filter="- $CODE_ONLY/**" )
echo "$(date '+%H:%M:%S') mirror ~/Downloads/Claudes"
rsync -a -m --delete --delete-excluded --max-size=95m --modify-window=2 "${EXCL[@]}" \
  "$HOME/Downloads/Claudes/" "$DST/Downloads_Claudes/" 2>&1 | grep -v "Operation not permitted" | tail -5
echo "$(date '+%H:%M:%S') mirror ~/Library/LaunchAgents"
rsync -a --delete --modify-window=2 --exclude='._*' --exclude='.DS_Store' \
  "$HOME/Library/LaunchAgents/" "$DST/LaunchAgents/" 2>&1 | tail -3
find "$DST" -name '._*' -delete 2>/dev/null
echo "$(date '+%H:%M:%S') mirror done: $(du -sh "$DST" 2>/dev/null | cut -f1)"
exit 0
