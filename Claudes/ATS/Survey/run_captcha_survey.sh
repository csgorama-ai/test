#!/bin/zsh
# One-off captcha survey for 7 ATS. Collect job links (saved Google pages first, then Brave at a slow pace),
# probe up to 20 jobs per ATS (opens the job, clicks Apply, records captcha / login / form - NEVER fills or
# submits), then report % of jobs and % of employers with captcha. Result -> ntfy + Survey/survey_report.txt
#   zsh Survey/run_captcha_survey.sh [start_HH:MM]
ATS_DIR="/Volumes/Seagate/Claudes/ATS"
SURVEY="$ATS_DIR/Survey"
LIST=(phenom zoho ukg adp breezy teamtailor manatal)
PER_ATS=20
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
export PYTHONDONTWRITEBYTECODE=1
cd "$ATS_DIR" || exit 1
LOG="$SURVEY/survey_run.log"
exec >> "$LOG" 2>&1

if [ -n "$1" ]; then   # wait until the start time (lets Brave Search cool down after a captcha)
  now=$(date +%s); start=$(date -j -f "%Y-%m-%d %H:%M" "$(date +%Y-%m-%d) $1" +%s)
  [ "$start" -lt "$now" ] && start=$((start + 86400))
  echo "$(date '+%F %T') waiting until $1 ..."; sleep $((start - now))
fi
STARTED="$(date '+%Y-%m-%d %H:%M')"
echo "================ $STARTED captcha survey: ${LIST[*]}"
caffeinate -dims -w $$ &

# 1. links from Google pages saved by Sandeep (no browsing)
python3 Survey/extract_saved_links.py

# 2. Brave, slow pace, only for ATS that still have fewer than PER_ATS links; stop at the first Brave captcha
for ats in "${LIST[@]}"; do
  have=$( [ -f "$SURVEY/links_$ats.txt" ] && grep -c . "$SURVEY/links_$ats.txt" || echo 0 )
  [ "$have" -ge "$PER_ATS" ] && { echo "$ats: $have links already"; continue; }
  out=$(python3 Survey/brave_collect.py "$ats" --titles 3 2>&1); echo "$out"
  if echo "$out" | grep -q "CAPTCHA on Brave"; then echo "Brave captcha - no more searching tonight"; break; fi
  sleep $((45 + RANDOM % 76))
done

# 3. probe (never submits)
for ats in "${LIST[@]}"; do
  f="$SURVEY/links_$ats.txt"
  [ -s "$f" ] || { echo "$ats: no links, not probed"; continue; }
  urls=("${(@f)$(grep . "$f" | head -$PER_ATS)}")
  echo "---- probing $ats: ${#urls} jobs"
  python3 Survey/probe_any.py "$ats" "${urls[@]}"
done

# 4. report
python3 Survey/captcha_summary.py --since "$STARTED" | tee "$SURVEY/survey_report.txt"
python3 - "$SURVEY/survey_report.txt" <<'PY'
import sys
sys.path.insert(0, ".")
from shared import common as C
rows = [l for l in open(sys.argv[1]).read().splitlines() if l and not l.startswith(("ATS ", "usable", "invisible"))]
C.notify("ATS captcha survey finished", "\n".join(rows)[:1500] or "no jobs probed (no links found)", tags="mag")
PY
echo "$(date '+%F %T') survey done"
