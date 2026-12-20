"""Apply to Breezy HR jobs through the guest application form (no account).

    python BreezyHR/02_Apply_Jobs/apply_breezy_job.py --job URL [--job URL ...]        # dry run: fills, stops before Submit
    python BreezyHR/02_Apply_Jobs/apply_breezy_job.py --from-links --max 10 --live      # Survey/links_breezy.txt, submits

Rules (same as the other ATS projects):
* A visible captcha is never solved: that job is skipped. The hidden honeypot field (hp_*) is never touched.
* Identity, CV and cover letter come from ATS/config + ATS/CV. Screening questions: config/answers.json first,
  then DeepSeek (shared/llm_answer.py), then the option that keeps the application in consideration
  (user decision 2026-12-08: getting the application submitted comes first; a small risk is acceptable).
* Jobs already applied to (data/apply_results.jsonl) are never sent twice.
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
ATS = ROOT.parent                               # ATS/BreezyHR -> ATS
sys.path.insert(0, str(ATS))
from shared.llm_answer import ask_llm  # noqa: E402  DeepSeek for questions with no rule
from shared.human import pause, think  # noqa: E402  human-speed rule (AGENTS.md section 3)

A = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
RULES = json.loads((ATS / "config" / "answers.json").read_text(encoding="utf-8"))["rules"]
ST = json.loads((ATS / "config" / "search_terms.json").read_text(encoding="utf-8"))
CV = (ATS / A["cv_path"]).resolve()
COVER = (ATS / "config" / "cover_letter.md").read_text(encoding="utf-8").strip()
RESULTS = ROOT / "data" / "apply_results.jsonl"
RUN_DIR = ROOT / "logs" / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
RUN_DIR.mkdir(parents=True, exist_ok=True)
DIGITS = re.sub(r"\D", "", A["phone"])[-10:]
SHOT = 0
SUMMARY_FALLBACK = ("Programme and delivery leader with 25+ years in technology delivery, GCC set-up and operations, "
                    "portfolio management and building teams across India, Europe, the Middle East and the US. "
                    "Most recently set up and scaled an India Global Capability Centre from 5 to 50 people.")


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
    if pg.locator("input[name*=captcha i]:visible").count():
        out.append("captcha field")
    return out


# ---------------------------------------------------------------- answers (same rules as Workable / Workday)

INDIA = True      # set per job in apply_one(): outside India the rule's "abroad" answers apply


def rule_for(q: str) -> dict | None:
    """answers.json rule, with its 'abroad' answers merged in for jobs outside India
    (authorized to work: Yes India / No abroad; sponsorship: No India / Yes abroad; salary in USD)."""
    for r in RULES:
        if re.search(r["match"], q, re.I):
            return r if INDIA or not r.get("abroad") else {**r, **r["abroad"]}
    return None


def text_answer(q: str) -> str | None:
    r = rule_for(q)
    if not r or r.get("type") in ("skip", "file", "check"):
        return None
    if re.search(r"experience", r["match"], re.I) and re.search(r"experience\b.{0,25}?\b(in|with|as|working|managing|handling|on|using|leading)\b", q, re.I) \
            and not re.search(r"\b(total|overall)\b", q, re.I):
        return None                                  # total-experience rule never answers a skill-specific question
    ans = r.get("answer") if r.get("answer") is not None else r.get("text")
    if ans is None:
        return None
    if r.get("type") == "number" and re.search(r"ctc|salary|compensation|pay", r["match"], re.I) and str(ans).isdigit() and not INDIA:
        return f"USD {int(ans):,}"                   # abroad answers are already in USD
    if r.get("type") == "number" and re.search(r"ctc|salary|compensation|pay", r["match"], re.I) and str(ans).isdigit():
        amount = int(ans) // 12 if re.search(r"month", q, re.I) else int(ans)
        return f"{amount / 100000:g} LPA" if re.search(r"lakh|lac\b|lpa", q, re.I) else f"INR {amount:,}"
    if r.get("type") == "date" and str(ans).startswith("+"):
        return (dt.date.today() + dt.timedelta(days=int(re.sub(r"\D", "", str(ans)) or 14))).strftime("%d/%m/%Y")
    return str(ans)


def choice_answer(q: str, options: list[str]) -> str | None:
    r = rule_for(q)
    if not r or r.get("type") == "skip":
        return None
    want = r.get("answer_regex") or (rf"^\s*{re.escape(str(r['answer']))}\b" if r.get("answer") else None)
    return next((o for o in options if want and re.search(want, o, re.I)), None)


def workauth_pick(options: list[str], india: bool) -> str | None:
    """Work-authorization / sponsorship choice decided from the OPTION text (some forms have no question
    label). Outside India: needs sponsorship, not authorized (user is an Indian citizen). In India: no
    sponsorship needed."""
    o = [x for x in options if x and x.strip()]
    if not any(re.search(r"sponsor|authori[sz]ed to work|work authori[sz]ation|visa|right to work|eligible to work", x, re.I) for x in o):
        return None
    if india:
        pats = [r"^\s*no\b.*sponsor|not (require|need).{0,30}sponsor|without sponsorship", r"^\s*yes\b", r"^\s*no\b"]
    else:
        pats = [r"(will|do|would) require.{0,40}sponsor|need.{0,20}sponsor|require.{0,30}visa",
                r"not (currently )?authori[sz]ed|^\s*no\b"]
    for p in pats:
        for x in o:
            claims_auth = re.search(r"without sponsorship|do not require|don.t require|not require|\b(i )?am (currently )?authori[sz]ed|^\s*yes,? i am authori", x, re.I)
            if re.search(p, x, re.I) and not (not india and claims_auth):
                return x
    return None


_CONFLICT = re.compile(r"related|relative|family|employ(ed|ee) (of|by)|convicted|terminated|non-?compete|sponsor|"
                       r"visa|clearance|restrict|disciplinary", re.I)


def best_option(q: str, options: list[str]) -> str | None:
    """No rule and no DeepSeek answer: the option that keeps the application in consideration."""
    real = [o for o in options if o.strip() and not re.match(r"select|choose|--", o, re.I)]
    if not real:
        return None
    pats = (r"^\s*no\b", r"prefer not|decline") if _CONFLICT.search(q) else (r"^\s*yes\b", r"agree|accept")
    for p in pats:
        for o in real:
            if re.search(p, o, re.I):
                return o
    return real[0]


# ---------------------------------------------------------------- form

QUESTIONS = r"""() => {
  // custom screening questions: inputs named section_<id>_question_<n>; label = text of the block before the inputs
  const out = {}, order = [];
  document.querySelectorAll('[name^=section_][name*=_question_]').forEach(e => {
    const key = e.name;
    if (!out[key]) {
      // question text = the block holding ALL inputs of this question, minus the option labels
      const all = document.querySelectorAll(`[name="${key}"]`);
      let blk = e.parentElement;
      while (blk && [...all].some(x => !blk.contains(x))) blk = blk.parentElement;
      for (let k = 0; k < 2 && blk && (blk.innerText || '').trim().length < 4; k++) blk = blk.parentElement;
      const optText = new Set([...all].map(x => ((x.closest('label') && x.closest('label').innerText) || '').trim()).filter(Boolean));
      const lines = (blk && blk.innerText || '').split('\n').map(s => s.trim()).filter(s => s && !optText.has(s));
      const lab = lines[0] || '';
      out[key] = {name: key, kind: e.type === 'radio' ? 'radio' : e.type === 'checkbox' ? 'checkbox' : (e.tagName === 'SELECT' ? 'select' : 'text'),
                  label: lab.replace(/\s+/g, ' ').trim(), req: false, options: [], value: ''};
      order.push(key);
    }
    const q = out[key];
    q.req = q.req || e.required || e.getAttribute('aria-required') === 'true' || /\*\s*$/.test(q.label);
    if (e.type === 'radio' || e.type === 'checkbox') {
      const l = (e.closest('label') && e.closest('label').innerText) || (e.labels && e.labels[0] && e.labels[0].innerText) || e.value;
      e.setAttribute('data-ats-i', String(q.options.length));
      q.options.push(String(l).trim()); if (e.checked) q.value = 'checked';
    } else if (e.tagName === 'SELECT') {
      q.options = [...e.options].map(o => o.text.trim()); q.value = e.value;
    } else { q.value = e.value; q.multiline = e.tagName === 'TEXTAREA'; }
  });
  return order.map(k => out[k]);
}"""


def fill(pg: Page, sel: str, val: str) -> bool:
    loc = pg.locator(sel)
    if not loc.count() or not val:
        return False
    try:
        el = loc.first
        if el.input_value().strip():
            return True
        el.scroll_into_view_if_needed(timeout=4000)
        el.fill(val, timeout=8000)
        el.press("Tab", timeout=4000)
        return True
    except Exception as e:
        log(f"  could not fill {sel}: {str(e).splitlines()[0][:80]}")
        return False


def experience_summary(job: str) -> str:
    try:
        s = ask_llm("Experience summary: summarise my experience for this application in 2-4 sentences", "text", None, job)
        if s and len(s) > 60:
            return s
    except Exception:
        pass
    return SUMMARY_FALLBACK


def answer_questions(pg: Page, job: str) -> list[str]:
    unanswered = []
    for q in pg.evaluate(QUESTIONS):
        lab = re.sub(r"\s*\*\s*$", "", q["label"] or "")
        if q["kind"] == "text":
            if q["value"].strip():
                continue
            ans = text_answer(lab) or (ask_llm(lab, "text", None, job) if lab else None)
            if not ans and q["req"]:
                ans = "Please see my CV for details; happy to discuss."     # submission first (user decision)
                log(f"  GUESSED text for {lab[:60]!r}")
            if ans:
                fill(pg, f"[name='{q['name']}']", ans[:1500])
                log(f"  Q {lab[:70]!r} -> {ans[:60]!r}")
        elif q["kind"] == "select":
            opt = workauth_pick(q["options"], INDIA) or choice_answer(lab, q["options"]) or ask_llm(lab, "select", q["options"], job) or (best_option(lab, q["options"]) if q["req"] else None)
            if opt:
                pg.locator(f"select[name='{q['name']}']").select_option(label=opt)
                log(f"  Q {lab[:70]!r} -> {opt!r}")
            elif q["req"]:
                unanswered.append(lab[:100])
        else:                                                          # radio / checkbox group
            if q["value"]:
                continue
            opt = workauth_pick(q["options"], INDIA) or choice_answer(lab, q["options"]) or ask_llm(lab, q["kind"], q["options"], job) or (best_option(lab, q["options"]) if q["req"] else None)
            if not opt:
                if q["req"]:
                    unanswered.append(f"{lab[:80]} {q['options'][:5]}")
                continue
            box = pg.locator(f"[name='{q['name']}'][data-ats-i='{q['options'].index(opt)}']").first
            try:
                box.check(force=True, timeout=5000)
            except Exception:
                box.locator("xpath=ancestor::label[1]").click(timeout=5000)
            log(f"  Q {lab[:70]!r} -> {opt!r}")
    return unanswered


def missing_required(pg: Page) -> list[str]:
    return pg.evaluate(r"""() => {
      const out = [];
      document.querySelectorAll('input, textarea, select').forEach(e => {
        if (['hidden','submit','button'].includes(e.type) || /^hp_/.test(e.name)) return;
        const req = e.required || e.getAttribute('aria-required') === 'true';
        if (!req) return;
        if (e.type === 'radio') { if (!document.querySelector(`[name="${e.name}"]:checked`)) out.push(e.name); return; }
        if (e.type === 'checkbox') { if (!e.checked) out.push(e.name || 'checkbox'); return; }
        if (e.type === 'file') { if (!(e.files && e.files.length)) out.push('resume'); return; }
        if (!String(e.value || '').trim()) out.push(e.name || e.placeholder || e.tagName);
      });
      // required Work History / Education sections: need one entry with a company / school name
      const filled = m => [...document.querySelectorAll(`[ng-model="${m}"]`)].some(e => String(e.value || '').trim());
      document.querySelectorAll('h3').forEach(h => {
        const t = (h.innerText || '').trim().replace(/\*$/, '').trim();
        const req = [...h.querySelectorAll('.required')].some(r => r.offsetParent !== null);
        if (!req) return;
        if (/^work history$/i.test(t) && !filled('candidatePosition.company_name')) out.push('Work History (no entry)');
        if (/^education$/i.test(t) && !filled('candidateSchool.school_name')) out.push('Education (no entry)');
      });
      return [...new Set(out)]; }""")


# Breezy's built-in EEO radios (same names on every company form). User's answers (2026-12-07):
# male, Asian, not a veteran, no disability. Values are Breezy's fixed radio values.
EEO_RADIOS = {"gender": ["male"], "race_ethnicity": ["asian"],
              "eeoc.veteran_status": ["false", "no", "not_veteran"],
              "eeoc.disability_status": ["false", "no"], "disability_status": ["false", "no"]}


def fixed_fields(pg: Page, india: bool):
    """EEO radios, required consent boxes and Desired Salary - Breezy fields outside the custom questions."""
    for name, wanted in EEO_RADIOS.items():
        radios = pg.locator(f"input[type=radio][name='{name}']")
        if not radios.count() or pg.locator(f"input[type=radio][name='{name}']:checked").count():
            continue
        vals = [radios.nth(i).get_attribute("value") or "" for i in range(radios.count())]
        pick = next((v for w in wanted for v in vals if v.lower() == w), None)
        if pick is None and "disab" in name:
            pick = next((v for v in vals if re.match(r"(no|false)", v, re.I)), None)
        if pick is None:
            continue
        box = pg.locator(f"input[type=radio][name='{name}'][value='{pick}']").first
        try:
            box.check(force=True, timeout=4000)
        except Exception:
            box.locator("xpath=ancestor::label[1]").click(timeout=4000)
        log(f"  EEO {name}: {pick}")
    # any required consent / privacy / agreement checkbox (gdprAgreement, ccpaAgreement, ...)
    for name in pg.evaluate("""() => [...new Set([...document.querySelectorAll('input[type=checkbox]')]
            .filter(e => (e.required || e.getAttribute('aria-required') === 'true') && !e.checked
                         && /agree|consent|privacy|gdpr|ccpa|terms/i.test(e.name + ' ' + (e.closest('label, div')||{}).innerText))
            .map(e => e.name).filter(Boolean))]"""):
        box = pg.locator(f"input[type=checkbox][name='{name}']").first
        try:
            box.check(force=True, timeout=4000)
        except Exception:
            box.locator("xpath=ancestor::label[1]").click(timeout=4000)
        log(f"  {name}: ticked")
    sal = pg.locator("input[name=cSalary]")
    if sal.count() and not (sal.first.input_value() or "").strip():
        r = rule_for("desired salary") or {}
        amount = str(r.get("answer", "8000000")) if india else str((r.get("abroad") or {}).get("answer", "100000"))
        cur = re.compile(r"indian rupee|\bINR\b|₹", re.I) if india else re.compile(r"^US Dollar", re.I)
        sel = sal.first.locator("xpath=ancestor::*[.//select][1]//select").first
        if sel.count():
            opt = next((o for o in sel.locator("option").all_inner_texts() if cur.search(o.strip())), None)
            if opt:
                sel.select_option(label=opt)
        fill(pg, "input[name=cSalary]", amount)
        log(f"  desired salary: {amount} ({'INR' if india else 'USD'})")


def _mmyyyy_to_date(s: str) -> str:
    """'042023' -> '2023-04-01' (value format of <input type=date>)."""
    s = re.sub(r"\D", "", s or "")
    return f"{s[2:6]}-{s[:2]}-01" if len(s) == 6 else ""


def section_required(pg: Page, title: str) -> bool:
    return pg.evaluate("""t => [...document.querySelectorAll('h3')].some(h => h.innerText.trim().replace(/\\*$/, '').trim().toLowerCase() === t
                         && [...h.querySelectorAll('.required')].some(r => r.offsetParent !== null))""", title.lower())


def fill_history(pg: Page):
    """Breezy's inline Work History / Education entries (Add Position / Add Education, no Save step).
    One entry each from applicant.json, only when the section is required and still empty."""
    J, E = A["latest_job"], A["education"]
    sections = (("work history", "Add Position", "candidatePosition", {
                    "company_name": J["company"], "title": J["title"], "summary": J["description"],
                    "date_start": _mmyyyy_to_date(J["from"]), "date_end": _mmyyyy_to_date(J["to"])}),
                ("education", "Add Education", "candidateSchool", {
                    "school_name": E["school"], "field_of_study": E["field"],
                    "summary": "PGDM (MBA equivalent), " + E["field"],
                    "date_start": f"{E['from_year']}-06-01", "date_end": f"{E['to_year']}-04-01"}))
    # Breezy parses the CV into entries; some come out without a company / school name and block Submit
    # ("A response is required"). Delete those (last first, so indexes stay valid).
    for model, key, delete_fn in (("candidatePosition", "company_name", "deletePosition"),
                                  ("candidateSchool", "school_name", "deleteEducation")):
        names = pg.locator(f"[ng-model='{model}.{key}']")
        dels = pg.locator(f"a[ng-click*='{delete_fn}']")
        if names.count() <= 1 or names.count() != dels.count():
            continue                                    # keep a lone entry; unsure mapping -> leave as is
        removed = 0
        for i in reversed(range(names.count())):
            if not (names.nth(i).input_value() or "").strip():
                dels.nth(i).click(); pg.wait_for_timeout(300); removed += 1
        if removed:
            log(f"  {model}: removed {removed} parsed entr{'y' if removed == 1 else 'ies'} without {key}")
    for el in pg.locator("[ng-model='candidateSchool.field_of_study']").all():
        if not (el.input_value() or "").strip():
            el.fill(E["field"])
    for title, add_text, model, values in sections:
        if not section_required(pg, title):
            continue
        first = pg.locator(f"[ng-model='{model}.{next(iter(values))}']")
        if first.count() and (first.first.input_value() or "").strip():
            continue                                    # already has an entry (e.g. parsed from the CV)
        if not first.count():
            pg.locator("a:visible, button:visible").filter(has_text=add_text).first.click()
            pg.wait_for_timeout(800)
        for field, val in values.items():
            el = pg.locator(f"[ng-model='{model}.{field}']").first
            if el.count() and val:
                el.fill(val)
        log(f"  {title}: 1 entry added")


def apply_one(pg: Page, job: str, live: bool) -> dict:
    res = {"job": job, "live": live}
    pg.goto(job, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(3500)
    h = pg.locator("h1:visible, h2:visible")
    res["title"] = h.first.inner_text().strip().split("\n")[0][:100] if h.count() else ""
    res["company"] = re.match(r"https://([a-z0-9-]+)\.breezy", job).group(1)
    log(f"=== {res['company']} | {res['title']} | {job[:90]}")
    btn = pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"apply to position|^\s*apply( now)?\s*$", re.I))
    if not btn.count() and not pg.url.rstrip("/").endswith("/apply"):
        res["status"] = "skipped"; res["error"] = "no Apply button (posting closed?)"; return res
    if btn.count():
        btn.first.click()
    pg.wait_for_selector("input[name=cName], input[name=cEmail]", timeout=20000)
    pg.wait_for_timeout(1500)
    cap = captcha_present(pg)
    if cap:
        res["status"] = "captcha"; res["captcha"] = cap; log("  captcha on the form, skipped:", cap); return res

    # resume first: Breezy may prefill fields / work history from it
    pg.locator("input[name=cResume]").set_input_files(str(CV))
    log(f"  resume attached: {CV.name}")
    pg.wait_for_timeout(8000)
    fill(pg, "input[name=cName]", f"{A['first_name']} {A['last_name']}")
    fill(pg, "input[name=cEmail]", A["email"])
    fill(pg, "input[name=cPhoneNumber]", "+91 " + DIGITS)
    fill(pg, "input[name=cAddress]", f"{A['city']}, Maharashtra, India")
    loc = pg.locator("select[name=cLocation]")
    if loc.count():
        opts = [o.strip() for o in loc.first.locator("option").all_inner_texts()]
        pick = next((o for o in opts if re.search(r"india|pune|remote|anywhere", o, re.I)), None) or next((o for o in opts if o and not re.match(r"select", o, re.I)), None)
        if pick:
            loc.first.select_option(label=pick); log(f"  location: {pick}")
    if pg.locator("textarea[name=cSummary]").count():
        fill(pg, "textarea[name=cSummary]", experience_summary(f"{res['title']} | {res['company']}"))
        log("  experience summary: set")
    if pg.locator("textarea[name=cCoverLetter]").count():
        fill(pg, "textarea[name=cCoverLetter]", COVER)
        log("  cover letter: set")
    for c in ("gdprAgreement", "privacyConsent", "consent"):
        box = pg.locator(f"input[type=checkbox][name={c}]")
        if box.count() and not box.first.is_checked():
            try:
                box.first.check(force=True, timeout=4000); log(f"  {c}: ticked")
            except Exception:
                box.first.locator("xpath=ancestor::label[1]").click()
    global INDIA
    head = pg.locator("body").inner_text()[:1500]
    INDIA = bool(re.search(r"\bindia\b|bengaluru|bangalore|pune|mumbai|hyderabad|chennai|gurgaon|noida|delhi", head, re.I))
    log(f"  job location: {'India' if INDIA else 'abroad (abroad answers)'}")
    unanswered = answer_questions(pg, f"{res['title']} | {res['company']}")
    fill_history(pg)
    fixed_fields(pg, india=INDIA)
    missing = missing_required(pg)
    res["unanswered"], res["missing"] = unanswered, missing
    shot(pg, f"{res['company']}_filled")
    if unanswered or missing:
        res["status"] = "needs_review"; log("  NOT submitting - unanswered:", unanswered, "| missing:", missing); return res
    if not live:
        res["status"] = "dry_run_ok"; log("  dry run complete; Submit NOT clicked"); return res

    think()
    log("  clicking Submit Application")
    pg.locator("button:visible, input[type=submit]:visible").filter(has_text=re.compile(r"submit application|^\s*submit\s*$", re.I)).first.click()
    for _ in range(30):
        pg.wait_for_timeout(1500)
        if captcha_present(pg):
            res["status"] = "captcha_at_submit"; break
        txt = pg.locator("body").inner_text()
        if re.search(r"application (has been |was )?(submitted|received|sent)|thank you for (applying|your (application|interest))|successfully applied|we.ve received your application", txt, re.I):
            res["status"] = "applied"
            res["confirmation"] = (re.search(r".{0,60}(thank you|submitted|received|successfully).{0,100}", txt, re.I | re.S) or [""])[0].replace("\n", " ")[:200]
            break
        err = pg.locator("[class*=error]:visible, .alert-danger:visible, [role=alert]:visible").all_inner_texts()
        if err and any(e.strip() for e in err):
            res["status"] = "needs_review"; res["error"] = "; ".join(e.strip() for e in err if e.strip())[:200]; break
    else:
        res["status"] = "unconfirmed"
    shot(pg, f"{res['company']}_after_submit")
    log(f"  result: {res['status']} {res.get('confirmation', res.get('error', ''))}")
    return res


def title_ok(title: str) -> bool:
    t = title.lower()
    inc = [k.lower() for k in ST.get("apply_title_keywords", [])]
    exc = [k.lower() for k in ST.get("apply_title_exclude", [])]
    return (not inc or any(k in t for k in inc)) and not any(k in t for k in exc)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", action="append", default=[])
    ap.add_argument("--from-links", action="store_true", help="use ATS/Survey/links_breezy.txt")
    ap.add_argument("--links-file", help="file of job URLs, e.g. BreezyHR/data/links_pulled.txt (from 01_Pull_Jobs)")
    ap.add_argument("--max", type=int, default=10)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--hard-stop-minutes", type=float, default=0,
                    help="stop between jobs after this many minutes (0 = no limit); results are still saved")
    a = ap.parse_args()
    t0 = time.time()
    done = set()
    if RESULTS.exists():
        for l in RESULTS.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            if r.get("status") == "applied":
                done.add(r["job"].split("?")[0].rstrip("/"))
    jobs = list(a.job)
    if a.from_links:
        jobs += [l.strip() for l in (ATS / "Survey" / "links_breezy.txt").read_text().splitlines() if l.strip()]
    if a.links_file:
        a.from_links = True   # same title check as --from-links
        jobs += [l.strip() for l in Path(a.links_file).read_text().splitlines() if l.strip()]
    jobs = [j for j in dict.fromkeys(jobs) if j.split("?")[0].rstrip("/") not in done]
    log(f"{len(jobs)} candidate job(s), max {a.max}, live={a.live}, logs={RUN_DIR}")
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
        ctx = b.new_context(viewport={"width": 1280, "height": 1000})
        pg = ctx.new_page()
        pg.set_default_timeout(15000)
        for n, job in enumerate(jobs):
            if sum(r["status"] in ("applied", "dry_run_ok") for r in out) >= a.max:
                break
            if a.hard_stop_minutes and time.time() - t0 > a.hard_stop_minutes * 60:
                log(f"hard stop ({a.hard_stop_minutes:g} min) reached"); break
            if n:
                pause("between_pages" if out and out[-1]["status"] == "skipped" else "between_jobs", log)
            try:
                if a.from_links and not a.job:
                    pg.goto(job, wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(2500)
                    h = pg.locator("h1:visible, h2:visible")
                    title = h.first.inner_text().strip().split("\n")[0] if h.count() else ""
                    # some boards put the company name in h1: also accept the title from the URL slug
                    slug_title = re.sub(r"^[0-9a-f]+-", "", job.split("/p/")[-1].split("?")[0]).replace("-", " ")
                    if not title_ok(title) and not title_ok(slug_title):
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
