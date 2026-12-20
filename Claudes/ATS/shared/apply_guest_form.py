"""Apply to Greenhouse and Lever jobs through their public guest forms (no account).
    python3 shared/apply_guest_form.py greenhouse|lever --job URL [...]                  # dry run: fills, no Submit
    python3 shared/apply_guest_form.py greenhouse|lever --links-file FILE --max 10 --live
Greenhouse: job-boards.greenhouse.io/<co>/jobs/<id> (or boards.greenhouse.io); Lever: jobs.lever.co/<co>/<id>/apply.
Same rules as the other ATS projects (shared/guest_answers.py): answers.json first, then DeepSeek, then the option
that keeps the application in consideration; a visible captcha is never solved (job skipped); marketing / talent-
community boxes never ticked; jobs already applied (<ATS>/<Project>/data/apply_results.jsonl) never twice;
human speed (shared/human.py). Results: ATS/Greenhouse/data or ATS/Lever/data.
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import random
import re
import sys
import time
from pathlib import Path
from playwright.sync_api import Page, sync_playwright

ATS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ATS))
import shared.guest_answers as G  # noqa: E402
from shared.human import pause, think  # noqa: E402

A = G.A
CONFIRM_RE = re.compile(r"thank you for (applying|your (application|interest))|application (has been )?(submitted|received)|"
                        r"we('| ha)ve received your application|successfully submitted", re.I)
CFG = {
    "greenhouse": {"dir": "Greenhouse", "host": re.compile(r"greenhouse\.io", re.I),
                   "submit": re.compile(r"^\s*submit( application)?\s*$", re.I)},
    "lever": {"dir": "Lever", "host": re.compile(r"lever\.co", re.I),
              "submit": re.compile(r"^\s*submit( application)?\s*$", re.I)},
}
LABEL_JS = r"""e => {
  if (e.id) { const l = document.querySelector(`label[for="${CSS.escape(e.id)}"]`); if (l && l.innerText.trim()) return l.innerText; }
  const c = e.closest('label'); if (c && c.innerText.trim()) return c.innerText;
  if (e.getAttribute('aria-label')) return e.getAttribute('aria-label');
  let b = e.parentElement;
  for (let i = 0; i < 5 && b; i++, b = b.parentElement) {
    const t = (b.innerText || '').trim(); if (t.length > 2 && t.length < 400) return t.split('\n')[0];
  }
  return e.placeholder || e.name || '';
}"""
PROFILE_FIELDS = [   # (regex on name/id/label, value)
    (r"first.?name", lambda: A["first_name"]), (r"last.?name|surname", lambda: A["last_name"]),
    (r"^name$|full.?name|^_?name\b", lambda: f"{A['first_name']} {A['last_name']}"),
    (r"e-?mail", lambda: A["email"]), (r"phone|mobile", lambda: "+91" + G.DIGITS),
    (r"linkedin", lambda: A.get("linkedin_url", "")), (r"location|city", lambda: f"{A.get('city', 'Pune')}, India"),
    (r"current (company|employer)|^org$|organi[sz]ation", lambda: A["latest_job"]["company"]),
    (r"current (title|role|position)", lambda: A["latest_job"]["title"]),
]


class Run:
    def __init__(self, ats: str):
        self.root = ATS / CFG[ats]["dir"]
        self.dir = self.root / "logs" / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.results = self.root / "data" / "apply_results.jsonl"
        self.results.parent.mkdir(parents=True, exist_ok=True)
        self.n = 0

    def log(self, *a):
        line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
        print(line, flush=True)
        with open(self.dir / "run.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def shot(self, pg, name):
        self.n += 1
        try:
            pg.screenshot(path=str(self.dir / f"{self.n:02d}_{name}.png"), full_page=True)
        except Exception:
            pass


def type_into(loc, val: str):
    think()
    loc.click(timeout=6000)
    loc.fill("")
    loc.press_sequentially(str(val), delay=random.uniform(60, 140) if len(str(val)) < 150 else 8)


def fill_form(run, pg: Page, jobline: str) -> list[str]:
    missing = []
    # file inputs: CV (resume) only, never a cover letter upload (text cover letter is filled below)
    for f in pg.locator("input[type=file]").all():
        lab = (f.evaluate(LABEL_JS) + " " + (f.get_attribute("name") or "") + " " + (f.get_attribute("id") or "")).lower()
        if re.search(r"cover", lab):
            continue
        try:
            f.set_input_files(str(G.CV)); run.log(f"  CV attached ({lab[:30].strip()})"); pg.wait_for_timeout(4000)
            break
        except Exception as e:
            run.log("  CV upload failed:", str(e).splitlines()[0][:80])
    fields = pg.locator("input:visible, textarea:visible, select:visible")
    for i in range(fields.count()):
        loc = fields.nth(i)
        try:
            tag, typ, name, eid, req = loc.evaluate(
                "e => [e.tagName, e.type, e.name || '', e.id || '', e.required || e.getAttribute('aria-required') === 'true']")
            if typ in ("hidden", "submit", "button", "file", "search"):
                continue
            lab = " ".join(loc.evaluate(LABEL_JS).split())[:300]
            key = f"{name} {eid} {lab}"
            req = req or "*" in lab
            if typ in ("checkbox", "radio"):
                continue                                  # handled as groups below
            if tag == "SELECT":
                if loc.evaluate("e => e.selectedIndex > 0"):
                    continue
                opts = [o.strip() for o in loc.evaluate("e => [...e.options].map(o => o.text)")]
                ans, src = G.answer_choice(lab, [o for o in opts if o and not re.match(r"^(select|choose|--|please)", o, re.I)],
                                           jobline, req)
                if ans:
                    think(); loc.select_option(label=ans); run.log(f"  {lab[:60]!r} -> {ans!r} ({src})")
                elif req:
                    missing.append(lab[:60])
                continue
            if (loc.input_value() or "").strip():
                continue
            val, src = None, ""
            for rx, fn in PROFILE_FIELDS:
                if re.search(rx, key, re.I):
                    val, src = fn(), "profile"; break
            if val is None and re.search(r"cover.?letter", key, re.I):
                val, src = G.COVER, "cover letter"
            if val is None and (req or len(lab) > 8):
                val, src = G.answer_text(lab, jobline, req)
            if val:
                type_into(loc, val[:3000]); run.log(f"  {lab[:60]!r} -> {str(val)[:50]!r} ({src})")
                if re.search(r"location|city", key, re.I):   # location autocomplete: take the first suggestion
                    pg.wait_for_timeout(2000)
                    sug = pg.locator("[role=option]:visible, .pac-item:visible, li[class*=option]:visible")
                    if sug.count():
                        think(); sug.first.click()
            elif req:
                missing.append(lab[:60])
        except Exception as e:
            run.log(f"  field {i}: {str(e).splitlines()[0][:80]}")
    # radio / checkbox groups by name
    groups = pg.evaluate("""() => { const g = {};
      document.querySelectorAll('input[type=radio], input[type=checkbox]').forEach(e => {
        if (!e.getClientRects().length && !(e.labels && e.labels[0] && e.labels[0].getClientRects().length)) return;
        (g[e.name || e.id] = g[e.name || e.id] || []).push(e.id || ''); });
      return Object.entries(g).map(([n, ids]) => n); }""")
    for gname in groups:
        boxes = pg.locator(f"input[name='{gname}']")
        if not boxes.count() or boxes.evaluate_all("es => es.some(e => e.checked)"):
            continue
        opts = [" ".join((b.evaluate(LABEL_JS) or "").split()) for b in boxes.all()]
        q = " ".join((boxes.first.evaluate(
            "e => { let b = e.closest('fieldset') || e.parentElement.parentElement; return (b && (b.querySelector('legend') || b).innerText) || ''; }") or "").split())[:300]
        if re.search(r"newsletter|marketing|talent (community|network)|future (opportunit|roles)|keep me (updated|informed)", q + " ".join(opts), re.I):
            continue
        if len(opts) == 1:                               # single box: consent / acknowledgement
            if re.search(r"agree|consent|acknowledge|confirm|privacy|terms|certify", q + opts[0], re.I):
                think(); boxes.first.check(force=True); run.log(f"  ticked: {(opts[0] or q)[:60]}")
            continue
        ans, src = G.answer_choice(q, opts, jobline, True, "radio")
        if ans in opts:
            think(); boxes.nth(opts.index(ans)).check(force=True); run.log(f"  {q[:60]!r} -> {ans!r} ({src})")
    return missing


def apply_one(run, pg: Page, ats: str, job: str, live: bool, filter_titles: bool) -> dict:
    url = job
    if ats == "lever" and not job.rstrip("/").endswith("/apply"):
        url = job.rstrip("/") + "/apply"
    res = {"job": job.split("?")[0].rstrip("/"), "live": live}
    pg.goto(url, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(5000)
    h = pg.locator("h1:visible, h2:visible")
    res["title"] = " ".join(h.first.inner_text().split())[:120] if h.count() else ""
    res["company"] = (re.search(r"(?:greenhouse\.io|lever\.co)/([^/]+)", job) or [None, ""])[1]
    run.log(f"=== {res['company']} | {res['title']} | {url[:90]}")
    if filter_titles and not G.title_ok(res["title"]):
        res.update(status="skipped", error="title not in apply_title_keywords"); return res
    if ats == "greenhouse" and not pg.locator("input[id=first_name], input[name*=first_name]").count():
        b = pg.locator("button:visible, a:visible").filter(has_text=re.compile(r"^\s*apply( for this job| now)?\s*$", re.I))
        if b.count():
            think(); b.first.click(); pg.wait_for_timeout(3500)
    if not pg.locator("input:visible").count():
        res.update(status="skipped", error="no application form (closed?)"); run.shot(pg, "no_form"); return res
    cap = G.captcha_present(pg)
    if cap:
        res.update(status="captcha", captcha=cap); run.log("  captcha, skipped:", cap); return res
    missing = fill_form(run, pg, f"{res['title']} | {res['company']}")
    run.shot(pg, f"{res['company']}_filled")
    if missing:
        res.update(status="needs_review", missing=missing); run.log("  NOT submitting - missing:", missing); return res
    if not live:
        res["status"] = "dry_run_ok"; run.log("  dry run complete; Submit NOT clicked"); return res
    btn = pg.locator("button:visible, input[type=submit]:visible").filter(has_text=CFG[ats]["submit"])
    if not btn.count():
        btn = pg.locator("button[type=submit]:visible, input[type=submit]:visible")
    think(); btn.last.click(); run.log("  submitting")
    for _ in range(30):
        pg.wait_for_timeout(1500)
        if G.captcha_present(pg):
            res["status"] = "captcha_at_submit"; break
        if CONFIRM_RE.search(pg.locator("body").inner_text()[:6000]) or re.search(r"/(thanks|confirmation|applied)", pg.url, re.I):
            res["status"] = "applied"; break
    else:
        res["status"] = "unconfirmed"
    run.shot(pg, f"{res['company']}_after_submit")
    run.log(f"  result: {res['status']}")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ats", choices=sorted(CFG))
    ap.add_argument("--job", action="append", default=[])
    ap.add_argument("--links-file")
    ap.add_argument("--max", type=int, default=10)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--hard-stop-minutes", type=float, default=0)
    a = ap.parse_args()
    run = Run(a.ats)
    done = set()
    if run.results.exists():
        for l in run.results.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(l)
            except Exception:
                continue
            if r.get("status") in ("applied", "needs_review", "captcha", "captcha_at_submit"):
                done.add(r["job"].split("?")[0].rstrip("/").removesuffix("/apply"))
    jobs = list(a.job)
    if a.links_file and Path(a.links_file).exists():
        jobs += [l.strip() for l in Path(a.links_file).read_text().splitlines() if l.strip()]
    jobs = [j for j in dict.fromkeys(jobs) if CFG[a.ats]["host"].search(j)
            and j.split("?")[0].rstrip("/").removesuffix("/apply") not in done]
    run.log(f"{a.ats}: {len(jobs)} candidate job(s), max {a.max}, live={a.live}, logs={run.dir}")
    out, t0 = [], time.time()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
        pg = b.new_context(viewport={"width": 1280, "height": 1000}).new_page()
        pg.set_default_timeout(15000)
        for n, job in enumerate(jobs):
            if sum(r["status"] in ("applied", "dry_run_ok") for r in out) >= a.max:
                break
            if a.hard_stop_minutes and time.time() - t0 > a.hard_stop_minutes * 60:
                run.log("hard stop reached"); break
            if n:
                pause("between_jobs" if out and out[-1]["status"] in ("applied", "dry_run_ok") else "between_pages", run.log)
            try:
                r = apply_one(run, pg, a.ats, job, a.live, bool(a.links_file))
            except Exception as e:
                r = {"job": job, "live": a.live, "status": "failed", "error": str(e).splitlines()[0][:200]}
                run.log("  ERROR:", r["error"]); run.shot(pg, "error")
            r["finished"] = dt.datetime.now().isoformat(timespec="seconds")
            out.append(r)
        b.close()
    with open(run.results, "a", encoding="utf-8") as f:
        for r in out:
            if r["status"] != "dry_run_ok":
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    run.log("SUMMARY:", [((r.get("company") or ""), (r.get("title") or "")[:40], r["status"]) for r in out])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
