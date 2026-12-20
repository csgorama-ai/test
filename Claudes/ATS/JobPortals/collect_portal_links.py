"""Collect external Apply links from job boards that send applicants to the company's own ATS
(karriere.at, willhaben, FINN, Jobindex, The Hub, Jobat, StepStone Belgium ...). No sign-in, nothing applied.
For each board in config/portals.json with "collect": true: search each keyword, open the jobs whose title
matches ATS/config/search_terms.json, and record the Apply target:
  external URL (company ATS)  -> data/external_links.txt  (route_external_links.py hands it to the ATS scripts)
  apply inside the board      -> data/inportal_jobs.txt   (needs an account on that board)
  e-mail only                 -> skipped
Human speed: 6-15 s between pages; a captcha / block page stops that board for the run (45 min pause).
Usage: python3 collect_portal_links.py [key ...] [--per-board 12]
"""
from __future__ import annotations
import argparse
import json
import random
import re
import time
from playwright.sync_api import sync_playwright
import portal_common as P
import shared.guest_answers as G

EXTERNAL = P.ROOT / "data" / "external_links.txt"
INPORTAL = P.ROOT / "data" / "inportal_jobs.txt"
SEEN = P.ROOT / "data" / "collected_seen.json"
APPLY_TXT = re.compile(r"^\s*(jetzt bewerben|bewerben|apply( now| for this job| here)?|søk( her| på stillingen)?|"
                       r"ansøg|søg( jobbet)?|solliciteer|postuler|send application|zur bewerbung|"
                       r"gå til annonsen|i'm interested|geïnteresseerd\??|je postule|interested\?)", re.I)


def board_host(p) -> str:
    return P.site_of(p).split(".")[-2]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("keys", nargs="*")
    ap.add_argument("--per-board", type=int, default=12, help="job pages opened per board per run")
    a = ap.parse_args()
    boards = [p for p in P.CFG["portals"] if p.get("collect") and not p.get("excluded")]
    if a.keys:
        boards = [p for p in boards if p["key"] in a.keys]
    seen = set(json.loads(SEEN.read_text(encoding="utf-8"))) if SEEN.exists() else set()
    totals = {}
    with sync_playwright() as pw:
        for p in boards:
            run = P.Run(p["key"])
            if P.site_blocked(P.site_of(p)):
                run.log("paused (block cool-down) - skipped"); continue
            ctx, pg = P.open_portal(pw, p["key"])
            n_open, got = 0, {"external": 0, "in-portal": 0, "email": 0, "none": 0}
            try:
                kws = list(P.CFG["keywords"]); random.shuffle(kws)
                pat = re.compile(p["job_link"])
                stop = False
                for kw in kws:
                    if n_open >= a.per_board or stop:
                        break
                    why = P.goto(run, pg, P.search_url(p, kw), f"search '{kw}'")
                    if why:
                        run.log("STOP:", why); break
                    links = pg.eval_on_selector_all("a[href]", "es => es.map(e => [e.href, (e.innerText || '').trim()])")
                    jobs = []
                    for h, t in links:
                        h = h.split("#")[0]
                        if pat.search(h) and h not in seen and h not in [j[0] for j in jobs]:
                            slug = re.sub(r"[-_/]+", " ", h.rsplit("/", 1)[-1])
                            if G.title_ok(t.split("\n")[0]) or G.title_ok(slug) or not t:
                                jobs.append((h, t.split("\n")[0][:120]))
                    run.log(f"  '{kw}': {len(jobs)} new matching job(s)")
                    for h, t in jobs:
                        if n_open >= a.per_board:
                            break
                        why = P.goto(run, pg, h, "job page")
                        n_open += 1
                        seen.add(h)
                        if why:
                            run.log("STOP:", why); stop = True; break
                        title = (pg.locator("h1").first.inner_text(timeout=3000).strip()[:120]
                                 if pg.locator("h1").count() else t)
                        if not G.title_ok(title):
                            continue
                        kind, target = "none", ""
                        for loc in pg.locator("a:visible, button:visible").all()[:300]:
                            try:
                                txt = " ".join((loc.inner_text(timeout=600) or "").split())
                            except Exception:
                                continue
                            if not APPLY_TXT.search(txt) or len(txt) > 40:
                                continue
                            href = loc.get_attribute("href") or ""
                            if href.startswith("mailto:"):
                                kind = "email"; break
                            if href.startswith("http") and board_host(p) not in href:
                                kind, target = "external", href; break
                            before = len(ctx.pages)
                            try:
                                P.think(); loc.click(timeout=6000); pg.wait_for_timeout(random.uniform(4000, 6000))
                            except Exception:
                                continue
                            land = ctx.pages[-1] if len(ctx.pages) > before else pg
                            if board_host(p) not in land.url:
                                kind, target = "external", land.url
                            else:
                                kind, target = "in-portal", land.url
                            for extra in ctx.pages[1:]:
                                extra.close()
                            break
                        got[kind] += 1
                        if kind == "external":
                            with open(EXTERNAL, "a", encoding="utf-8") as f:
                                f.write(f"{p['key']}\t{target}\t{title}\n")
                        elif kind == "in-portal":
                            with open(INPORTAL, "a", encoding="utf-8") as f:
                                f.write(f"{p['key']}\t{h}\t{title}\n")
                        run.log(f"  {kind:9s} {title[:50]} | {target[:80]}")
            finally:
                ctx.close()
                SEEN.write_text(json.dumps(sorted(seen)), encoding="utf-8")
            totals[p["key"]] = got
            run.log("SUMMARY:", got)
            time.sleep(random.uniform(20, 40))
    print("COLLECTED:", json.dumps(totals))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
