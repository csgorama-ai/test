"""Collect job-detail links for an ATS from Brave Search (no applying, no form filling).
    python Survey/brave_collect.py <ats> [--per-query 10] [--pages 1]
Uses the same Brave profile and slow pacing as the Workday search (config/settings.json search_automation:
45-120 s between pages, 8 s settle, 60 s load timeout). A captcha stops the run. Links -> Survey/links_<ats>.txt
(appended, de-duplicated), kept to at most --per-employer per company so the survey covers many employers.
"""
import argparse
import random
import re
import sys
import time
import urllib.parse
from pathlib import Path

ATS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ATS_DIR))
from playwright.sync_api import sync_playwright  # noqa: E402
from shared import common as C  # noqa: E402

TITLES = ["Program Manager", "Project Manager", "Delivery Manager", "Operations Manager", "Product Manager"]
TARGETS = {  # query template (Brave honours site:) and the job-detail link pattern
    "ukg": ('site:recruiting.ultipro.com "{t}"', r"recruiting\.ultipro\.com/.+/OpportunityDetail\?opportunityId="),
    "adp": ('site:myjobs.adp.com "{t}"', r"https://myjobs\.adp\.com/[^\s#\"\'<>]+?reqId=\d+"),   # 2nd ADP query only (myjobs)
    "breezy": ('site:breezy.hr "{t}"', r"https://[a-z0-9-]+\.breezy\.hr/p/[^/?#]+"),
    "teamtailor": ('site:teamtailor.com "{t}" jobs', r"https://[a-z0-9-]+\.teamtailor\.com/jobs/\d+"),
    "phenom": ('"{t}" "Apply now" "/en/job/"', r"https?://[^/\s]+/(?:[a-z]{2}/)?en/job/[A-Za-z0-9-]+"),
    "manatal": ('site:careers-page.com "{t}"', r"https://(?:www\.)?careers-page\.com/[a-z0-9-]+/job/[A-Za-z0-9]+"),
    "zoho": ('site:zohorecruit.com "{t}"', r"https://[a-z0-9-]+\.zohorecruit\.(com|in|eu)/jobs/Careers/\d+"),
    "personio": ('site:jobs.personio.de OR site:jobs.personio.com "{t}"', r"https://[a-z0-9-]+\.jobs\.personio\.(de|com)/job/\d+"),
}
CAPTCHA_RE = re.compile(r"verify (that )?you are (a )?human|unusual traffic|are you a robot|captcha", re.I)
BRAVE = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"


def employer(url: str) -> str:
    m = re.match(r"https?://([^/]+)(/[^/?#]*)?", url)
    host, first = (m.group(1).lower(), (m.group(2) or "").lower()) if m else ("", "")
    if "careers-page.com" in host:   # Manatal (both address formats)
        sub = host.split(".")[0]
        return "manatal:" + (first.strip("/") if sub in ("www", "careers-page") else sub)
    return host.split(".")[0] if re.search(r"breezy\.hr|teamtailor\.com|zohorecruit|personio", host) else host + first


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ats", choices=sorted(TARGETS))
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--per-employer", type=int, default=4)
    ap.add_argument("--titles", type=int, default=len(TITLES), help="how many of the titles to search")
    a = ap.parse_args()
    s = C.load_json("settings.json")["search_automation"]
    query_tpl, pat = TARGETS[a.ats]
    pat = re.compile(pat, re.I)
    out = Path(__file__).resolve().parent / f"links_{a.ats}.txt"
    links = [l.strip() for l in out.read_text().splitlines() if l.strip()] if out.exists() else []
    per_emp = {}
    for l in links:
        per_emp[employer(l)] = per_emp.get(employer(l), 0) + 1
    added = 0
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(str(ATS_DIR / "data" / "brave_profile"), executable_path=BRAVE,
                                                   headless=False, no_viewport=True,
                                                   args=["--no-first-run", "--no-default-browser-check"])
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        first = True
        for title in TITLES[: a.titles]:
            q = query_tpl.format(t=title)
            for page_no in range(1, a.pages + 1):
                if not first:
                    time.sleep(random.uniform(s["pause_min_seconds"], s["pause_max_seconds"]))
                first = False
                url = f"https://search.brave.com/search?q={urllib.parse.quote(q)}&source=web&offset={page_no - 1}"
                pg.goto(url, wait_until="domcontentloaded", timeout=int(s.get("page_load_timeout_seconds", 60)) * 1000)
                pg.wait_for_timeout(int(s.get("page_settle_seconds", 8)) * 1000)
                if CAPTCHA_RE.search(pg.inner_text("body")[:4000]):
                    print("CAPTCHA on Brave Search - stopping (never solved).", flush=True)
                    ctx.close()
                    break
                hrefs = pg.evaluate("() => [...document.querySelectorAll('a[href]')].map(x => x.href)")
                # Brave renders result addresses as text ("https://acme.breezy.hr › p › 123-job"); the anchors
                # often carry no job link, so rebuild the address from that text. Truncated ones (…) are skipped.
                body = ""
                for _ in range(4):           # results can take a few more seconds to render
                    body = pg.inner_text("body")
                    if " › " in body:
                        break
                    pg.wait_for_timeout(5000)
                for host, rest in re.findall(r"(https?://[A-Za-z0-9.-]+)((?:\s›\s[^\s›|…]+)+)(?!…)", body):
                    hrefs.append(host + "/" + "/".join(x.strip() for x in rest.split("›") if x.strip()))
                got = 0
                for h in hrefs:
                    m = pat.search(urllib.parse.unquote(h))
                    if not m:
                        continue
                    link = m.group(0) if a.ats in ("breezy", "teamtailor", "zoho", "personio", "manatal", "phenom") else urllib.parse.unquote(h).split("#")[0]
                    e = employer(link)
                    if link in links or per_emp.get(e, 0) >= a.per_employer:
                        continue
                    links.append(link)
                    per_emp[e] = per_emp.get(e, 0) + 1
                    got += 1
                    added += 1
                print(f"{a.ats} | {q} | page {page_no}: +{got} links", flush=True)
            else:
                continue
            break
        try:
            ctx.close()
        except Exception:
            pass
    out.write_text("\n".join(links) + "\n")
    print(f"{a.ats}: +{added} new, {len(links)} links from {len(per_emp)} employers -> {out}", flush=True)


if __name__ == "__main__":
    main()
