"""Probe Oracle Recruiting Cloud public job API for India roles."""
import json, sys, urllib.parse, urllib.request

TENANTS = [
    ("eeho.fa.us2.oraclecloud.com", "CX_45001"),   # Oracle
    ("jpmc.fa.oraclecloud.com", "CX_1001"),        # JPMorgan Chase
]


def search(host, site, keyword, offset=0, limit=25):
    finder = f'findReqs;siteNumber={site},limit={limit},offset={offset},keyword="{keyword}",sortBy=POSTING_DATES_DESC'
    q = urllib.parse.urlencode({"onlyData": "true", "expand": "requisitionList.secondaryLocations", "finder": finder})
    url = f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?{q}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["items"][0]


for host, site in TENANTS:
    try:
        first = search(host, site, "program manager")
    except Exception as e:
        print(host, "ERROR", e)
        continue
    total = first.get("TotalJobsCount")
    india = []
    for off in range(0, min(total or 0, 200), 25):
        page = first if off == 0 else search(host, site, "program manager", off)
        for j in page.get("requisitionList", []):
            if "india" in (j.get("PrimaryLocation") or "").lower():
                india.append(j)
    print(f"{host} {site}: total={total}, India in first 200={len(india)}")
    for j in india[:5]:
        print("  ", j["Id"], "|", j["Title"], "|", j["PrimaryLocation"], "|", j.get("PostedDate"))
        print("   ", f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{j['Id']}")
