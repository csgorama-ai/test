#!/bin/zsh
# Read Google pages saved in Survey/saved_searches, then apply LIVE on Breezy HR, Teamtailor and Zoho Recruit
# (title-filtered, captcha forms skipped, never twice). ntfy summary at the end.
ATS_DIR="/Volumes/Seagate/Claudes/ATS"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
export PYTHONDONTWRITEBYTECODE=1
cd "$ATS_DIR" || exit 1
LOG="$ATS_DIR/Survey/apply_from_saved_pages.log"
exec > >(tee -a "$LOG") 2>&1
echo "================ $(date '+%Y-%m-%d %H:%M') apply from saved pages"
caffeinate -dims -w $$ &
find Survey/saved_searches -maxdepth 1 -name '*_files' -type d -exec rm -rf {} + 2>/dev/null
python3 Survey/extract_saved_links.py
count() { [ -f "$1" ] && python3 -c "import json,sys;print(sum(json.loads(l).get('status')=='applied' for l in open(sys.argv[1])))" "$1" || echo 0; }
b0=$(count BreezyHR/data/apply_results.jsonl); t0=$(count Teamtailor/data/apply_results.jsonl); z0=$(count ZohoRecruit/data/apply_results.jsonl)
python3 -u BreezyHR/02_Apply_Jobs/apply_breezy_job.py --from-links --max 50 --live
python3 -u Teamtailor/02_Apply_Jobs/apply_teamtailor_job.py --from-links --max 50 --live
python3 -u ZohoRecruit/02_Apply_Jobs/apply_zoho_job.py --from-links --max 50 --live
b=$(( $(count BreezyHR/data/apply_results.jsonl) - b0 )); t=$(( $(count Teamtailor/data/apply_results.jsonl) - t0 )); z=$(( $(count ZohoRecruit/data/apply_results.jsonl) - z0 ))
msg="Applied this run - Breezy HR: $b | Teamtailor: $t | Zoho Recruit: $z. Log: Survey/apply_from_saved_pages.log"
echo "$msg"
python3 -c "import sys; sys.path.insert(0,'.'); from shared import common as C; C.notify('ATS guest-form applications', sys.argv[1], tags='briefcase')" "$msg"
