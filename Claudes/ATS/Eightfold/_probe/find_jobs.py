"""Eightfold career sites: query the public jobs API per tenant for India program/project roles."""
import json, re, sys, urllib.parse, urllib.request, urllib.error
from pathlib import Path

OUT = Path(__file__).resolve().parent
TENANTS = [("nutanix", "nutanix.com"), ("paypal", "paypal.com"), ("micron", "micron.com"), ("aexp", "aexp.com"),
           ("vodafone", "vodafone.com"), ("bayer", "bayer.com"), ("hp", "hp.com"), ("qualcomm", "qualcomm.com"),
           ("amd", "amd.com"), ("thermofisher", "thermofisher.com"), ("chevron", "chevron.com"), ("bny", "bny.com"),
           ("morganstanley", "morganstanley.com"), ("dexcom", "dexcom.com"), ("tatacommunications", "tatacommunications.com"),
           ("infineon", "infineon.com"), ("ciscojobs", "cisco.com"), ("abb", "abb.com"), ("starbucks", "starbucks.com")]
QUERIES = ["program manager", "project manager", "delivery manager"]
FIT = re.compile(r"program|programme|project|delivery|transformation|pmo|portfolio", re.I)
EX = re.compile(r"intern|trainee|analyst|associate\b|assistant|sales|engineer\b", re.I)

found = {}
for t, dom in TENANTS:
    total = 0
    for q in QUERIES:
        url = f"https://{t}.eightfold.ai/api/apply/v2/jobs?" + urllib.parse.urlencode({"domain": dom, "query": q, "location": "India", "num": 20, "start": 0})
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                d = json.loads(r.read())
        except urllib.error.HTTPError as e:
            print(f"{t:20s} HTTP {e.code}", flush=True); break
        except Exception as e:
            print(f"{t:20s} ERR {type(e).__name__}", flush=True); break
        for j in d.get("positions", []):
            loc = j.get("location", "") or ", ".join(j.get("locations", []))
            if "india" in loc.lower() and FIT.search(j.get("name", "")) and not EX.search(j.get("name", "")):
                found[f"{t}:{j['id']}"] = {"tenant": t, "domain": dom, "title": j["name"], "location": loc,
                                           "url": f"https://{t}.eightfold.ai/careers?pid={j['id']}&domain={dom}"}
                total += 1
    if total:
        print(f"{t:20s} India matches: {total}", flush=True)
(OUT / "eightfold_jobs.json").write_text(json.dumps(found, indent=2), encoding="utf-8")
for v in list(found.values())[:30]:
    print(" ", v["tenant"], "|", v["title"][:60], "|", v["location"][:40])
print("total:", len(found))
