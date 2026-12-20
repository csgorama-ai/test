"""Read-only probe of the job portals (no sign-in, no apply): home page + one search page per portal,
at human speed, one portal after another. Saves screenshots + visible controls (JSON) to
JobPortals/logs/<key>/<time>/ and a one-line verdict per portal to JobPortals/data/probe_summary.json.
A portal behind a captcha / bot check / block page is noted and left at once (never solved).
Usage: python3 probe_portals.py [key ...]        (default: every enabled portal in config/portals.json)
"""
from __future__ import annotations
import json
import sys
from playwright.sync_api import sync_playwright
import portal_common as P


def probe(pw, key: str) -> dict:
    run = P.Run(key)
    p = run.p
    if p.get("excluded"):
        return {"verdict": "excluded permanently - not visited"}
    if P.site_blocked(P.site_of(p)):
        return {"verdict": "skipped: site paused (block cool-down)"}
    ctx, pg = P.open_portal(pw, key)
    out = {"name": p["name"]}
    try:
        why = P.goto(run, pg, p["home"], "home")
        home = run.snapshot(pg, "home")
        out["home_title"] = home["title"][:80]
        if why:
            out["verdict"] = f"home: {why}"
            run.log("STOP:", why)
            return out
        out["signin_links"] = [l for l in home["links"] if any(w in (l["text"] + " " + l["href"]).lower()
                                for w in ("sign in", "log in", "login", "signin", "anmelden"))][:4]
        url = P.search_url(p, P.CFG["keywords"][0])
        why = P.goto(run, pg, url, "search")
        res = run.snapshot(pg, "search")
        out["search_url"] = res["url"][:160]
        if why:
            out["verdict"] = f"search: {why}"
            run.log("STOP:", why)
            return out
        job_links = [l for l in res["links"] if any(w in l["href"].lower() for w in
                     ("/job-detail", "/job/", "/jobs/", "jobid", "/details/", "/stellenangebote", "/jobad", "/viewjob"))]
        out["job_links"] = len(job_links)
        out["job_link_samples"] = job_links[:3]
        apply_btns = [b["text"] for b in res["buttons"] if "apply" in b["text"].lower() or "bewerben" in b["text"].lower()]
        out["apply_buttons_on_search"] = apply_btns[:5]
        out["verdict"] = "usable" if job_links else "no job links found (page layout unknown)"
        run.log("verdict:", out["verdict"], "| job links:", len(job_links))
    except Exception as e:
        out["verdict"] = "error: " + str(e).splitlines()[0][:120]
        run.log("ERROR:", out["verdict"])
    finally:
        out["log_dir"] = str(run.dir)
        try:
            ctx.close()
        except Exception:
            pass
    return out


def main() -> int:
    keys = sys.argv[1:] or [p["key"] for p in P.CFG["portals"] if p.get("enabled")]
    summ_path = P.ROOT / "data" / "probe_summary.json"
    summ_path.parent.mkdir(exist_ok=True)
    summary = json.loads(summ_path.read_text(encoding="utf-8")) if summ_path.exists() else {}
    with sync_playwright() as pw:
        for key in keys:
            summary[key] = probe(pw, key)
            summ_path.write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    for k in keys:
        print(f"{k:13s} {summary[k].get('verdict')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
