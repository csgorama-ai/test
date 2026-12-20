"""Apply to one Oracle Recruiting Cloud (ORC) job.

    python 02_Apply_Jobs\\apply_oracle_job.py --job <job url>          # dry run: fills everything, stops before Submit
    python 02_Apply_Jobs\\apply_oracle_job.py --job <job url> --live   # submits

Rules:
- Captchas are never solved. A visible reCAPTCHA challenge stops the job as 'captcha'.
- Submit is only clicked with --live AND when no required field is empty / flagged invalid.
- Applicant details, CV and the Gmail app password come from the Workday project (ATS\\).
- Answers follow ATS\\config\\answers.json; unknown required questions stop the job (needs_review).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright, Page, Locator

ROOT = Path(__file__).resolve().parents[1]
ATS = ROOT.parent          # ATS\<project> -> ATS
sys.path.insert(0, str(ROOT))
from shared.otp import find_code  # noqa: E402

A = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
RULES = json.loads((ATS / "config" / "answers.json").read_text(encoding="utf-8"))["rules"]
CV = (ATS / A["cv_path"]).resolve()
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
    pg.screenshot(path=str(RUN_DIR / f"{SHOT:02d}_{name}.png"), full_page=True)


def challenge_visible(pg: Page) -> bool:
    """True only for a visible reCAPTCHA/hCaptcha challenge (the invisible anchor frame does not count)."""
    for fr in pg.frames:
        u = fr.url.lower()
        if "recaptcha" in u and "bframe" in u or "hcaptcha" in u and "challenge" in u:
            try:
                el = fr.frame_element()
                box = el.bounding_box()
                if box and box["width"] > 50 and box["height"] > 50 and el.is_visible():
                    return True
            except Exception:
                pass
    return False


def rule_for(question: str) -> dict | None:
    for r in RULES:
        if re.search(r["match"], question, re.I):
            return r
    return None


# ---------- widgets ----------

def css_id(i: str) -> str:
    return f'[id="{i}"]'


def cx_select(pg: Page, inp: Locator, typed: str, pick: str, label: str) -> str | None:
    """Type into an ORC cx-select combobox and click the first option matching regex `pick`."""
    inp.scroll_into_view_if_needed()
    inp.click()
    inp.fill("")
    if typed:
        inp.type(typed, delay=95)
    else:
        tid = (inp.get_attribute("id") or "") + "-toggle-button"
        if pg.locator(css_id(tid)).count():
            pg.locator(css_id(tid)).click()
    lb = inp.get_attribute("aria-controls")
    opts = pg.locator(f'{css_id(lb)} [role=option], {css_id(lb)} [role=gridcell], {css_id(lb)} li')
    for _ in range(12):
        pg.wait_for_timeout(500)
        if opts.count():
            break
    texts = [t.strip() for t in opts.all_inner_texts() if t.strip()]
    for idx in range(opts.count()):
        t = (opts.nth(idx).inner_text() or "").strip()
        if t and re.search(pick, t, re.I):
            opts.nth(idx).click()
            pg.wait_for_timeout(900)
            log(f"  {label}: picked {t!r}")
            return t
    log(f"  {label}: no option matched {pick!r}; options seen: {texts[:12]}")
    inp.press("Escape")
    return None


def pills(pg: Page, question_regex: str, answer: str) -> bool:
    groups = pg.locator("ul[role=radiogroup]")
    for g in range(groups.count()):
        grp = groups.nth(g)
        if re.search(question_regex, grp.get_attribute("aria-label") or "", re.I):
            btn = grp.locator("button[role=radio]").filter(has_text=re.compile(rf"^\s*{answer}\s*$", re.I))
            if btn.count():
                btn.first.click()
                pg.wait_for_timeout(500)
                return btn.first.get_attribute("aria-checked") == "true"
    return False


def fill_text(pg: Page, sel: str, val: str, label: str):
    loc = pg.locator(sel)
    if not loc.count() or not val:
        return
    if (loc.first.input_value() or "").strip() == val:
        return
    loc.first.click()
    loc.first.fill(val)
    loc.first.press("Tab")
    log(f"  {label}: set")


def problems(pg: Page) -> list[str]:
    """Required fields that look empty, plus any visible validation errors."""
    return pg.evaluate(r"""() => {
      const out = [];
      document.querySelectorAll('label.input-row__label--required, label:has(.cx-select__label--required)').forEach(l => {
        if (l.getBoundingClientRect().width === 0) return;
        const id = l.getAttribute('for'); const c = id ? document.getElementById(id) : null;
        const name = (l.innerText || '').replace(/\*/g, '').trim().slice(0, 70);
        if (c && 'value' in c && !String(c.value).trim()) out.push('empty: ' + name);
      });
      document.querySelectorAll('ul[role=radiogroup]').forEach(g => {
        const row = g.closest('.input-row'); if (!row || !row.querySelector('.input-row__label--required')) return;
        if (!g.querySelector('[aria-checked=true]')) out.push('unanswered: ' + (g.getAttribute('aria-label') || '').slice(0, 70));
      });
      // profile tiles (Education / Experience ...) that Oracle marks incomplete
      [...document.querySelectorAll('*')].filter(e => e.children.length === 0 && /^\s*Fields to fix/.test(e.textContent || ''))
        .forEach(e => { let n = e; for (let k = 0; k < 4 && n.parentElement; k++) n = n.parentElement;
                        out.push('incomplete entry: ' + (n.innerText || '').replace(/\s+/g, ' ').slice(0, 80)); });
      document.querySelectorAll('.input-row__validation, [id$=-error], [role=alert]').forEach(e => {
        const t = (e.innerText || '').trim(); if (t && e.getBoundingClientRect().width > 0) out.push('error: ' + t.slice(0, 90));
      });
      return [...new Set(out)];
    }""")


# ---------- steps ----------

def authenticate(pg: Page, job_url: str):
    pg.goto(job_url.rstrip("/") + "/apply/email", wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(7000)
    if "/apply/section/" in pg.url:
        return
    # tenant cookie banners (e.g. JPMorgan) can cover the form; decline non-essential cookies
    for name in ("Decline", "Reject All", "Reject"):
        b = pg.locator("button:visible").filter(has_text=re.compile(rf"^\s*{name}\s*$", re.I))
        if b.count():
            b.first.click(); pg.wait_for_timeout(800); break
    pg.locator("input[type=email]:visible").first.click()
    pg.keyboard.type(A["email"], delay=95)          # human speed: key by key
    # terms checkbox: the real input is visually hidden; find it via its 'terms' label and DOM-click it
    ok = pg.evaluate(r"""() => {
      const boxes = [...document.querySelectorAll('input[type=checkbox]')];
      const t = boxes.find(b => b.id === 'legal-disclaimer-checkbox') || boxes.find(b => {
        const l = (b.labels && b.labels[0]) || document.querySelector(`label[for="${b.id}"]`);
        return /terms/i.test((l && l.innerText) || (b.closest('.input-row') || {}).innerText || '');
      });
      if (!t) return false;
      if (!t.checked) t.click();
      return t.checked;
    }""")
    log(f"  terms accepted: {ok}")
    t0 = time.time()
    shot(pg, "email")
    pg.locator("button:has-text('Next'):visible").first.click()
    for _ in range(25):
        pg.wait_for_timeout(1500)
        if "/apply/section/" in pg.url or pg.get_by_text("Confirm Your Identity").count():
            break
    if "/apply/section/" in pg.url:
        return
    if not pg.get_by_text("Confirm Your Identity").count():
        raise RuntimeError("neither the form nor the code screen appeared after the email step")
    log("waiting for the Oracle verification email...")
    code = find_code(t0, timeout=180)
    if not code:
        raise RuntimeError("verification email did not arrive")
    boxes = pg.locator("input:visible:not([type=email]):not([type=checkbox]):not([name*=honey])")
    if boxes.count() >= len(code):
        for i, d in enumerate(code):
            boxes.nth(i).click(); boxes.nth(i).type(d)
    else:
        boxes.first.type(code, delay=110)
    pg.locator("button:visible").filter(has_text=re.compile("verify", re.I)).first.click()
    pg.wait_for_url(re.compile(r"/apply/section/1"), timeout=40000)
    log("verified")


def step1(pg: Page):
    pg.wait_for_timeout(4000)
    fill_text(pg, "input[name=firstName]", A["first_name"], "first name")
    fill_text(pg, "input[name=lastName]", A["last_name"], "last name")
    cc = pg.locator("#country-codes-dropdownphoneNumber")
    if cc.count() and "+91" not in (cc.input_value() or ""):
        # ORC lists '+91 (India)' as pre-selected but never commits it; open the list and click it
        pg.locator('[id="country-codes-dropdownphoneNumber-toggle-button"]').click()
        opt = pg.locator('[id="country-codes-dropdownphoneNumber-listbox"] [role=gridcell]').filter(has_text=re.compile(r"^\s*\+91 \(India\)"))
        opt.first.wait_for(timeout=8000)
        opt.first.click()
        pg.wait_for_timeout(800)
        log(f"  phone country code: {cc.input_value()!r}")
    fill_text(pg, "input[type=tel]", re.sub(r"\D", "", A["phone"])[-10:], "phone number")

    country = pg.locator("input[name=country]")
    for _ in range(20):
        if country.count():
            break
        pg.wait_for_timeout(500)
    if country.count() and not re.search(r"india", country.first.input_value() or "", re.I):
        cx_select(pg, country.first, "India", r"^India$", "country")
        pg.wait_for_timeout(2500)
    fill_text(pg, "input[name=addressLine1]", A.get("address_line1", ""), "address line 1")
    fill_text(pg, "input[name=addressLine2]", A.get("address_line2", ""), "address line 2")

    pin = pg.locator("input[name=postalCode]")
    if pin.count() and not (pin.first.input_value() or "").strip():
        cx_select(pg, pin.first, A["postal_code"], rf"^\s*{re.escape(A['postal_code'])}", "pin code")
    state = pg.locator("input[name=region2]")
    if state.count() and not (state.first.input_value() or "").strip():
        cx_select(pg, state.first, "Maha", A.get("state_regex", "Maharashtra"), "state")
    city = pg.locator("input[name=city]")
    if city.count() and not (city.first.input_value() or "").strip():
        cx_select(pg, city.first, A["city"], rf"^\s*{re.escape(A['city'])}", "city")
    pg.wait_for_timeout(1000)


def step2(pg: Page):
    pg.wait_for_timeout(4000)
    # tag the resume file input (not cover letter / attachment) and upload the CV
    if pg.get_by_text(re.compile(r"remove resume", re.I)).count():
        log("  resume already attached; not uploading again")
        return
    # Only the 'Upload Resume' field of Supporting Documents. Never the 'Import your profile from resume'
    # field at the top of every step: that one parses the CV and rewrites Education/Experience/Skills.
    found = pg.evaluate(r"""() => {
      for (const l of document.querySelectorAll('label')) {
        if (!/^\s*upload resume\s*$/i.test(l.innerText || '')) continue;
        const i = l.htmlFor ? document.getElementById(l.htmlFor) : l.querySelector('input[type=file]');
        if (i && i.type === 'file') { i.setAttribute('data-ats', 'resume'); return true; }
      }
      return false;
    }""")
    if not found:
        raise RuntimeError("resume upload field not found on step 2")
    pg.locator("input[data-ats=resume]").set_input_files(str(CV))
    for _ in range(30):
        pg.wait_for_timeout(1000)
        if pg.get_by_text(CV.name).count() or pg.get_by_text(CV.stem).count():
            log(f"  resume uploaded: {CV.name}")
            break
    else:
        log("  resume: upload not confirmed on screen")


def step3(pg: Page):
    pg.wait_for_timeout(4000)
    when = dt.date.today() + dt.timedelta(days=14)
    day = pg.locator("input[id^=day-earliestAvailableDate]")
    if day.count():
        cx_select(pg, day.first, str(when.day), rf"^0?{when.day}$", "start day")
        cx_select(pg, pg.locator("input[id^=month-earliestAvailableDate]").first, when.strftime("%b"), rf"^{when.strftime('%b')}|^{when.strftime('%B')}|^0?{when.month}$", "start month")
        cx_select(pg, pg.locator("input[id^=year-earliestAvailableDate]").first, str(when.year), rf"^{when.year}$", "start year")

    # Yes/No pill questions: answer only from answers.json rules
    groups = pg.locator("ul[role=radiogroup]")
    unknown = []
    for g in range(groups.count()):
        q = groups.nth(g).get_attribute("aria-label") or ""
        r = rule_for(q)
        ans = r.get("answer") if r else None
        if re.search(r"ex-?Oracle employee", q, re.I):
            ans = "No"  # rule: 'ever been an employee of' -> No
        if not ans:
            unknown.append(q[:90]); continue
        ok = pills(pg, re.escape(q[:60]), ans)
        log(f"  Q: {q[:80]!r} -> {ans} {'OK' if ok else 'NOT SET'}")
    if unknown:
        log("  unanswered (no rule):", unknown)

    gender = pg.locator("input[name*=ORA_GENDER]")
    if gender.count() and not (gender.first.input_value() or "").strip():
        r = rule_for("gender")
        cx_select(pg, gender.first, "", r["answer_regex"], "gender (optional)")

    # marketing opt-ins stay unticked
    pg.evaluate("""() => document.querySelectorAll('#job-alerts-checkbox, input[data-bind*="optIn.isAccepted"]').forEach(c => { if (c.checked) c.click(); })""")
    fill_text(pg, "input[name=fullName]", f"{A['first_name']} {A['last_name']}", "e-signature full name")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()
    result = {"job": args.job, "live": args.live, "started": dt.datetime.now().isoformat(timespec="seconds")}
    log(f"job {args.job}  live={args.live}  logs={RUN_DIR}")

    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
        pg = b.new_page(viewport={"width": 1280, "height": 1000})
        pg.set_default_timeout(15000)
        try:
            authenticate(pg, args.job)
            for n, fn in ((1, step1), (2, step2), (3, step3)):
                log(f"--- step {n}")
                fn(pg)
                issues = problems(pg)
                shot(pg, f"step{n}")
                if issues:
                    log(f"  step {n} issues: {issues}")
                if challenge_visible(pg):
                    result["status"] = "captcha"; raise RuntimeError("captcha challenge shown")
                if n < 3:
                    pg.locator("button.apply-flow-pagination__button:has-text('Next'):visible").first.click()
                    pg.wait_for_url(re.compile(rf"/apply/section/{n+1}"), timeout=20000)

            # final check on all three steps: go back through them? ORC validates all on submit, so check step 3 and rely on submit errors.
            issues = problems(pg)
            if issues:
                result.update(status="needs_review", issues=issues)
                log("NOT submitting, open issues:", issues)
            elif not args.live:
                result["status"] = "dry_run_ok"
                log("dry run complete; Submit NOT clicked")
            else:
                log("clicking Submit")
                pg.locator("button:visible").filter(has_text=re.compile(r"^\s*submit\s*$", re.I)).first.click()
                saw_saving = False
                for _ in range(60):
                    pg.wait_for_timeout(1500)
                    if challenge_visible(pg):
                        result["status"] = "captcha"; break
                    body = pg.inner_text("body")
                    # ORC shows "You're all set, <name>! Creating candidate info / Saving job application info"
                    # while it saves; never judge (or close the browser) until that overlay is gone
                    if re.search(r"creating candidate info|saving job application info", body, re.I):
                        saw_saving = True
                        continue
                    if re.search(r"thank you|application (has been|was) submitted|successfully submitted|you.ve applied|"
                                 r"we received your application|already applied|my applications", body, re.I) \
                            or (saw_saving and "/apply/" not in pg.url):
                        result["status"] = "applied"; break
                    if "/apply/section/" in pg.url and re.search(r"issues? that needs? to be fixed", body, re.I):
                        result.update(status="needs_review", issues=problems(pg)); break
                else:
                    result["status"] = "applied_unconfirmed" if saw_saving else "unconfirmed"
                result["final_url"] = pg.url
                shot(pg, "after_submit")
                log("result:", result["status"], result.get("issues", ""))
                log("page text:", pg.inner_text("body")[:400].replace("\n", " / "))
        except Exception as e:
            result.setdefault("status", "failed")
            result["error"] = str(e).splitlines()[0][:300]
            log("ERROR:", result["error"])
            try:
                shot(pg, "error")
            except Exception:
                pass
        finally:
            pg.wait_for_timeout(2000)
            b.close()

    result["finished"] = dt.datetime.now().isoformat(timespec="seconds")
    (ROOT / "data").mkdir(exist_ok=True)
    with open(ROOT / "data" / "apply_results.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(result) + "\n")
    log("STATUS:", result["status"])
    return 0 if result["status"] in ("applied", "dry_run_ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
