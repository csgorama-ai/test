"""Apply to Eightfold AI career-site jobs (<tenant>.eightfold.ai/careers/apply?pid=...) through the guest form (no account).

    python3 Eightfold/02_Apply_Jobs/apply_eightfold_job.py --job URL                       # dry run: fills, stops before Submit
    python3 Eightfold/02_Apply_Jobs/apply_eightfold_job.py --links-file Eightfold/data/links_pulled.txt --max 10 --live --hard-stop-minutes 45

Browser: Microsoft Edge (Chrome crashed twice on Eightfold pages, 2026-12-12). No screenshots (they crashed Chrome).
Same rules as the other ATS projects: a visible captcha challenge is never solved (invisible reCAPTCHA is only
reported); answers from config/answers.json, then DeepSeek, then the option that keeps the application in
consideration (shared/guest_answers.py); abroad answers outside India; jobs already applied to are never sent twice;
marketing consent is never ticked. Human pace: shared/human.py.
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
from shared.human import pause, think, type_text, check_block, site_blocked, SiteBlocked  # noqa: E402

A = G.A
RESULTS = ROOT / "data" / "apply_results.jsonl"
PULLED = ROOT / "data" / "pulled_jobs.jsonl"
RUN_DIR = ROOT / "logs" / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
RUN_DIR.mkdir(parents=True, exist_ok=True)
OPTIN_RE = re.compile(r"marketing|newsletter|talent (community|network)|job alerts|promotional|sms|whatsapp", re.I)
CONSENT_RE = re.compile(r"i have read|consent|acknowledge|agree|certify|confirm|understand", re.I)
CONFIRM_RE = re.compile(r"application (has been |was )?(submitted|received)|thank you for (applying|your (application|interest))|"
                        r"successfully (applied|submitted)|we.ve received your application", re.I)


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(RUN_DIR / "run.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def host_of(url: str) -> str:
    return re.sub(r"https?://([^/]+).*", r"\1", url)


def challenge_visible(pg: Page) -> list[str]:
    """A captcha challenge shown to the user (reCAPTCHA bframe / hCaptcha / Turnstile). The invisible reCAPTCHA
    anchor that Eightfold always loads is not a challenge."""
    out = []
    for fr in pg.frames:
        if re.search(r"recaptcha/api2/bframe|hcaptcha\.com/.*(challenge|frame)|challenges\.cloudflare", fr.url, re.I):
            try:
                bb = fr.frame_element().bounding_box()
                if bb and bb["width"] > 60 and bb["height"] > 60:
                    out.append(fr.url[:70])
            except Exception:
                pass
    return out


# every form control with the question text found by climbing the DOM (Eightfold labels say only "Select")
FIELDS = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const qtext = e => {
    let b = e.parentElement;
    for (let k = 0; k < 9 && b; k++, b = b.parentElement) {
      const lines = (b.innerText || '').split('\n').map(s => s.trim())
        .filter(s => s.length > 3 && !/^(select|select date|\*|required|yes|no)$/i.test(s) && !/^\d+ match(es)? found\.?$/i.test(s));
      if (lines.length) return lines[0];
    }
    return '';
  };
  return [...document.querySelectorAll('input, textarea')].filter(e => e.type === 'file' || vis(e) ||
           (e.type === 'checkbox' && e.parentElement && vis(e.parentElement))).map((e, i) => {
    e.setAttribute('data-ef', String(i));
    const lab = (e.labels && e.labels[0] && e.labels[0].innerText) || e.getAttribute('aria-label') || e.placeholder || '';
    const combo = e.getAttribute('role') === 'combobox' || e.getAttribute('aria-haspopup') === 'listbox' || /^input-\d+$/.test(e.id);
    const grp = e.type === 'checkbox' ? (e.id || '').replace(/-[^-]*-\d+$/, '') : '';
    return {i, type: e.type, id: e.id, label: lab.replace(/\s+/g, ' ').trim().slice(0, 300), combo,
            q: (combo || e.type === 'checkbox') ? qtext(e).slice(0, 400) : '', group: grp,
            req: e.required || e.getAttribute('aria-required') === 'true',
            value: e.type === 'checkbox' ? (e.checked ? 'checked' : '') : (e.value || '')};
  });
}"""


def el(pg: Page, f: dict):
    return pg.locator(f"[data-ef='{f['i']}']").first


def combo_options(pg: Page, f: dict, typed: str = "") -> list[str]:
    loc = el(pg, f)
    loc.scroll_into_view_if_needed(timeout=5000)
    think()
    loc.click(timeout=8000)
    if typed:
        loc.press_sequentially(typed, delay=90)
    pg.wait_for_timeout(1200)
    return pg.evaluate("() => [...document.querySelectorAll('[role=option]')].filter(o => o.getBoundingClientRect().height > 0)"
                       ".map(o => o.innerText.trim())")


def combo_pick(pg: Page, option: str) -> bool:
    opt = pg.locator("[role=option]:visible").filter(has_text=re.compile(rf"^\s*{re.escape(option)}\s*$", re.I))
    if not opt.count():
        return False
    think()
    opt.first.click(timeout=6000)
    pg.wait_for_timeout(700)
    return True


def fill_text(pg: Page, f: dict, val: str) -> bool:
    if not val or (f["value"] or "").strip():
        return bool((f["value"] or "").strip())
    try:
        loc = el(pg, f)
        loc.scroll_into_view_if_needed(timeout=5000)
        think()
        type_text(loc, val) if len(val) <= 120 else loc.fill(val)
        return True
    except Exception as e:
        log(f"  could not fill {f['label'][:40]!r}: {str(e).splitlines()[0][:80]}")
        return False


def clear_overlays(pg: Page):
    """Cookie banners / dialogs that cover the form: log them, then close (decline non-essential cookies first)."""
    info = pg.evaluate("""() => { const x = window.innerWidth / 2, y = window.innerHeight / 2;
        const top = document.elementFromPoint(x, y);
        const dlg = [...document.querySelectorAll('[role=dialog], [aria-modal=true], #onetrust-banner-sdk, [class*=cookie], [class*=modal]')]
          .filter(e => e.getBoundingClientRect().height > 30).map(e => (e.innerText || '').trim().slice(0, 120));
        return {top: top ? top.tagName + '.' + String(top.className).slice(0, 60) : '', dialogs: dlg.slice(0, 4)}; }""")
    if info["dialogs"]:
        log("  overlay:", info)
    for t in ("Reject All", "Decline All", "Reject", "Accept All", "Accept", "Got it", "OK", "Close", "Continue", "Skip"):
        b = pg.locator("button:visible, [role=button]:visible").filter(has_text=re.compile(rf"^\s*{re.escape(t)}\s*$", re.I))
        if b.count():
            try:
                think(); b.first.click(timeout=4000); pg.wait_for_timeout(1000); log(f"  closed overlay: {t!r}")
            except Exception:
                pass
    x = pg.locator("[role=dialog] button[aria-label*=close i]:visible, [aria-modal=true] button[aria-label*=close i]:visible")
    if x.count():
        try:
            x.first.click(timeout=4000); pg.wait_for_timeout(800); log("  closed dialog (x)")
        except Exception:
            pass


def fill_form(pg: Page, jobline: str) -> list[str]:
    left = []
    fields = pg.evaluate(FIELDS)
    for f in fields:                                    # 1. CV first (Eightfold parses it and may prefill)
        if f["type"] == "file":
            if not pg.get_by_text(re.compile(re.escape(G.CV.stem), re.I)).count():
                el(pg, f).set_input_files(str(G.CV)); log(f"  CV attached: {G.CV.name}")
                pg.wait_for_timeout(10000)
            break
    clear_overlays(pg)
    fields = pg.evaluate(FIELDS)
    groups_done = set()
    for f in fields:
        lab, q = f["label"], f["q"] or f["label"]
        if f["type"] == "file":
            continue
        if f["type"] == "checkbox":
            if f["group"] and f["group"] in groups_done:
                continue
            members = [g for g in fields if g["type"] == "checkbox" and g["group"] == f["group"]] if f["group"] else [f]
            if len(members) > 1:                        # a choice question shown as checkboxes (e.g. ethnicity)
                groups_done.add(f["group"])
                if any(g["value"] for g in members):
                    continue
                opts = [g["label"] for g in members]
                gq = f["q"] if f["q"] not in opts else ("ethnicity" if re.search(r"ETHNIC", f["group"], re.I) else f["q"])
                ans, src = G.answer_choice(gq, opts, jobline, True, "checkbox")
                if ans in opts:
                    g = members[opts.index(ans)]
                    think(); el(pg, g).check(force=True, timeout=5000)
                    log(f"  Q {gq[:60]!r} -> {ans!r} ({src})")
                elif any(g["req"] for g in members):
                    left.append(gq[:60])
                continue
            if f["value"] or OPTIN_RE.search(lab) or not CONSENT_RE.search(lab):
                continue
            think(); el(pg, f).check(force=True, timeout=5000)
            log(f"  ticked: {lab[:70]!r}")
            continue
        if re.search(r"select date|^date$", lab, re.I) or (f["combo"] is False and re.search(r"declaration", q, re.I) and not f["value"]):
            if (f["value"] or "").strip():
                continue
            try:                                          # declaration / signature date = today, from the date picker
                el(pg, f).scroll_into_view_if_needed(timeout=5000); think(); el(pg, f).click(timeout=8000)
                pg.wait_for_timeout(1000)
                today = pg.locator("button:visible, [role=button]:visible, td:visible").filter(has_text=re.compile(r"^\s*today\s*$", re.I))
                if today.count():
                    think(); today.first.click(timeout=5000); log("  date -> today")
                else:
                    type_text(el(pg, f), dt.date.today().strftime("%m/%d/%Y")); pg.keyboard.press("Enter"); log("  date typed (today)")
                pg.wait_for_timeout(800)
            except Exception as e:
                log(f"  date field failed: {str(e).splitlines()[0][:80]}")
                left.append("date")
            continue
        if f["combo"]:
            if (f["value"] or "").strip():
                continue
            try:
                if re.fullmatch(r"\s*country( code)?\s*", q, re.I) or re.search(r"^country\b", q, re.I):
                    opts = combo_options(pg, f, "India")
                    pick = next((o for o in opts if re.match(r"^india\b", o, re.I)), None)
                elif re.search(r"preferred name", q, re.I):
                    opts = combo_options(pg, f); pick = next((o for o in opts if re.match(r"^\s*no\b", o, re.I)), None)
                    if pick:
                        log(f"  {q[:40]!r} -> {pick!r}")
                elif re.search(r"phone (device )?type|device type", q, re.I):
                    opts = combo_options(pg, f); pick = next((o for o in opts if re.search(r"mobile|cell", o, re.I)), None)
                    if pick:
                        log(f"  {q[:40]!r} -> {pick!r}")
                elif re.search(r"country (phone )?code|^phone$", q, re.I):
                    opts = combo_options(pg, f, "India"); pick = next((o for o in opts if re.search(r"india", o, re.I)), None)
                    if pick:
                        log(f"  {q[:40]!r} -> {pick!r}")
                else:
                    opts = combo_options(pg, f)
                    pick, src = G.answer_choice(q, opts, jobline, f["req"])
                    if pick:
                        log(f"  Q {q[:65]!r} -> {pick!r} ({src})")
                if pick and combo_pick(pg, pick):
                    if re.search(r"country", q, re.I):
                        log(f"  {q[:30]!r} -> {pick!r}")
                else:
                    pg.keyboard.press("Escape")
                    if f["req"]:
                        left.append(q[:70])
            except Exception as e:
                log(f"  dropdown {q[:40]!r} failed: {str(e).splitlines()[0][:80]}")
                if f["req"]:
                    left.append(q[:70])
            continue
        key = f["id"] + " " + lab
        if re.search(r"first ?name", key, re.I):
            fill_text(pg, f, A["first_name"])
        elif re.search(r"last ?name|surname", key, re.I):
            fill_text(pg, f, A["last_name"])
        elif re.search(r"e-?mail", key, re.I):
            fill_text(pg, f, A["email"])
        elif re.search(r"phone", key, re.I) and not re.search(r"code", key, re.I):
            fill_text(pg, f, G.DIGITS)
        elif re.search(r"linkedin", key, re.I):
            fill_text(pg, f, A["linkedin_url"])
        elif not (f["value"] or "").strip() and f["req"]:
            ans, src = G.answer_text(lab, jobline, True)
            if ans and fill_text(pg, f, ans[:1500]):
                log(f"  Q {lab[:65]!r} -> {ans[:50]!r} ({src})")
            else:
                left.append(lab[:70])
    return left


def apply_one(pg: Page, job: str, live: bool, meta: dict) -> dict:
    host = host_of(job)
    pid = (re.search(r"pid=(\d+)|/job/(\d+)", job) or [None])
    pid = next((x for x in pid.groups() if x), "") if hasattr(pid, "groups") else ""
    res = {"job": job, "live": live, "company": host.split(".")[0], "pid": pid}
    if site_blocked(host):
        res.update(status="skipped", error=f"site blocked {site_blocked(host):.0f} more min"); return res
    url = job if "/careers/apply" in job else f"https://{host}/careers/apply?pid={pid}"
    pg.goto(url, wait_until="domcontentloaded", timeout=90000)
    pg.wait_for_timeout(12000)
    clear_overlays(pg)
    body = pg.locator("body").inner_text()
    check_block(body[:3000] if "First Name" not in body else "", host, log)
    if re.search(r"no longer accepting applications|position (has been )?filled|job is closed", body, re.I):
        res.update(status="skipped", error="posting closed"); return res
    res["title"] = meta.get("title") or (pg.locator("h1:visible, h2:visible").first.inner_text().strip()[:100]
                                         if pg.locator("h1:visible, h2:visible").count() else "")
    res["location"] = meta.get("location", "")
    india = G.set_job_location(res["location"])
    log(f"=== {res['company']} | {res['title']} | {res['location'] or '(location unknown - treated as India)'}"
        f"{'' if india else ' -> abroad answers'} | {url[:90]}")
    if challenge_visible(pg):
        res.update(status="captcha", captcha=challenge_visible(pg)); log("  captcha challenge shown, skipped"); return res
    jobline = f"{res['title']} | {res['company']} | {res['location']}"
    left = fill_form(pg, jobline)
    pg.wait_for_timeout(1500)
    left += fill_form(pg, jobline)                     # second pass: fields revealed by earlier answers
    left = list(dict.fromkeys(left))
    errs = [e.strip()[:80] for e in pg.locator("[class*=error]:visible, [role=alert]:visible").all_inner_texts() if e.strip()]
    res["missing"] = left + [f"error: {e}" for e in errs][:5]
    (RUN_DIR / f"form_{pid}.txt").write_text(pg.locator("body").inner_text(), encoding="utf-8")
    if left:
        res["status"] = "needs_review"; log("  NOT submitting - missing:", left); return res
    if not live:
        res["status"] = "dry_run_ok"; log("  dry run complete; Submit NOT clicked"); return res
    btn = pg.locator("button:visible").filter(has_text=re.compile(r"^\s*(submit( application)?|apply)\s*$", re.I))
    if not btn.count():
        res.update(status="needs_review", error="no Submit button"); return res
    log("  submitting")
    think(); btn.last.click()
    for k in range(40):
        pg.wait_for_timeout(1500)
        if challenge_visible(pg):
            res.update(status="captcha_at_submit", captcha=challenge_visible(pg)); break
        txt = pg.locator("body").inner_text()
        if CONFIRM_RE.search(txt) or re.search(r"/apply/success|thank", pg.url, re.I):
            res["status"] = "applied"
            res["confirmation"] = (re.search(r".{0,60}(thank|submitted|received).{0,100}", txt, re.I | re.S) or [""])[0].replace("\n", " ")[:200]
            break
        if k > 6:
            e2 = [e.strip()[:80] for e in pg.locator("[class*=error]:visible, [role=alert]:visible").all_inner_texts() if e.strip()]
            if e2:
                res.update(status="needs_review", missing=[f"error: {e}" for e in e2][:5]); break
    else:
        res["status"] = "unconfirmed"
    log(f"  result: {res['status']} {res.get('confirmation', '')} {res.get('captcha', '')}")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", action="append", default=[], help="job or apply URL (<tenant>.eightfold.ai)")
    ap.add_argument("--links-file")
    ap.add_argument("--hard-stop-minutes", type=float, default=0)
    ap.add_argument("--max", type=int, default=10)
    ap.add_argument("--live", action="store_true")
    a = ap.parse_args()
    done = set()
    if RESULTS.exists():
        for l in RESULTS.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            if r.get("status") == "applied":
                done.add(r.get("pid") or r["job"])
    meta = {}
    if PULLED.exists():
        for l in PULLED.read_text(encoding="utf-8").splitlines():
            r = json.loads(l); meta[str(r.get("pid"))] = r
    jobs = list(a.job) + ([l.strip() for l in Path(a.links_file).read_text().splitlines() if l.strip()] if a.links_file else [])
    pidof = lambda u: (re.search(r"pid=(\d+)|/job/(\d+)", u) or [None, u])
    pidv = lambda u: next((x for x in (pidof(u).groups() if hasattr(pidof(u), "groups") else []) if x), u)
    jobs = [j for j in dict.fromkeys(jobs) if pidv(j) not in done]
    log(f"{len(jobs)} candidate job(s), max {a.max}, live={a.live}, logs={RUN_DIR}")
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=False, timeout=60000)
        ctx = b.new_context(viewport={"width": 1280, "height": 1000})
        pg = ctx.new_page(); pg.set_default_timeout(15000)
        t0 = time.time()
        for n, job in enumerate(jobs):
            if sum(r["status"] in ("applied", "dry_run_ok") for r in out) >= a.max:
                break
            if a.hard_stop_minutes and time.time() - t0 > a.hard_stop_minutes * 60:
                log(f"hard stop ({a.hard_stop_minutes:g} min) reached"); break
            if n:
                pause("between_jobs" if out and out[-1]["status"] in ("applied", "dry_run_ok") else "between_pages", log)
            try:
                r = apply_one(pg, job, a.live, meta.get(pidv(job), {}))
            except SiteBlocked as e:
                r = {"job": job, "live": a.live, "status": "blocked", "error": str(e)[:200]}
            except Exception as e:
                r = {"job": job, "live": a.live, "status": "failed", "error": str(e).splitlines()[0][:200]}
                log("  ERROR:", r["error"])
            r["finished"] = dt.datetime.now().isoformat(timespec="seconds")
            out.append(r)
            RESULTS.parent.mkdir(exist_ok=True)
            with open(RESULTS, "a", encoding="utf-8") as f:   # saved per job: a stop never loses results
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            for extra in ctx.pages[1:]:
                extra.close()
        b.close()
    log("SUMMARY:", [(r.get("company", ""), (r.get("title") or "")[:40], r["status"]) for r in out])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
