"""Volume check (read-only, public API): open India jobs per Oracle Recruiting tenant that pass the title rules in
ATS\\config\\search_terms.json.   python _probe\\volume.py"""
import datetime as dt, json, re, urllib.parse, urllib.request
from pathlib import Path

ATS = Path(__file__).resolve().parents[2]
ST = json.loads((ATS / "config" / "search_terms.json").read_text(encoding="utf-8"))
INC = re.compile("|".join(re.escape(k) for k in ST["apply_title_keywords"]), re.I)
EXC = re.compile("|".join(re.escape(k) for k in ST["apply_title_exclude"]), re.I)

TENANTS = [  # (employer, host, site, India locationId if known)
    ("Oracle", "eeho.fa.us2.oraclecloud.com", "CX_45001", "300000000106947"),
    ("JPMorgan Chase (hCaptcha)", "jpmc.fa.oraclecloud.com", "CX_1001", None),
    ("KPMG", "ejgk.fa.em2.oraclecloud.com", "CX_3", None),
]


def page(host, site, off, extra=""):
    finder = f"findReqs;siteNumber={site},limit=200,offset={off}{extra},sortBy=POSTING_DATES_DESC"
    q = urllib.parse.urlencode({"onlyData": "true", "expand": "requisitionList", "finder": finder})
    req = urllib.request.Request(f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?{q}",
                                 headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())["items"][0]


today = dt.date.today()
for name, host, site, loc in TENANTS:
    extra = f",locationId={loc}" if loc else ',location="India"'
    try:
        first = page(host, site, 0, extra)
    except Exception as e:
        print(f"{name}: ERROR {str(e)[:90]}"); continue
    total = first.get("TotalJobsCount") or 0
    jobs, off = list(first.get("requisitionList", [])), 200
    while off < min(total, 3000):
        jobs += page(host, site, off, extra).get("requisitionList", []); off += 200
    india = [j for j in jobs if "india" in (j.get("PrimaryLocation") or "").lower()
             or any("india" in (s.get("Name") or "").lower() for s in (j.get("secondaryLocations") or []))]
    fit = [j for j in india if INC.search(j["Title"]) and not EXC.search(j["Title"])]
    recent = [j for j in fit if j.get("PostedDate") and (today - dt.date.fromisoformat(j["PostedDate"][:10])).days <= 30]
    print(f"{name}: API total with India filter={total}, India rows={len(india)}, title-fit={len(fit)}, "
          f"title-fit posted last 30 days={len(recent)}")
    for j in fit[:12]:
        print(f"    {j.get('PostedDate', '')[:10]} | {j['Title'][:70]} | {j.get('PrimaryLocation', '')[:40]}")
