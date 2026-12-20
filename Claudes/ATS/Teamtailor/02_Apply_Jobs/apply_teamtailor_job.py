"""Apply to Teamtailor jobs through the guest form on the job page (no account).

    python Teamtailor/02_Apply_Jobs/apply_teamtailor_job.py --job URL [--job URL ...]      # dry run: fills, stops before Submit
    python Teamtailor/02_Apply_Jobs/apply_teamtailor_job.py --from-links --max 10 --live    # Survey/links_teamtailor.txt, submits

Same rules as the other ATS projects: a visible captcha is never solved; answers from config/answers.json, then
DeepSeek, then the option that keeps the application in consideration (shared/guest_answers.py);
jobs already applied to (data/apply_results.jsonl) are never sent twice; marketing consent is never ticked.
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
from shared import guest_answers as G  # noqa: E402
from shared.human import pause  # noqa: E402  human-speed rule (AGENTS.md section 3)

A = G.A
RESULTS = ROOT / "data" / "apply_results.jsonl"
RUN_DIR = ROOT / "logs" / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
RUN_DIR.mkdir(parents=True, exist_ok=True)
SHOT = 0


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


def dismiss_cookies(pg: Page):
    for t in ("Decline all non-necessary cookies", "Accept all cookies", "Accept all", "Accept"):
        b = pg.locator("button:visible").filter(has_text=re.compile(rf"^\s*{re.escape(t)}", re.I))
        if b.count():
            try:
                b.first.click(timeout=3000); pg.wait_for_timeout(700); return
            except Exception:
                pass


QUESTIONS = r"""() => {
  const out = {}, order = [];
  const req = (t) => /\*\s*required|\*\s*$/i.test(t);
  document.querySelectorAll('[name^="candidate[answers_attributes]"]').forEach(e => {
    const m = e.name.match(/answers_attributes\]\[(\d+)\]\[(\w+)\]/); if (!m) return;
    if (m[2] === 'question_id' || e.type === 'hidden') return;
    const key = m[1];
    if (!out[key]) {
      const all = document.querySelectorAll(`[name^="candidate[answers_attributes][${key}]"]:not([type=hidden])`);
      let blk = e.parentElement;
      while (blk && [...all].some(x => !blk.contains(x))) blk = blk.parentElement;
      const opts = new Set([...all].map(x => ((x.labels && x.labels[0] && x.labels[0].innerText) || '').trim()).filter(Boolean));
      let lines = [];
      for (let k = 0; k < 4 && blk; k++) {   // climb until the block also holds the question text
        lines = (blk.innerText || '').split('\n').map(s => s.trim()).filter(s => s && !opts.has(s) && !/^\*?\s*required$/i.test(s));
        if (lines.length) break;
        blk = blk.parentElement;
      }
      out[key] = {key, label: (lines[0] || '').replace(/\s*\*\s*(required)?\s*$/i, ''), req: req(lines.slice(0, 2).join(' ')),
                  kind: e.type === 'radio' ? 'radio' : e.type === 'checkbox' ? 'checkbox' : e.tagName === 'SELECT' ? 'select' : 'text',
                  name: e.name, options: [], value: ''};
      order.push(key);
    }
    const q = out[key];
    if (e.type === 'radio' || e.type === 'checkbox') {
      e.setAttribute('data-ats-q', key); e.setAttribute('data-ats-i', String(q.options.length));
      q.options.push(((e.labels && e.labels[0] && e.labels[0].innerText) || e.value || '').trim()); if (e.checked) q.value = 'checked';
    } else if (e.tagName === 'SELECT') { q.options = [...e.options].map(o => o.text.trim()); q.value = e.value; q.name = e.name; }
    else { q.value = e.value; q.name = e.name; }
  });
  return order.map(k => out[k]);
}"""


def fill(pg: Page, sel: str, val: str) -> bool:
    loc = pg.locator(sel)
    if not loc.count() or not val:
        return False
    try:
        vis = pg.locator(sel + ":visible")             # the page can hold a hidden copy of the form
        el = vis.first if vis.count() else loc.first
        if el.input_value().strip():
            return True
        el.scroll_into_view_if_needed(timeout=4000)
        el.fill(val, timeout=8000)
        return True
    except Exception as e:
        log(f"  could not fill {sel}: {str(e).splitlines()[0][:80]}")
        return False


def missing_required(pg: Page) -> list[str]:
    return pg.evaluate(r"""() => {
      const out = [];
      document.querySelectorAll('form input, form textarea, form select').forEach(e => {
        if (['hidden','submit','button','search'].includes(e.type)) return;
        const blk = e.closest('div'); const t = ((e.labels && e.labels[0] && e.labels[0].innerText) || (blk && blk.innerText) || '');
        const req = e.required || e.getAttribute('aria-required') === 'true' || /\*\s*required/i.test(t.slice(0, 200));
        if (!req) return;
        if (e.type === 'radio') { if (!document.querySelector(`[name="${e.name}"]:checked`)) out.push(t.slice(0, 50)); return; }
        if (e.type === 'checkbox') { if (/consent_given\]$/.test(e.name) && !e.checked) out.push('privacy consent'); return; }
        if (e.type === 'file') return;   // Teamtailor uploads in the background and empties the input; checked separately
        if (!String(e.value || '').trim()) out.push((t || e.name).replace(/\s+/g, ' ').slice(0, 50));
      });
      return [...new Set(out)]; }""")


def apply_one(pg: Page, job: str, live: bool) -> dict:
    res = {"job": job, "live": live, "company": re.match(r"https://([a-z0-9-]+)\.teamtailor", job).group(1)}
    pg.goto(job, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(4000)
    dismiss_cookies(pg)
    h = pg.locator("h1:visible")
    res["title"] = h.first.inner_text().strip().split("\n")[0][:100] if h.count() else ""
    log(f"=== {res['company']} | {res['title']} | {job[:90]}")
    res["location"] = G.job_location_from_page(pg)
    india = G.set_job_location(res["location"])   # outside India the answers.json "abroad" answers apply
    log(f"  job location: {res['location'] or '(not on page - treated as India)'}{'' if india else ' -> abroad answers'}")
    if not pg.locator("input[name='candidate[email]']").count():
        btn = pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"^\s*apply( (now|for this job))?\s*$", re.I))
        if not btn.count():
            res["status"] = "skipped"; res["error"] = "no application form (posting closed / external apply)"; return res
        btn.first.click(); pg.wait_for_timeout(3500)
    if not pg.locator("input[name='candidate[email]']").count():
        res["status"] = "skipped"; res["error"] = "application form not found"; shot(pg, "no_form"); return res
    cap = G.captcha_present(pg)
    if cap:
        res["status"] = "captcha"; res["captcha"] = cap; log("  captcha, skipped:", cap); return res

    try:   # the form opens in a drawer that slides in: wait until its fields are visible
        pg.wait_for_selector("input[name='candidate[email]']:visible", timeout=15000)
    except Exception:
        btn = pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"^\s*apply( (now|for this job))?\s*$", re.I))
        if btn.count():
            btn.first.click(); pg.wait_for_timeout(4000)
    jobline = f"{res['title']} | {res['company']}"
    # 2026-12-11: some forms keep the personal fields locked until the screening questions are answered
    for q in pg.evaluate(QUESTIONS):
        if q["value"]:
            continue
        if q["kind"] == "text":
            ans, src = G.answer_text(q["label"], jobline, q["req"])
            if ans:
                fill(pg, f"[name='{q['name']}']", ans[:1500]); log(f"  Q {q['label'][:65]!r} -> {ans[:55]!r} ({src})")
        elif q["kind"] == "select":
            ans, src = G.answer_choice(q["label"], q["options"], jobline, q["req"])
            if ans:
                pg.locator(f"[name='{q['name']}']").select_option(label=ans); log(f"  Q {q['label'][:65]!r} -> {ans!r} ({src})")
        else:
            ans, src = G.answer_choice(q["label"], q["options"], jobline, q["req"], q["kind"])
            if ans:
                box = pg.locator(f"[data-ats-q='{q['key']}'][data-ats-i='{q['options'].index(ans)}']").first
                try:
                    box.check(force=True, timeout=5000)
                except Exception:
                    pg.locator(f"label[for='{box.get_attribute('id')}']").click(timeout=5000)
                log(f"  Q {q['label'][:65]!r} -> {ans!r} ({src})")
    pg.wait_for_timeout(1500)
    fill(pg, "input[name='candidate[first_name]']", A["first_name"])
    fill(pg, "input[name='candidate[last_name]']", A["last_name"])
    fill(pg, "input[name='candidate[email]']", A["email"])
    fill(pg, "input[name='candidate[phone]']", "+91" + G.DIGITS)
    loc = pg.locator("input[name='candidate[location][query]']")
    if loc.count() and not loc.first.input_value().strip():
        loc.first.fill(f"{A['city']}, India")
        pg.wait_for_timeout(1500)
        sug = pg.locator("[role=option]:visible, li[class*=suggest]:visible, ul[role=listbox] li:visible")
        if sug.count():
            sug.first.click()
    rf = pg.locator("#candidate_resume_remote_url, input[type=file][id*=resume]")
    if rf.count():
        rf.first.set_input_files(str(G.CV)); log(f"  CV attached: {G.CV.name}"); pg.wait_for_timeout(4000)
    if pg.locator("textarea[name='candidate[work_history]']").count():
        fill(pg, "textarea[name='candidate[work_history]']", G.experience_summary(jobline))
    cl = pg.locator("textarea[name*='cover_letter']")
    if cl.count():
        fill(pg, "textarea[name*='cover_letter']", G.COVER)
    c = pg.locator("input[type=checkbox][name='candidate[consent_given]']")   # privacy consent only, never marketing
    if c.count() and not c.first.is_checked():
        try:
            c.first.check(force=True, timeout=4000)
        except Exception:
            pg.locator("label[for='candidate_consent_given']").click()
        log("  privacy consent: ticked")
    missing = missing_required(pg)
    if not pg.get_by_text(re.compile(re.escape(G.CV.stem), re.I)).count():
        missing.append("CV (upload not shown)")
    res["missing"] = missing
    shot(pg, f"{res['company']}_filled")
    if missing:
        res["status"] = "needs_review"; log("  NOT submitting - missing:", missing); return res
    if not live:
        res["status"] = "dry_run_ok"; log("  dry run complete; Submit NOT clicked"); return res

    log("  submitting")
    pg.locator("form button[type=submit]:visible, form input[type=submit]:visible").filter(
        has_text=re.compile(r"apply|submit|send", re.I)).last.click()
    for _ in range(30):
        pg.wait_for_timeout(1500)
        if G.captcha_present(pg):
            res["status"] = "captcha_at_submit"; break
        txt = pg.locator("body").inner_text()
        if G.CONFIRM_RE.search(txt) or re.search(r"/(thank|success|applied)", pg.url, re.I):
            res["status"] = "applied"
            res["confirmation"] = (re.search(r".{0,60}(thank|submitted|received|successfully).{0,100}", txt, re.I | re.S) or [""])[0].replace("\n", " ")[:200]
            break
    else:
        res["status"] = "unconfirmed"
    shot(pg, f"{res['company']}_after_submit")
    log(f"  result: {res['status']} {res.get('confirmation', '')}")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", action="append", default=[])
    ap.add_argument("--from-links", action="store_true", help="use ATS/Survey/links_teamtailor.txt")
    ap.add_argument("--links-file", help="file of job URLs, e.g. Teamtailor/data/links_pulled.txt (shared/pull_guest_jobs.py)")
    ap.add_argument("--hard-stop-minutes", type=float, default=0)
    ap.add_argument("--max", type=int, default=10)
    ap.add_argument("--live", action="store_true")
    a = ap.parse_args()
    done = set()
    if RESULTS.exists():
        done = {json.loads(l)["job"].split("?")[0].rstrip("/") for l in RESULTS.read_text(encoding="utf-8").splitlines()
                if json.loads(l).get("status") == "applied"}
    jobs = list(a.job) + ([l.strip() for l in (ATS / "Survey" / "links_teamtailor.txt").read_text().splitlines() if l.strip()]
                          if a.from_links else [])
    if a.links_file:
        a.from_links = True                              # same title check as --from-links
        jobs += [l.strip() for l in Path(a.links_file).read_text().splitlines() if l.strip()]
    jobs = [j for j in dict.fromkeys(jobs) if j.split("?")[0].rstrip("/") not in done]
    log(f"{len(jobs)} candidate job(s), max {a.max}, live={a.live}, logs={RUN_DIR}")
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
        ctx = b.new_context(viewport={"width": 1280, "height": 1000})
        pg = ctx.new_page()
        pg.set_default_timeout(15000)
        t0 = time.time()
        for n, job in enumerate(jobs):
            if sum(r["status"] in ("applied", "dry_run_ok") for r in out) >= a.max:
                break
            if a.hard_stop_minutes and time.time() - t0 > a.hard_stop_minutes * 60:
                log(f"hard stop ({a.hard_stop_minutes:g} min) reached"); break
            if n:
                pause("between_jobs", log)              # human speed between applications
            try:
                if a.from_links and not a.job:
                    pg.goto(job, wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(2500)
                    h = pg.locator("h1:visible")
                    title = h.first.inner_text().strip().split("\n")[0] if h.count() else ""
                    if not G.title_ok(title):
                        log(f"--- skip (title not in apply_title_keywords): {title[:70]}"); continue
                r = apply_one(pg, job, a.live)
            except Exception as e:
                r = {"job": job, "live": a.live, "status": "failed", "error": str(e).splitlines()[0][:200]}
                log("  ERROR:", r["error"]); shot(pg, "error")
            r["finished"] = dt.datetime.now().isoformat(timespec="seconds")
            out.append(r)
            for extra in ctx.pages[1:]:
                extra.close()
        b.close()
    RESULTS.parent.mkdir(exist_ok=True)
    with open(RESULTS, "a", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    log("SUMMARY:", [(r.get("company", ""), (r.get("title") or "")[:40], r["status"]) for r in out])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
