"""Captcha share per ATS from Survey/results.jsonl: % of jobs and % of employers.
    python Survey/captcha_summary.py [--since 2026-12-08]
Groups: visible captcha | guest form + invisible captcha (may block at Submit) | clean guest form |
login/account needed | no apply button / unclear / error (not counted in the percentages).
An employer counts as 'captcha' if any of its jobs showed one, 'invisible' if any loaded an invisible captcha.
"""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--since", default="")
a = ap.parse_args()
rows = []
for line in (Path(__file__).resolve().parent / "results.jsonl").read_text(encoding="utf-8").splitlines():
    r = json.loads(line)
    if a.since and (r.get("at") or "") < a.since:
        continue
    rows.append(r)


def reclassify(r):
    """Recompute the verdict from the raw fields (fixes rows written by the 2026-12-08 21:0x probe bug)."""
    if "invisible_captcha" not in r or str(r.get("result", "")).startswith("error"):
        return r.get("result", "")
    if r.get("captcha") or r.get("job_captcha"):
        res = "CAPTCHA"
    elif not r.get("clicked") and (r.get("n_fields") or 0) >= 3 and r.get("resume_field"):
        res = "guest form ok"
    elif not r.get("clicked"):
        res = "no apply button"
    elif r.get("login_wall"):
        res = "login/account"
    elif (r.get("n_fields") or 0) >= 3:
        res = "guest form ok"
    else:
        res = "unclear"
    if res == "guest form ok" and r.get("invisible_captcha"):
        res = "guest form + invisible captcha"
    return res


def group(r):
    res = reclassify(r)
    if res == "CAPTCHA":
        return "visible"
    if res == "guest form + invisible captcha":
        return "invisible"
    if res == "guest form ok":
        return "clean"
    if res == "login/account":
        return "login"
    return "other"


def emp(r):
    if r.get("employer"):
        return r["employer"]
    m = re.match(r"https?://([^/]+)", r.get("url", ""))
    return m.group(1) if m else "?"


by_ats = defaultdict(list)
for r in rows:
    by_ats[r["ats"]].append(r)
print(f"{'ATS':12s} {'jobs':>5s} {'usable':>6s} | {'visible':>8s} {'invisible':>9s} {'clean':>6s} {'login':>6s} | "
      f"{'employers':>9s}: {'visible':>8s} {'invisible':>9s} {'clean':>6s}")
for ats, rs in sorted(by_ats.items()):
    g = [group(r) for r in rs]
    usable = [x for x in g if x != "other"]
    pct = lambda k: f"{100 * usable.count(k) / len(usable):5.0f}%" if usable else "    -"
    emps = defaultdict(set)
    for r, x in zip(rs, g):
        if x != "other":
            emps[emp(r)].add(x)
    worst = {e: ("visible" if "visible" in s else "invisible" if "invisible" in s else "login" if s == {"login"} else "clean")
             for e, s in emps.items()}
    ne = len(worst)
    epct = lambda k: f"{100 * list(worst.values()).count(k) / ne:5.0f}%" if ne else "    -"
    print(f"{ats:12s} {len(rs):5d} {len(usable):6d} | {pct('visible'):>8s} {pct('invisible'):>9s} {pct('clean'):>6s} {pct('login'):>6s} | "
          f"{ne:9d}: {epct('visible'):>8s} {epct('invisible'):>9s} {epct('clean'):>6s}")
print("\nusable = jobs where the apply step was reached (no apply button / errors excluded).")
print("invisible = form had no visible captcha but loaded an invisible one: only a live Submit shows whether it blocks.")
