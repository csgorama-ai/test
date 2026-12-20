"""Pull job links out of search-results pages you saved yourself (Google / Brave / Bing, Cmd+S).
    python Survey/extract_saved_links.py            reads Survey/saved_searches/*.html
Each job link is assigned to its ATS by its address and appended to Survey/links_<ats>.txt (de-duplicated,
at most 4 per employer so the survey covers many companies). Processed files move to saved_searches/done/.
No browsing and no searching: nothing is loaded from the internet.
"""
import html
import re
import shutil
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAVED = HERE / "saved_searches"
PER_EMPLOYER = 4
PATTERNS = {  # ATS -> job-detail address
    "zoho": r"https://[a-z0-9-]+\.zohorecruit\.(?:com|in|eu)/jobs/Careers/\d+[^\s\"'<>]*",
    "ukg": r"https://recruiting\.ultipro\.com/[^\s\"'<>]+OpportunityDetail\?opportunityId=[A-Za-z0-9-]+",
    "adp": r"https://myjobs\.adp\.com/[^\s\"'<>]+",
    "breezy": r"https://[a-z0-9-]+\.breezy\.hr/p/[A-Za-z0-9_-]+",
    "teamtailor": r"https://[a-z0-9-]+\.teamtailor\.com/(?:[a-z]{2}/)?jobs/\d+[A-Za-z0-9_-]*",
    "manatal": r"https://(?:www\.)?careers-page\.com/[a-z0-9-]+/job/[A-Za-z0-9]+",
    "phenom": r"https://[a-z0-9.-]+/(?:[a-z]{2}/)?en/job/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)?",
}
SKIP_HOSTS = re.compile(r"google\.|bing\.|brave\.com|gstatic|googleusercontent|webcache", re.I)


def employer(url: str) -> str:
    m = re.match(r"https?://([^/]+)(/[^/?#]*)?", url)
    host, first = (m.group(1).lower(), (m.group(2) or "").lower()) if m else ("", "")
    if "careers-page.com" in host:   # Manatal (both address formats)
        sub = host.split(".")[0]
        return "manatal:" + (first.strip("/") if sub in ("www", "careers-page") else sub)
    if re.search(r"breezy\.hr|teamtailor\.com|zohorecruit", host):
        return host.split(".")[0]
    if re.search(r"ultipro\.com|adp\.com", host):
        return host + first
    return host


def main():
    files = sorted(p for p in SAVED.glob("*.htm*") if p.is_file())
    if not files:
        print(f"No saved pages in {SAVED}. Save Google results pages there with Cmd+S (Webpage, Complete or HTML).")
        return
    found = {k: [] for k in PATTERNS}
    for f in files:
        raw = html.unescape(f.read_text(encoding="utf-8", errors="replace"))
        # Google wraps links as /url?q=<real>&sa=...: unwrap them first
        raw += " " + " ".join(urllib.parse.unquote(u) for u in re.findall(r"/url\?(?:[^\"']*&)?q=([^&\"']+)", raw))
        raw = urllib.parse.unquote(raw)
        n = 0
        for ats, pat in PATTERNS.items():
            for u in re.findall(pat, raw, re.I):
                u = re.sub(r"&(?:sa|ved|usg|opi|source)=.*$", "", u).rstrip(".,);]")   # Google tracking suffix
                if SKIP_HOSTS.search(u) or u in found[ats]:
                    continue
                found[ats].append(u)
                n += 1
        print(f"{f.name[:70]}: {n} job links")
    done = SAVED / "done"
    done.mkdir(exist_ok=True)
    for f in files:
        shutil.move(str(f), str(done / f.name))
        side = f.with_name(f.stem + "_files")      # 'Webpage, Complete' folder
        if side.exists():
            shutil.move(str(side), str(done / side.name))
    print()
    for ats, urls in found.items():
        out = HERE / f"links_{ats}.txt"
        links = [l.strip() for l in out.read_text().splitlines() if l.strip()] if out.exists() else []
        per = {}
        for l in links:
            per[employer(l)] = per.get(employer(l), 0) + 1
        added = 0
        for u in urls:
            e = employer(u)
            if u in links or per.get(e, 0) >= PER_EMPLOYER:
                continue
            links.append(u); per[e] = per.get(e, 0) + 1; added += 1
        if links:
            out.write_text("\n".join(links) + "\n")
        print(f"{ats:11s} +{added:3d} new | {len(links):3d} links from {len(per):3d} employers")


if __name__ == "__main__":
    main()
