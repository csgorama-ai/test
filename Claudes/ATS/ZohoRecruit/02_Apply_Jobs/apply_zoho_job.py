"""Apply to Zoho Recruit jobs through the guest 'Fill Manually' form.

    python 02_Apply_Jobs\\apply_zoho_job.py --job URL [--job URL ...]          # dry run: fills, stops before Submit
    python 02_Apply_Jobs\\apply_zoho_job.py --job URL [--job URL ...] --live   # submits

Rules: a form with a captcha field / visible captcha is skipped (never solved). Only 'Fill Manually' is used
(never LinkedIn / Indeed import). A required field the script cannot fill stops the job (needs_review).
Applicant details and CV come from ATS\\.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright, Page, Frame

ROOT = Path(__file__).resolve().parents[1]
ATS = ROOT.parent          # ATS\<project> -> ATS
import sys
sys.path.insert(0, str(ATS))
from shared.guest_answers import title_ok  # noqa: E402  same title rules as Workday
from shared.human import pause  # noqa: E402  human-speed rule (AGENTS.md section 3)
A = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
CV = (ATS / A["cv_path"]).resolve()
RUN_DIR = ROOT / "logs" / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
RUN_DIR.mkdir(parents=True, exist_ok=True)
SHOT = 0

# field name on the Zoho form -> value
DIGITS = re.sub(r"\D", "", A["phone"])
VALUES = {
    "First Name": A["first_name"],
    "Last Name": A["last_name"],
    "Email": A["email"],
    "Phone": "+91 " + DIGITS[-10:],
    "Mobile": "+91 " + DIGITS[-10:],
    "City": A["city"],
    "State": "Maharashtra",
    "Country": A.get("country", "India"),
    "Zip Code": A.get("postal_code", ""),
    "Street": A.get("address_line1", ""),
    "LinkedIn": A.get("linkedin_url", ""),
}

# every visible field with its label row text (to see the red * of required fields)
SCAN = r"""() => [...document.querySelectorAll('input,select,textarea')]
  .filter(e => !['hidden','submit','reset','button'].includes(e.type) && (e.type === 'file' || e.getBoundingClientRect().width > 0))
  .map(e => { let row = e.parentElement, txt = '';
     for (let k = 0; k < 4 && row; k++) { txt = (row.innerText || '').trim(); if (txt.length > 1) break; row = row.parentElement; }
     const val = e.type === 'file' ? (e.files && e.files.length ? e.files[0].name : '') :
                 e.tagName === 'SELECT' ? (e.options[e.selectedIndex] || {}).text || '' : e.value;
     return {name: e.name || e.id || '', type: e.type || e.tagName.toLowerCase(), row: txt.replace(/\s+/g, ' ').slice(0, 80),
             req: /\*/.test(txt.slice(0, 60)), value: String(val || '').trim().slice(0, 50)}; })"""


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(RUN_DIR / "run.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def shot(pg: Page, name: str):
    global SHOT
    SHOT += 1
    try:
        pg.screenshot(path=str(RUN_DIR / f"{SHOT:02d}_{name}.png"), full_page=True)
    except Exception:
        pass


def captcha_present(pg: Page) -> list[str]:
    found = []
    for fr in pg.frames:
        if re.search(r"recaptcha|hcaptcha|turnstile|challenges\.cloudflare|captcha-delivery", fr.url, re.I):
            try:
                bb = fr.frame_element().bounding_box()
                if bb and bb["width"] > 40 and bb["height"] > 40:
                    found.append("visible captcha frame " + fr.url[:40])
            except Exception:
                pass
        try:
            if fr.locator("input[name*=captcha i], input[id*=captcha i], img[src*=captcha i], img[id*=captcha i]").count():
                found.append("captcha field")
        except Exception:
            pass
    return found


def form_frame(pg: Page) -> Frame | None:
    for fr in pg.frames:
        try:
            if fr.locator("input[name='Email'], input[name='First Name']").count():
                return fr
        except Exception:
            pass
    return None


def open_form(pg: Page, job: str) -> Page:
    pg.goto(job, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(5000)
    ap = pg.locator("#zr-detail-smart-applybtn:visible, #zr-detail-view-applybtn:visible, input[type=button]:visible, button:visible, a:visible").filter(
        has_text=re.compile(r"apply now|^\s*apply\s*$|i.?m interested", re.I))
    if not ap.count():
        ap = pg.locator("#zr-detail-smart-applybtn:visible, #zr-detail-view-applybtn:visible")
    if not ap.count():
        raise RuntimeError("no Apply button on the job page")
    before = len(pg.context.pages)
    ap.first.click()
    pg.wait_for_timeout(3500)
    fm = pg.locator(":is(a,button,input,div,span):visible").filter(has_text=re.compile(r"^\s*Fill Manually\s*$", re.I))
    if fm.count():
        fm.last.click()
        pg.wait_for_timeout(5000)
    cur = pg.context.pages[-1] if len(pg.context.pages) > before else pg
    cur.wait_for_timeout(1500)
    return cur


def apply_one(pg: Page, job: str, live: bool) -> dict:
    res = {"job": job, "live": live}
    pg.goto(job, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(3500)
    res["title"] = pg.locator("h1, h2").first.inner_text().strip().split("\n")[0][:80] if pg.locator("h1, h2").count() else ""
    log(f"=== {res['title']}  {job[:90]}")
    if getattr(apply_one, "filter_titles", False) and not title_ok(res["title"]):
        res["status"] = "skipped"; res["error"] = "title not in apply_title_keywords"; log("  skip: title"); return res
    cur = open_form(pg, job)
    cap = captcha_present(cur)
    if cap:
        res["status"] = "captcha"; res["captcha"] = cap
        log("  captcha on the form, skipped:", cap)
        return res
    fr = form_frame(cur)
    if fr is None:
        res["status"] = "failed"; res["error"] = "application form not found"
        shot(cur, "no_form"); return res

    for name, val in VALUES.items():
        loc = fr.locator(f"input[name='{name}']")
        if loc.count() and val and not loc.first.input_value().strip():
            loc.first.fill(val)
            log(f"  {name}: set")
    rf = fr.locator("input[type=file][name*='Resume' i]")
    if not rf.count():
        res["status"] = "needs_review"; res["error"] = "no resume field"; return res
    rf.first.set_input_files(str(CV))
    cur.wait_for_timeout(2500)
    log(f"  resume attached: {CV.name}")

    fields = fr.evaluate(SCAN)
    empty_req = [f["row"] or f["name"] for f in fields if f["req"] and not f["value"]
                 and not re.search(r"cover letter", f["name"] + f["row"], re.I)]
    res["fields"] = [{k: f[k] for k in ("name", "req", "value")} for f in fields]
    res["required_empty"] = empty_req
    shot(cur, "filled")
    if empty_req:
        res["status"] = "needs_review"
        log("  NOT submitting, required + empty:", empty_req)
        return res
    if not live:
        res["status"] = "dry_run_ok"
        log("  dry run complete; Submit NOT clicked")
        return res

    log("  clicking Submit")
    fr.locator("input[type=submit][name=save], button[type=submit], input[type=submit]").first.click()
    for _ in range(30):
        cur.wait_for_timeout(1500)
        if captcha_present(cur):
            res["status"] = "captcha_at_submit"; break
        txt = ""
        for f2 in cur.frames:
            try:
                txt += " " + f2.locator("body").inner_text()
            except Exception:
                pass
        if re.search(r"thank you|successfully (submitted|applied)|application (has been|was) (submitted|received)|we have received|already applied", txt, re.I):
            res["status"] = "applied"
            res["confirmation"] = (re.search(r".{0,80}(thank you|successfully|received|already applied).{0,120}", txt, re.I | re.S) or [""])[0].replace("\n", " ")[:220]
            break
        if re.search(r"verify|verification code|otp", txt, re.I) and not fr.locator("input[name='Email']").count():
            res["status"] = "email_verification_required"; break
    else:
        res["status"] = "unconfirmed"
    shot(cur, "after_submit")
    log(f"  result: {res['status']} {res.get('confirmation', '')}")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", action="append", default=[])
    ap.add_argument("--from-links", action="store_true", help="ATS/Survey/links_zoho.txt, title-filtered")
    ap.add_argument("--max", type=int, default=20)
    ap.add_argument("--links-file", help="file of job URLs, e.g. ZohoRecruit/data/links_pulled.txt (shared/pull_guest_jobs.py)")
    ap.add_argument("--hard-stop-minutes", type=float, default=0)
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()
    done = set()
    rp = ROOT / "data" / "apply_results.jsonl"
    if rp.exists():
        done = {json.loads(l)["job"] for l in rp.read_text(encoding="utf-8").splitlines() if json.loads(l).get("status") == "applied"}
    if args.from_links:
        args.job += [l.strip() for l in (ATS / "Survey" / "links_zoho.txt").read_text().splitlines() if l.strip()]
        apply_one.filter_titles = True
    if args.links_file:
        from pathlib import Path as _P
        args.job += [l.strip() for l in _P(args.links_file).read_text().splitlines() if l.strip()]
        apply_one.filter_titles = True
    seen, uniq = set(), []
    for j in args.job:                       # same job under different ?source= addresses: once
        k = j.split("?")[0].rstrip("/").lower()
        if k not in seen and k not in {d.split("?")[0].rstrip("/").lower() for d in done}:
            seen.add(k); uniq.append(j)
    args.job = uniq
    log(f"{len(args.job)} job(s) live={args.live} logs={RUN_DIR}")
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
        ctx = b.new_context(viewport={"width": 1280, "height": 1000})
        pg = ctx.new_page()
        pg.set_default_timeout(15000)
        t0 = time.time()
        for n, job in enumerate(args.job):
            if sum(r.get("status") in ("applied", "dry_run_ok") for r in out) >= args.max:
                break
            if args.hard_stop_minutes and time.time() - t0 > args.hard_stop_minutes * 60:
                log(f"hard stop ({args.hard_stop_minutes:g} min) reached"); break
            if n:
                pause("between_jobs", log)              # human speed between applications
            try:
                r = apply_one(pg, job, args.live)
            except Exception as e:
                r = {"job": job, "status": "failed", "error": str(e).splitlines()[0][:200]}
                log("  ERROR:", r["error"]); shot(pg, "error")
            r["finished"] = dt.datetime.now().isoformat(timespec="seconds")
            out.append(r)
            for extra in ctx.pages[1:]:
                extra.close()
        pg.wait_for_timeout(2000)
        b.close()
    (ROOT / "data").mkdir(exist_ok=True)
    with open(ROOT / "data" / "apply_results.jsonl", "a", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r) + "\n")
    log("SUMMARY:", [(r.get("title", "")[:40], r["status"]) for r in out])
    return 0 if all(r["status"] in ("applied", "dry_run_ok") for r in out) else 1


if __name__ == "__main__":
    raise SystemExit(main())
