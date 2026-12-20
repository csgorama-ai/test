#!/bin/zsh
# Probe the job-link samples now (never fills or submits), then report + ntfy. Re-runnable: each run adds rows.
ATS_DIR="/Volumes/Seagate/Claudes/ATS"; SURVEY="$ATS_DIR/Survey"
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
export PYTHONDONTWRITEBYTECODE=1
cd "$ATS_DIR" || exit 1
exec >> "$SURVEY/survey_run.log" 2>&1
STARTED="$(date '+%Y-%m-%d %H:%M')"
echo "================ $STARTED probing samples: ${*:-all}"
caffeinate -dims -w $$ &
python3 Survey/extract_saved_links.py           # any Google pages saved in the meantime
LIST=("$@"); [ ${#LIST} -eq 0 ] && LIST=(breezy teamtailor adp phenom zoho manatal ukg)
for ats in "${LIST[@]}"; do
  f="$SURVEY/links_$ats.txt"; [ -s "$f" ] || { echo "$ats: no links"; continue; }
  urls=("${(@f)$(grep . "$f" | head -20)}")
  echo "---- probing $ats: ${#urls} jobs"
  python3 Survey/probe_any.py "$ats" "${urls[@]}"
done
python3 Survey/captcha_summary.py --since "$STARTED" | tee "$SURVEY/survey_report.txt"
python3 - "$SURVEY/survey_report.txt" <<'PY'
import sys; sys.path.insert(0, ".")
from shared import common as C
rows = [l for l in open(sys.argv[1]).read().splitlines() if l and not l.startswith(("usable", "invisible"))]
C.notify("ATS captcha survey (samples) finished", "\n".join(rows)[:1500], tags="mag")
PY
echo "$(date '+%F %T') done"
