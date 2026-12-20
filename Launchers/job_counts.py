"""Counts for the job-application Telegram (user 2026-12-18: ONLY "N submitted, M failed", no names / details).
    python3 job_counts.py <since YYYY-MM-DDTHH:MM:SS> <apply_results.jsonl> [more files...]
prints "<submitted> <failed>" for the LIVE results finished at or after <since>.
submitted = status applied. failed = failed, needs_review, stuck, unconfirmed, error (skipped = deliberate, not counted).
"""
import json
import sys

FAILED = {"failed", "needs_review", "stuck", "unconfirmed", "error", "crashed"}
since, files = sys.argv[1], sys.argv[2:]
ok = bad = 0
for f in files:
    try:
        lines = open(f, encoding="utf-8").read().splitlines()
    except OSError:
        continue
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if str(r.get("live", True)).lower() == "false" or str(r.get("finished", "")) < since:
            continue
        st = str(r.get("status", "")).lower()
        ok += st == "applied"
        bad += st in FAILED
print(ok, bad)
