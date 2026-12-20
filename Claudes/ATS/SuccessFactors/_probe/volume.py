"""Volume check (read-only): India jobs on SuccessFactors RMK career sites that pass the ATS title rules.
    python _probe\\volume.py"""
import json, re, urllib.parse, urllib.request
from pathlib import Path

ATS = Path(__file__).resolve().parents[2]
ST = json.loads((ATS / "config" / "search_terms.json").read_text(encoding="utf-8"))
INC = re.compile("|".join(re.escape(k) for k in ST["apply_title_keywords"]), re.I)
EXC = re.compile("|".join(re.escape(k) for k in ST["apply_title_exclude"]), re.I)
SITES = [("SAP", "https://careers.sap.com")]
QUERIES = ["program manager", "project manager", "delivery", "operations manager", "product manager", "director",
           "head of", "transformation", "portfolio", "PMO", "engineering manager"]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


for name, base in SITES:
    seen = {}
    for q in QUERIES:
        for start in range(0, 200, 25):
            html = get(f"{base}/search/?" + urllib.parse.urlencode(
                {"q": q, "locationsearch": "India", "startrow": start}))
            rows = re.findall(r'<a[^>]+href="(/job/[^"]+)"[^>]*class="jobTitle-link"[^>]*>([^<]+)</a>', html)
            if not rows:
                rows = re.findall(r'class="jobTitle-link"[^>]*href="(/job/[^"]+)"[^>]*>([^<]+)</a>', html)
            for href, title in rows:
                seen[href] = title.strip()
            if len(rows) < 25:
                break
        print(f"  query {q!r}: {len(seen)} unique so far", flush=True)
    india = {h: t for h, t in seen.items() if re.search(r"india|bangalore|bengaluru|gurgaon|gurugram|mumbai|pune|hyderabad|chennai|noida|delhi", h, re.I)}
    fit = {h: t for h, t in india.items() if INC.search(t) and not EXC.search(t)}
    print(f"{name}: unique search hits={len(seen)}, India URLs={len(india)}, title-fit={len(fit)}")
    for h, t in list(fit.items())[:25]:
        print(f"    {t[:75]} | {h[:80]}")
