#!/bin/zsh
# Karwaan Jaipur special campaign (12 Dec 2026): 30 comments on Jaipur colleges from jain35 (Firefox), PlacementHub sponsor.
# Own campaign folder campaigns/karwaan_jaipur_20261212; the regular campaign is not touched.
# If a run ends early (e.g. a stale-element error), it is restarted for the remaining comments (at most 4 restarts).
# Colleges already commented are skipped by the campaign's own DB, so nothing is posted twice.
cd "$(dirname "$0")/../src" || exit 1
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
CAMP=../campaigns/karwaan_jaipur_20261212
TARGET=30
for attempt in 1 2 3 4 5; do
  done_n=$(sqlite3 "$CAMP/data/college_comments.db" "select count(*) from college_comments" 2>/dev/null || echo 0)
  left=$((TARGET - done_n))
  [ "$left" -le 0 ] && { echo "Target of $TARGET comments reached."; break; }
  python3 - "$CAMP/campaign.json" "$left" <<'PY'
import json, sys
p, n = sys.argv[1], int(sys.argv[2])
d = json.load(open(p, encoding="utf-8")); d["comments_per_run"] = n; d["comments_per_run_max"] = max(n, 30)
json.dump(d, open(p, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
PY
  echo "$(date '+%H:%M:%S') run $attempt: $done_n posted, $left to go"
  caffeinate -dims python3 -u -X utf8 college_suite_karwaan.py
  echo "$(date '+%H:%M:%S') run $attempt ended (exit $?)"
  sleep 60
done
done_n=$(sqlite3 "$CAMP/data/college_comments.db" "select count(*) from college_comments" 2>/dev/null || echo 0)
echo "Karwaan campaign finished: $done_n comments posted"
