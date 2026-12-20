"""Offline check (no browser, no network): which colleges the comment suite will treat as already done
(from the campaign database) and which new college comes next.
Usage: COLLEGE_BROWSER=brave python3 check_next_colleges.py [handle ...]"""
import sqlite3
import sys

import college_config as c
import college_db as db
import college_utils as U

conn = sqlite3.connect(c.COMMENTS_DB)
colleges = U.load_colleges(c.COLLEGES_CSV)
done = [x for x in colleges if db.college_commented_recently(conn, x["handle"], c.COLLEGE_RECOMMENT_DAYS)]
nxt = [x for x in colleges if not db.college_commented_recently(conn, x["handle"], c.COLLEGE_RECOMMENT_DAYS)][:3]
print(f"recomment days: {c.COLLEGE_RECOMMENT_DAYS} | colleges treated as done: {len(done)} of {len(colleges)}")
print("next new colleges in order:", ", ".join(f"{x['college_name']} (@{x['handle']})" for x in nxt))
for h in sys.argv[1:]:
    print(f"@{h} skipped: {db.college_commented_recently(conn, h, c.COLLEGE_RECOMMENT_DAYS)}")
