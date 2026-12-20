"""List India program/project-type roles on an Oracle Recruiting tenant (newest postings first)."""
import json, re, sys, urllib.parse, urllib.request

host, site = sys.argv[1], sys.argv[2]
pages = int(sys.argv[3]) if len(sys.argv) > 3 else 6
KW = re.compile(r"program|project|delivery|transformation|operations manager", re.I)
EX = re.compile(r"intern|trainee|analyst|engineer|developer|sales|recruiter|associate\b", re.I)


def search(off, lim=100, extra=""):
    finder = f"findReqs;siteNumber={site},limit={lim},offset={off}{extra},sortBy=POSTING_DATES_DESC"
    q = urllib.parse.urlencode({"onlyData": "true", "expand": "requisitionList", "finder": finder})
    req = urllib.request.Request(f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?{q}",
                                 headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())["items"][0]


first = search(0, 25, ',keyword="program manager"')
print("keyword total:", first.get("TotalJobsCount"), "| first page:", len(first.get("requisitionList", [])))

hits = []
for p in range(pages):
    reqs = search(p * 100).get("requisitionList", [])
    for j in reqs:
        loc = (j.get("PrimaryLocation") or "")
        if "india" in loc.lower() and KW.search(j["Title"]) and not EX.search(j["Title"]):
            hits.append(j)
    if len(reqs) < 100:
        break
print(f"India matches in newest {pages * 100}: {len(hits)}")
for j in hits[:20]:
    print(j["Id"], "|", j["Title"], "|", j["PrimaryLocation"], "|", j.get("PostedDate"))
