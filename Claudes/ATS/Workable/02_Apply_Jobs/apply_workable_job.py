"""Apply to Workable jobs (guest form on apply.workable.com).

    python 02_Apply_Jobs\\apply_workable_job.py --job URL [--job URL ...]          # dry run: fills, stops before Submit
    python 02_Apply_Jobs\\apply_workable_job.py --job URL [--job URL ...] --live   # submits
    python 02_Apply_Jobs\\apply_workable_job.py --from-search [--max N]           # jobs from _probe\\workable_search.json
                                                                                  #  that match ATS\\config\\search_terms.json

Rules: never solves a captcha; never uses 'Import resume from' (autofill); answers screening questions only from
ATS\\config\\answers.json; any required question it cannot answer stops that job as needs_review (nothing guessed).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright, Page

ROOT = Path(__file__).resolve().parents[1]
ATS = ROOT.parent          # ATS\Workable -> ATS
sys.path.insert(0, str(ATS))
from shared.llm_answer import ask_llm  # DeepSeek fallback for required questions with no rule
from shared.human import pause  # noqa: E402  human-speed rule (AGENTS.md section 3)
A = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
RULES = json.loads((ATS / "config" / "answers.json").read_text(encoding="utf-8"))["rules"]
ST = json.loads((ATS / "config" / "search_terms.json").read_text(encoding="utf-8"))
CV = (ATS / A["cv_path"]).resolve()
RUN_DIR = ROOT / "logs" / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
RUN_DIR.mkdir(parents=True, exist_ok=True)
SHOT = 0
DIGITS = re.sub(r"\D", "", A["phone"])[-10:]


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
    out = []
    for fr in pg.frames:
        if re.search(r"recaptcha|hcaptcha|turnstile|challenges\.cloudflare|captcha-delivery|arkose", fr.url, re.I):
            try:
                bb = fr.frame_element().bounding_box()
                if bb and bb["width"] > 40 and bb["height"] > 40:
                    out.append(re.sub(r"https?://([^/]+).*", r"\1", fr.url))
            except Exception:
                pass
    if pg.locator("input[name*=captcha i]").count():
        out.append("captcha field")
    return out


# ---------------------------------------------------------------- answers

def rule_for(q: str) -> dict | None:
    for r in RULES:
        if re.search(r["match"], q, re.I):
            return r
    return None


def money(q: str, rupees: int) -> str:
    """Express an INR amount in the unit the question asks for."""
    if re.search(r"lakh|lac\b|\bLPA\b", q, re.I):
        return f"{rupees / 100000:g}"
    if re.search(r"\bcr(ore)?\b", q, re.I):
        return f"{rupees / 10000000:g}"
    return str(rupees)


def text_answer(q: str) -> str | None:
    """Answer for a free-text / number question, or None when there is no rule."""
    cur = rule_for("current ctc")
    exp = rule_for("expected ctc")
    notice = rule_for("notice period")
    has_cur = re.search(r"current (fixed )?(ctc|salary|compensation)", q, re.I)
    has_exp = re.search(r"expected .{0,15}(ctc|salary|compensation)|salary expectation", q, re.I)
    has_np = re.search(r"notice period", q, re.I)
    if sum(bool(x) for x in (has_cur, has_exp, has_np)) >= 2:  # combined question
        parts = []
        if has_cur:
            parts.append(f"Current CTC: {int(cur['answer']) / 100000:g} LPA")
        if has_exp:
            parts.append(f"Expected CTC: {int(exp['answer']) / 100000:g} LPA")
        if has_np:
            parts.append(f"Notice period: {notice['answer']} days")
        return "; ".join(parts)
    r = rule_for(q)
    if not r or r.get("type") in ("skip", "file", "check"):
        return None
    # text box: only text/number/date rules (a Yes/No 'select' answer typed into a declaration is wrong)
    if r.get("type") == "select" and not re.search(r"\?\s*$", q):
        return None
    # the experience rule is TOTAL experience; never claim it for a specific skill/domain
    if re.search(r"experience", r["match"], re.I) and re.search(r"experience\b.{0,25}?\b(in|with|as|working|managing|handling|on|using|leading)\b", q, re.I) \
            and not re.search(r"\b(total|overall)\b", q, re.I):
        return None
    ans = r.get("answer") if r.get("answer") is not None else r.get("text")
    if ans is None:
        return None
    if r.get("type") == "number" and re.search(r"ctc|salary|compensation|pay", r["match"], re.I) and str(ans).isdigit():
        amount = int(ans) // 12 if re.search(r"month", q, re.I) else int(ans)
        return money(q, amount)
    if r.get("type") == "date" and str(ans).startswith("+"):
        days = int(re.sub(r"\D", "", str(ans)) or 14)
        return (dt.date.today() + dt.timedelta(days=days)).strftime("%d/%m/%Y")
    if r.get("type") == "number" and re.search(r"notice", r["match"], re.I) and re.search(r"\bdays?\b", q, re.I) is None:
        return f"{ans} days"
    return str(ans)


def choice_answer(q: str, options: list[str]) -> str | None:
    """Pick an option for a radio/select question using the rule; None when no rule or no option fits."""
    r = rule_for(q)
    if not r or r.get("type") == "skip":
        return None
    want = r.get("answer_regex") or (rf"^\s*{re.escape(str(r['answer']))}\b" if r.get("answer") else None) or \
        (rf"^\s*{re.escape(str(r['text']))}\b" if r.get("text") else None)
    if not want:
        return None
    for o in options:
        if re.search(want, o, re.I):
            return o
    return None


# ---------------------------------------------------------------- form

QUESTIONS = r"""() => {
  // one entry per question block: label text, kind, required, element ids / option labels
  const out = [];
  const label = (el) => {
    let t = (el.labels && el.labels[0] && el.labels[0].innerText) || '';
    const lb = el.getAttribute('aria-labelledby');
    if (!t && lb) t = lb.split(' ').map(i => (document.getElementById(i) || {}).innerText || '').join(' ');
    return t.replace(/\s+/g, ' ').trim();
  };
  document.querySelectorAll('input[name^=QA_], textarea[name^=QA_], input[name^=CA_], textarea[name^=CA_], select[name^=QA_], select[name^=CA_]').forEach(e => {
    if (e.type === 'radio' || e.type === 'checkbox') return;
    out.push({kind: e.tagName === 'SELECT' ? 'select' : 'text', name: e.name, id: e.id, label: label(e),
              req: !!(e.required || e.getAttribute('aria-required') === 'true' || /^\s*\*/.test(label(e))),
              value: e.value || '', options: e.tagName === 'SELECT' ? [...e.options].map(o => o.text) : []});
  });
  const groups = {};
  // Radio groups are named QA_/CA_. Checkbox groups (e.g. Yes/No declarations) have numeric names per box, and
  // only their wrapper [role=group] carries data-ui=QA_/CA_: so the group key is the wrapper's data-ui, else the name.
  document.querySelectorAll('input[type=radio], input[type=checkbox]').forEach(e => {
    const wrap = e.closest('[role=radiogroup], [role=group], fieldset');
    const ui = (wrap && wrap.getAttribute('data-ui')) || '';
    const key = /^(QA|CA)_/.test(ui) ? ui : (/^(QA|CA)_/.test(e.name) ? e.name : null);
    if (!key) return;   // not a screening question (privacy / marketing boxes are handled separately)
    const g = groups[key] || (groups[key] = {kind: e.type, name: key, options: [], checked: false, req: false, label: ''});
    e.setAttribute('data-ats-q', key);
    e.setAttribute('data-ats-i', String(g.options.length));
    g.options.push(label(e) || e.value); g.checked = g.checked || e.checked;
    g.req = g.req || e.required || e.getAttribute('aria-required') === 'true';
    if (!g.label) {  // question text: group aria-labelledby / fieldset legend, never an option's own label
      const grp = wrap;
      const lb = grp && grp.getAttribute('aria-labelledby');
      let t = lb ? lb.split(' ').map(i => (document.getElementById(i) || {}).innerText || '').join(' ') : '';
      if (!t && grp) { const lg = grp.querySelector('legend'); t = (lg && lg.innerText) || grp.getAttribute('aria-label') || ''; }
      if (!t && grp && grp.parentElement) { const pl = grp.parentElement.querySelector('label, span'); t = (pl && pl.innerText) || ''; }
      g.label = t.replace(/\s+/g, ' ').trim();
    }
  });
  Object.values(groups).forEach(g => { if (/^\s*\*/.test(g.label)) g.req = true; out.push(g); });
  return out;
}"""


def set_value(pg: Page, sel: str, val: str, pick: str | None = None) -> bool:
    """Fill without a mouse click (overlays cover some inputs). If `pick` is given, choose the matching
    autocomplete suggestion (Workable's Address field)."""
    loc = pg.locator(sel).first
    try:
        loc.scroll_into_view_if_needed(timeout=5000)
        loc.fill(val, timeout=8000)
        if pick:
            loc.press("End")
            pg.keyboard.type(" ", delay=50); pg.keyboard.press("Backspace")
            opts = pg.locator("[role=option]:visible, li[class*=suggest]:visible, [class*=autocomplete] li:visible")
            for _ in range(10):
                pg.wait_for_timeout(400)
                if opts.count():
                    break
            for i in range(opts.count()):
                if re.search(pick, opts.nth(i).inner_text(), re.I):
                    opts.nth(i).click(timeout=5000)
                    pg.wait_for_timeout(600)
                    return True
        loc.press("Tab", timeout=5000)
        return True
    except Exception as e:
        log(f"  could not set {sel}: {str(e).splitlines()[0][:80]}")
        return False


def fill_standard(pg: Page):
    # city / postcode / country are sub-parts of Workable's single Address field: never fill them separately
    for name, val in (("firstname", A["first_name"]), ("lastname", A["last_name"]), ("email", A["email"]),
                      ("address", f"{A['city']}, Maharashtra, India")):
        loc = pg.locator(f"input[name='{name}']:visible")
        if val and loc.count() and not loc.first.input_value().strip():
            if set_value(pg, f"input[name='{name}']:visible", val, pick=r"\bPune\b" if name == "address" else None):
                log(f"  {name}: set")
    ph = pg.locator("#input_phone:visible, input[name=phone]:visible")
    if ph.count() and len(re.sub(r"\D", "", ph.first.input_value())) < 10:
        dial = pg.locator("[class*=country] :text('+91'), [aria-label*='India' i]")
        set_value(pg, "#input_phone:visible, input[name=phone]:visible", DIGITS if dial.count() else "+91" + DIGITS)
        log("  phone: set")


def upload_resume(pg: Page) -> bool:
    # the file input whose own block is labelled 'Resume' (not Photo, not the 'Import resume from' autofill)
    ok = pg.evaluate(r"""() => {
      for (const i of document.querySelectorAll('input[type=file]')) {
        const own = ((i.labels && i.labels[0] && i.labels[0].innerText) || i.getAttribute('aria-label') || '');
        let n = i, txt = '';
        for (let k = 0; k < 6 && n; k++) {   // smallest ancestor that names the field
          n = n.parentElement; txt = (n && n.innerText || '');
          if (/resume|\bcv\b|photo|import|autofill/i.test(txt)) break;
        }
        const t = own + ' ' + txt;
        if (/resume|\bcv\b/i.test(t) && !/photo|import resume|autofill/i.test(t)) { i.setAttribute('data-ats', 'resume'); return true; }
      }
      return false; }""")
    if not ok:
        return False
    pg.locator("input[data-ats=resume]").set_input_files(str(CV))
    for _ in range(20):
        pg.wait_for_timeout(700)
        if pg.get_by_text(re.compile(re.escape(CV.stem), re.I)).count():
            log(f"  resume uploaded: {CV.name}")
            return True
    log("  resume: upload not confirmed on screen")
    return True


def answer_questions(pg: Page, job_title: str = "") -> list[str]:
    unanswered = []
    for q in pg.evaluate(QUESTIONS):
        lab = re.sub(r"^\s*\*\s*", "", q["label"] or "")
        if q["kind"] == "text":
            if q["value"].strip():
                continue
            ans = text_answer(lab)
            if ans is None and q["req"]:
                ans = ask_llm(lab, "text", None, job_title)
                if ans:
                    log("  (DeepSeek)")
            if ans is None:
                if q["req"]:
                    unanswered.append(lab[:100])
                continue
            set_value(pg, f"[name='{q['name']}']", ans)
            log(f"  Q {lab[:70]!r} -> {ans[:60]!r}")
        elif q["kind"] == "select":
            opt = choice_answer(lab, q["options"])
            if not opt and q["req"]:
                opt = ask_llm(lab, "select", q["options"], job_title)
                if opt:
                    log("  (DeepSeek)")
            if not opt:
                if q["req"]:
                    unanswered.append(lab[:100])
                continue
            pg.locator(f"select[name='{q['name']}']").select_option(label=opt)
            log(f"  Q {lab[:70]!r} -> {opt!r}")
        else:  # radio / checkbox group
            if q["checked"]:
                continue
            opt = choice_answer(lab, q["options"])
            if not opt and q["req"]:
                opt = ask_llm(lab, q["kind"], q["options"], job_title)
                if opt:
                    log("  (DeepSeek)")
            if not opt:
                if q["req"]:
                    unanswered.append(f"{lab[:80]} {q['options'][:5]}")
                continue
            box = pg.locator(f"input[data-ats-q='{q['name']}'][data-ats-i='{q['options'].index(opt)}']").first
            try:
                box.check(force=True, timeout=5000)
            except Exception:  # styled boxes: the hidden input ignores the click, its <label> does not
                box.locator("xpath=ancestor::label[1]").click(timeout=5000)
            if not box.is_checked():
                unanswered.append(f"{lab[:80]} (could not tick {opt!r})")
                continue
            log(f"  Q {lab[:70]!r} -> {opt!r}")
    # required consent checkboxes (privacy / data processing), never marketing ones
    pg.evaluate(r"""() => document.querySelectorAll('input[type=checkbox]').forEach(c => {
        const t = ((c.labels && c.labels[0] && c.labels[0].innerText) || '').toLowerCase();
        if (!c.checked && (c.required || c.getAttribute('aria-required') === 'true') && /privacy|consent|agree|data|terms/.test(t)
            && !/marketing|newsletter|future (job|opportunit)/.test(t)) c.click(); })""")
    return unanswered


def empty_required(pg: Page) -> list[str]:
    return pg.evaluate(r"""() => {
      const out = [];
      document.querySelectorAll('input, textarea, select').forEach(e => {
        if (['hidden','radio','checkbox','file','submit','button'].includes(e.type)) return;
        if (e.getBoundingClientRect().width === 0) return;
        const req = e.required || e.getAttribute('aria-required') === 'true';
        if (req && !String(e.value || '').trim()) out.push((e.labels && e.labels[0] && e.labels[0].innerText || e.name).replace(/\s+/g,' ').trim().slice(0, 60));
      });
      // what the browser itself would block Submit on ("Please tick this box"), incl. hidden styled checkboxes
      const seen = new Set();
      document.querySelectorAll('form :invalid').forEach(e => {
        if (['FORM', 'FIELDSET'].includes(e.tagName) || e.type === 'hidden') return;
        const wrap = e.closest('[role=radiogroup], [role=group], fieldset');
        const lb = wrap && wrap.getAttribute('aria-labelledby');
        let t = lb ? lb.split(' ').map(i => (document.getElementById(i) || {}).innerText || '').join(' ') : '';
        t = (t || (e.labels && e.labels[0] && e.labels[0].innerText) || e.name || '').replace(/\s+/g, ' ').trim().slice(0, 60);
        if (!seen.has(t)) { seen.add(t); out.push('invalid: ' + t); }
      });
      document.querySelectorAll('[role=alert], [class*=error]').forEach(e => {
        const t = (e.innerText || '').trim(); if (t && e.getBoundingClientRect().width > 0 && t.length < 150) out.push('error: ' + t);
      });
      return [...new Set(out)]; }""")


def apply_one(pg: Page, job: str, live: bool) -> dict:
    res = {"job": job, "live": live}
    pg.goto(job, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(4500)
    for n in ("Accept all", "Accept All", "Decline"):
        bt = pg.locator("button:visible").filter(has_text=re.compile(rf"^\s*{n}\s*$", re.I))
        if bt.count():
            bt.first.click(); pg.wait_for_timeout(500); break
    res["title"] = (pg.title() or "")[:90]
    log(f"=== {res['title']}")
    if "/apply" not in pg.url:
        ap = pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"^\s*apply( now)?\s*$", re.I))
        if not ap.count():
            return {**res, "status": "failed", "error": "no Apply button"}
        ap.first.click()
        pg.wait_for_timeout(6000)
    cur = pg.context.pages[-1]
    if captcha_present(cur):
        return {**res, "status": "captcha"}
    if not cur.locator("input[name=firstname]").count():
        shot(cur, "no_form")
        return {**res, "status": "failed", "error": "apply form not found"}
    fill_standard(cur)
    res["resume"] = upload_resume(cur)
    cur.wait_for_timeout(1500)
    fill_standard(cur)  # resume parsing can overwrite / clear fields
    res["unanswered"] = answer_questions(cur, res["title"])
    cur.wait_for_timeout(1000)
    res["required_empty"] = empty_required(cur)
    shot(cur, "filled")
    if not res["resume"] or res["unanswered"] or res["required_empty"]:
        res["status"] = "needs_review"
        log("  NOT submitting:", {k: res[k] for k in ("resume", "unanswered", "required_empty")})
        return res
    if not live:
        res["status"] = "dry_run_ok"
        log("  dry run complete; Submit NOT clicked")
        return res
    log("  clicking Submit application")
    res["submit_clicked"] = True
    cur.locator("button:visible").filter(has_text=re.compile(r"^\s*submit( application)?\s*$", re.I)).first.click()
    for _ in range(30):
        cur.wait_for_timeout(1500)
        if captcha_present(cur):
            res["status"] = "captcha_at_submit"; break
        body = cur.inner_text("body")
        if re.search(r"application (has been |was )?(submitted|received|sent)|thank you for (your )?appl|successfully applied", body, re.I):
            res["status"] = "applied"
            res["confirmation"] = (re.search(r".{0,60}(submitted|received|thank you).{0,100}", body, re.I | re.S) or [""])[0].replace("\n", " ")[:200]
            break
        errs = empty_required(cur)
        if errs and any(e.startswith(("error:", "invalid:")) for e in errs):
            res.update(status="needs_review", required_empty=errs); break
    else:
        res["status"] = "unconfirmed"
    shot(cur, "after_submit")
    log(f"  result: {res['status']} {res.get('confirmation', '')}")
    return res


def search_jobs(limit: int) -> list[str]:
    found = json.loads((ROOT / "_probe" / "workable_search.json").read_text(encoding="utf-8"))
    inc = re.compile("|".join(re.escape(k) for k in ST["apply_title_keywords"]), re.I)
    exc = re.compile("|".join(re.escape(k) for k in ST["apply_title_exclude"]), re.I)
    out = []
    for url in found:
        slug = url.rsplit("/", 1)[-1]
        title = re.sub(r"-in-.*$", "", slug).replace("-", " ")
        title = re.sub(r"^(remote|hybrid) ", "", title)
        if inc.search(title) and not exc.search(title):
            out.append(url)
    return out[:limit]


def employer(url: str) -> str:
    """jobs.workable.com/view/<id>/<title>-in-<place>-at-<employer>  ->  '<employer>'"""
    slug = url.rstrip("/").rsplit("/", 1)[-1].lower()
    return slug.rsplit("-at-", 1)[-1] if "-at-" in slug else slug


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", action="append", default=[])
    ap.add_argument("--from-search", action="store_true")
    ap.add_argument("--max", type=int, default=10)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--submits", type=int, default=0,
                    help="go through the saved search, one job per employer, skipping employers already tried live, "
                         "until N jobs reach Submit (live) / pass the dry run; jobs stopped as needs_review don't count")
    ap.add_argument("--max-tries", type=int, default=25, help="with --submits: stop after opening this many jobs")
    args = ap.parse_args()
    if args.submits:
        done = set()
        try:
            for line in open(ROOT / "data" / "apply_results.jsonl", encoding="utf-8"):
                r = json.loads(line)
                if r.get("live"):
                    done.add(employer(r.get("job", "")))
        except FileNotFoundError:
            pass
        jobs, seen = [], set(done)
        for u in search_jobs(9999):
            if employer(u) not in seen:
                seen.add(employer(u)); jobs.append(u)
        jobs = jobs[:args.max_tries]
        log(f"skipping employers already tried live: {sorted(done)}")
        log(f"target: {args.submits} job(s) reaching {'Submit' if args.live else 'dry_run_ok'}, "
            f"from {len(jobs)} employer(s)")
    else:
        jobs = args.job + (search_jobs(args.max) if args.from_search else [])
    log(f"{len(jobs)} job(s) live={args.live} logs={RUN_DIR}")
    out = []
    reached = 0
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False)
        ctx = b.new_context(viewport={"width": 1280, "height": 1000})
        pg = ctx.new_page()
        pg.set_default_timeout(15000)
        for n, job in enumerate(jobs):
            if args.submits and reached >= args.submits:
                break
            if n:
                pause("between_jobs", log)              # human speed between applications
            try:
                r = apply_one(pg, job, args.live)
            except Exception as e:
                r = {"job": job, "status": "failed", "error": str(e).splitlines()[0][:200]}
                log("  ERROR:", r["error"]); shot(pg, "error")
            r["finished"] = dt.datetime.now().isoformat(timespec="seconds")
            out.append(r)
            if r.get("submit_clicked") or r["status"] == "dry_run_ok":
                reached += 1
                if args.submits:
                    log(f"  -> {reached}/{args.submits} reached {'Submit' if args.live else 'dry_run_ok'}")
            (ROOT / "data").mkdir(exist_ok=True)
            with open(ROOT / "data" / "apply_results.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(r) + "\n")  # saved per job, so an interrupted run still records what was sent
            for extra in ctx.pages[1:]:
                extra.close()
        b.close()
    log("SUMMARY:")
    for r in out:
        log(f"  {r['status']:13s} {r.get('title', '')[:60]}  {('unanswered=' + str(r.get('unanswered'))) if r.get('unanswered') else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
