"""Print up to N links from links_<ats>.txt, spread across employers (round-robin), for probing.
    python Survey/pick_spread.py <ats> [N]"""
import re
import sys
from collections import OrderedDict
from pathlib import Path


def employer(u):
    m = re.match(r"https?://([^/]+)(/[^/?#]*)?", u)
    host, first = (m.group(1).lower(), (m.group(2) or "").lower()) if m else ("", "")
    if "careers-page.com" in host:
        sub = host.split(".")[0]
        return "manatal:" + (first.strip("/") if sub in ("www", "careers-page") else sub)
    if re.search(r"breezy\.hr|teamtailor\.com|zohorecruit", host):
        return host.split(".")[0]
    if re.search(r"ultipro\.com|adp\.com", host):
        return host + first.lower()
    return host


ats, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 20
links = [l.strip() for l in (Path(__file__).resolve().parent / f"links_{ats}.txt").read_text().splitlines() if l.strip()]
groups = OrderedDict()
for l in links:
    groups.setdefault(employer(l), []).append(l)
out = []
while len(out) < n and any(groups.values()):
    for k in list(groups):
        if groups[k] and len(out) < n:
            out.append(groups[k].pop(0))
print("\n".join(out))
