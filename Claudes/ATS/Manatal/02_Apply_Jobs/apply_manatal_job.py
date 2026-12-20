"""Apply to Manatal jobs (<company>.careers-page.com) through the guest form (no account).
    python3 Manatal/02_Apply_Jobs/apply_manatal_job.py --job URL [--job URL ...]          # dry run: fills, stops before Apply now
    python3 Manatal/02_Apply_Jobs/apply_manatal_job.py --links-file Manatal/data/links_pulled.txt --max 10 --live
The form lives inside web components (shadow DOM); Playwright locators reach into it.
Same rules as the other ATS projects (shared/guest_answers.py): answers.json first, then DeepSeek, then the option
that keeps the application in consideration; a visible captcha is never solved; marketing boxes are never ticked;
jobs already applied to (data/apply_results.jsonl) are never sent twice; human speed (shared/human.py).
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ATS = ROOT.parent
sys.path.insert(0, str(ATS))
import shared.guest_answers as G  # noqa: E402
from shared.human import pause, think  # noqa: E402

A = G.A
RESULTS = ROOT / "data" / "apply_results.jsonl"
RUN_DIR = ROOT / "logs" / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
RUN_DIR.mkdir(parents=True, exist_ok=True)
SHOT = 0
CONFIRM_RE = re.compile(r"thank you|application (has been )?(sent|submitted|received)|successfully applied|we('| ha)ve received", re.I)

# label of a field inside the shadow DOM: nearest ancestor (crossing shadow roots) with readable text
LABEL_JS = r"""e => {
  const up = n => n.parentElement || (n.getRootNode && n.getRootNode().host) || null;
  const own = (e.placeholder || '').trim();
  const skip = new Set(e.tagName === 'SELECT' ? [...e.options].map(o => o.text.trim()) : []);
  skip.add(own); skip.add('-');
  let n = e.tagName === 'SELECT' ? up(e) : e;
  for (let i = 0; i < 8 && n; i++, n = up(n)) {
    const t = (n.innerText || '').trim();
    if (t && t.length < 600) {
      const first = t.split('\n').map(s => s.trim()).filter(s => s && !skip.has(s))[0] || '';
      if (first) return first.replace(/\*$/, '').trim();
    }
  }
  return own;
}"""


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


def type_into(loc, val: str):
    think()
    loc.click(timeout=6000)
    loc.fill("")
    loc.press_sequentially(str(val), delay=70 if len(str(val)) < 120 else 10)


def add_education(pg: Page, job: str):
    btn = pg.get_by_text(re.compile(r"^\s*\+\s*Add education\s*$", re.I))
    if not btn.count():
        return
    think(); btn.first.click(); pg.wait_for_timeout(2500)
    e = A.get("education", {})
    vals = {r"school|institut|university|college": e.get("school", ""), r"degree|qualification": "PGDM (MBA equivalent)",
            r"field|major|stud|specializ": e.get("field", ""), r"grade|gpa|result": e.get("gpa", ""),
            r"start|from": e.get("from_year", ""), r"end|to\b|graduat|complet": e.get("to_year", "")}
    for i in range(pg.locator("input:visible").count()):
        loc = pg.locator("input:visible").nth(i)
        try:
            if loc.input_value().strip() or loc.get_attribute("type") in ("checkbox", "radio", "file"):
                continue
            lab = (loc.evaluate(LABEL_JS) + " " + (loc.get_attribute("placeholder") or "")).lower()
            v = next((v for rx, v in vals.items() if re.search(rx, lab)), None)
            if v:
                type_into(loc, v); log(f"  education {lab[:40]!r} -> {v[:40]}")
        except Exception:
            pass
    save = pg.locator("button:visible").filter(has_text=re.compile(r"^\s*(save|add|done|confirm)\s*$", re.I))
    if save.count():
        think(); save.first.click(); pg.wait_for_timeout(1500)


def apply_one(pg: Page, job: str, live: bool) -> dict:
    url = job if job.rstrip("/").endswith("/apply") else job.rstrip("/") + "/apply"
    res = {"job": job.split("?")[0].rstrip("/"), "live": live,
           "company": (re.match(r"https://([a-z0-9-]+)\.careers-page", job) or [None, ""])[1]}
    pg.goto(url, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(6000)
    h = pg.locator("h1:visible, h2:visible")
    res["title"] = h.first.inner_text().strip().split("\n")[0][:100] if h.count() else ""
    log(f"=== {res['company']} | {res['title']} | {url[:90]}")
    res["location"] = G.job_location_from_page(pg)
    india = G.set_job_location(res["location"])   # outside India the answers.json "abroad" answers apply
    log(f"  job location: {res['location'] or '(not on page - treated as India)'}{'' if india else ' -> abroad answers'}")
    if apply_one.filter_titles and not G.title_ok(res["title"]):
        res["status"] = "skipped"; res["error"] = "title not in apply_title_keywords"; return res
    cap = G.captcha_present(pg)
    if cap:
        res["status"] = "captcha"; res["captcha"] = cap; log("  captcha, skipped:", cap); return res
    if not pg.locator("input:visible").count():
        res["status"] = "skipped"; res["error"] = "no application form (closed?)"; shot(pg, "no_form"); return res
    jobline = f"{res['title']} | {res['company']}"
    missing = []
    fields = pg.locator("input:visible, select:visible, textarea:visible, input[type=file]")
    for i in range(fields.count()):
        loc = fields.nth(i)
        try:
            tag, typ = loc.evaluate("e => [e.tagName, e.type]")
            lab = loc.evaluate(LABEL_JS)
            ph = loc.get_attribute("placeholder") or ""
            req = "*" in (lab + ph) or True
            if typ == "file":
                loc.set_input_files(str(G.CV)); log(f"  CV attached: {G.CV.name}"); pg.wait_for_timeout(3000); continue
            if typ == "checkbox":
                if re.search(r"agree|terms|privacy|consent", lab, re.I) and not re.search(r"newsletter|marketing", lab, re.I):
                    think()
                    if not loc.is_checked():
                        try:
                            loc.click(force=True, timeout=5000)
                        except Exception:
                            pass
                    if not loc.is_checked():
                        loc.evaluate("e => { e.checked = true; e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})); }")
                    log(f"  ticked: {lab[:50]} ({loc.is_checked()})")
                continue
            if tag == "SELECT":
                opts = [o.strip() for o in loc.evaluate("e => [...e.options].map(o => o.text)")]
                cur = loc.evaluate("e => e.selectedIndex > 0")
                if cur:
                    continue
                if re.search(r"notice", lab, re.I):   # rule: 15 days -> nearest option not shorter
                    ans, src = next((o for o in opts if re.search(r"^\s*(15|20) days", o, re.I)), None), "rule"
                elif re.search(r"singaporean|malaysian|citizen|permanent resident|\bPR\b|nationality", lab, re.I) \
                        and any(re.match(r"^\s*no\b", o, re.I) for o in opts):
                    ans, src = next(o for o in opts if re.match(r"^\s*no\b", o, re.I)), "rule (Indian citizen)"
                else:
                    ans, src = G.answer_choice(lab, [o for o in opts if o not in ("-", "")], jobline, True)
                if ans:
                    think(); loc.select_option(label=ans); log(f"  Q {lab[:60]!r} -> {ans!r} ({src})")
                else:
                    missing.append(lab[:60])
                continue
            if (loc.input_value() or "").strip() or re.search(r"select the attachment", ph, re.I):
                continue
            if re.search(r"full name|^name", lab + " " + ph, re.I):
                val, src = f"{A['first_name']} {A['last_name']}", "profile"
            elif re.search(r"e-?mail", lab + " " + ph, re.I) or "@" in ph:
                val, src = A["email"], "profile"
            elif re.search(r"phone|mobile|contact number", lab + " " + ph, re.I):
                val, src = "+91 " + G.DIGITS, "profile"
            else:
                val, src = G.answer_text(lab, jobline, True)
            if val:
                type_into(loc, val[:1500]); log(f"  Q {lab[:60]!r} -> {str(val)[:50]!r} ({src})")
        except Exception as e:
            log(f"  field {i}: {str(e).splitlines()[0][:80]}")
    add_education(pg, jobline)
    # terms box last (adding education re-renders the form). The real control is a styled square left of
    # the label; the hidden <input> reports "checked" without the form noticing - click the square itself.
    lbl = pg.get_by_text(re.compile(r"^\s*I agree to the", re.I)).first
    if lbl.count():
        bb = lbl.bounding_box()
        if bb:
            think(); pg.mouse.click(bb["x"] - 18, bb["y"] + bb["height"] / 2); pg.wait_for_timeout(1200)
    btn0 = pg.locator("button:visible").filter(has_text=re.compile(r"^\s*Apply now\s*$", re.I)).first
    log(f"  terms square clicked; Apply now enabled: {btn0.is_enabled() if btn0.count() else 'n/a'}")
    shot(pg, f"{res['company']}_filled")
    btn = pg.locator("button:visible").filter(has_text=re.compile(r"^\s*Apply now\s*$", re.I)).first
    enabled = btn.count() and btn.is_enabled()
    if not enabled:
        res["status"] = "needs_review"; res["missing"] = missing or ["Apply now still disabled (a required field)"]
        log("  NOT submitting - Apply now is disabled:", res["missing"]); return res
    if not live:
        res["status"] = "dry_run_ok"; log("  dry run complete; Apply now NOT clicked"); return res
    think(); btn.click(); log("  submitting")
    for _ in range(25):
        pg.wait_for_timeout(1500)
        if G.captcha_present(pg):
            res["status"] = "captcha_at_submit"; break
        if CONFIRM_RE.search(pg.locator("body").inner_text()[:5000]) or "/apply" not in pg.url:
            res["status"] = "applied"; break
    else:
        res["status"] = "unconfirmed"
    shot(pg, f"{res['company']}_after_submit")
    log(f"  result: {res['status']}")
    return res


apply_one.filter_titles = False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", action="append", default=[])
    ap.add_argument("--links-file")
    ap.add_argument("--max", type=int, default=10)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--hard-stop-minutes", type=float, default=0)
    a = ap.parse_args()
    done = set()
    if RESULTS.exists():
        for l in RESULTS.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(l)
            except Exception:
                continue
            if r.get("status") in ("applied", "needs_review", "captcha"):
                done.add(r["job"].split("?")[0].rstrip("/").removesuffix("/apply"))
    jobs = list(a.job)
    if a.links_file:
        jobs += [l.strip() for l in Path(a.links_file).read_text().splitlines() if l.strip()]
        apply_one.filter_titles = True
    jobs = [j for j in dict.fromkeys(jobs) if j.split("?")[0].rstrip("/").removesuffix("/apply") not in done]
    log(f"{len(jobs)} candidate job(s), max {a.max}, live={a.live}, logs={RUN_DIR}")
    out = []
    t0 = time.time()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
        pg = b.new_context(viewport={"width": 1280, "height": 1000}).new_page()
        pg.set_default_timeout(15000)
        for n, job in enumerate(jobs):
            if sum(r["status"] in ("applied", "dry_run_ok") for r in out) >= a.max:
                break
            if a.hard_stop_minutes and time.time() - t0 > a.hard_stop_minutes * 60:
                log("hard stop reached"); break
            if n:
                pause("between_jobs" if out and out[-1]["status"] in ("applied", "dry_run_ok") else "between_pages", log)
            try:
                r = apply_one(pg, job, a.live)
            except Exception as e:
                r = {"job": job, "live": a.live, "status": "failed", "error": str(e).splitlines()[0][:200]}
                log("  ERROR:", r["error"]); shot(pg, "error")
            r["finished"] = dt.datetime.now().isoformat(timespec="seconds")
            out.append(r)
        b.close()
    RESULTS.parent.mkdir(exist_ok=True)
    with open(RESULTS, "a", encoding="utf-8") as f:
        for r in out:
            if r["status"] != "dry_run_ok":
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    log("SUMMARY:", [(r.get("company", ""), (r.get("title") or "")[:40], r["status"]) for r in out])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
