"""Hand external job links (Naukri 'Apply on company site', job portals' external Apply) to the ATS projects.
Reads JobPortals/data/naukri_external.jsonl and JobPortals/data/external_links.txt, and for each link:
  workday                      -> ATS/data/ats_workday.db (workday_sites + workday_jobs, status pending, source
                                  'naukri_ext'), so the 13:30 Workday run applies to it
  breezy / teamtailor / zoho /
  manatal / adp                -> appended to <Project>/data/links_pulled.txt (the apply runs read that file)
  anything else                -> data/external_unrouted.txt (no apply script for that ATS yet)
Already-routed links are remembered in data/external_routed.json. No network access, nothing is applied here.
Usage: python3 route_external_links.py
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ATS = ROOT.parent
sys.path.insert(0, str(ATS))
from shared import common as C  # noqa: E402

DATA = ROOT / "data"
ROUTED = DATA / "external_routed.json"
UNROUTED = DATA / "external_unrouted.txt"
FILES = {
    "breezy": ATS / "BreezyHR" / "data" / "links_pulled.txt",
    "teamtailor": ATS / "Teamtailor" / "data" / "links_pulled.txt",
    "zoho": ATS / "ZohoRecruit" / "data" / "links_pulled.txt",
    "manatal": ATS / "Manatal" / "data" / "links_pulled.txt",
    "adp": ATS / "ADP" / "data" / "links_pulled.txt",
    "greenhouse": ATS / "Greenhouse" / "data" / "links_pulled.txt",
    "lever": ATS / "Lever" / "data" / "links_pulled.txt",
}
KIND = [(r"myworkdayjobs\.com|myworkdaysite\.com", "workday"), (r"breezy\.hr", "breezy"),
        (r"teamtailor\.com", "teamtailor"), (r"zohorecruit\.", "zoho"), (r"careers-page\.com", "manatal"),
        (r"workforcenow\.adp\.com|myjobs\.adp\.com", "adp"), (r"greenhouse\.io", "greenhouse"), (r"jobs\.lever\.co", "lever")]


def links() -> list[tuple[str, str, str]]:
    out = []
    f = DATA / "naukri_external.jsonl"
    if f.exists():
        for l in f.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(l)
            except Exception:
                continue
            if r.get("external_url"):
                out.append(("naukri", r["external_url"], r.get("title") or ""))
    f = DATA / "external_links.txt"
    if f.exists():
        for l in f.read_text(encoding="utf-8").splitlines():
            p = l.split("\t")
            if len(p) >= 2:
                out.append((p[0], p[1], p[2] if len(p) > 2 else ""))
    return out


def main() -> int:
    done = set(json.loads(ROUTED.read_text(encoding="utf-8"))) if ROUTED.exists() else set()
    counts: dict[str, int] = {}
    con = C.db()
    for src, url, title in links():
        u = url.split("?")[0].rstrip("/")
        if u in done:
            continue
        if re.search(r"ultipro\.com|ukg\.", u, re.I):     # UKG excluded permanently (user 2026-12-11)
            done.add(u); continue
        kind = next((k for rx, k in KIND if re.search(rx, u, re.I)), "other")
        if kind == "workday":
            recs = [r for r in C.parse_workday_urls(url) if r.get("job_url")]
            for rec in recs[:1]:
                con.execute("INSERT OR IGNORE INTO workday_sites (api_url, base_url, host, tenant, site, first_seen) "
                            "VALUES (?,?,?,?,?,?)", (rec["api_url"], rec["base_url"], rec["host"], rec["tenant"],
                                                     rec["site"], C.now()))
                con.execute("INSERT OR IGNORE INTO workday_jobs (job_url, api_url, title, source, status_at) "
                            "VALUES (?,?,?,?,?)", (rec["job_url"], rec["api_url"], title or rec["title"],
                                                   f"{src}_ext", C.now()))
            if not recs:
                kind = "other"
        elif kind in FILES:
            FILES[kind].parent.mkdir(parents=True, exist_ok=True)
            with open(FILES[kind], "a", encoding="utf-8") as f:
                f.write(u + "\n")
        if kind == "other":
            with open(UNROUTED, "a", encoding="utf-8") as f:
                f.write(f"{src}\t{u}\t{title}\n")
        counts[kind] = counts.get(kind, 0) + 1
        done.add(u)
    con.commit()
    ROUTED.write_text(json.dumps(sorted(done)), encoding="utf-8")
    print("routed:", counts or "nothing new")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
