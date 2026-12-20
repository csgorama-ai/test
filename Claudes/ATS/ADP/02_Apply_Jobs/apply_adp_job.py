"""Apply to an ADP Recruiting job (myjobs.adp.com -> recruiting.adp.com).

Flow: job page -> Apply -> email (shared ATS user id) -> one-time security code from Gmail (shared/otp.py)
-> Employer Privacy Policy 'Agree' -> multi-step application on recruiting.adp.com:
   each step: fill known fields (applicant.json), upload CV, answer questions (answers.json rule ->
   DeepSeek -> best option, shared/guest_answers style), EEO = user's answers, then Next.
Never clicks Submit unless --live. Stops with needs_review when a required field stays empty.
Captchas are never solved: a captcha -> status 'captcha', skipped.

Usage: python3 apply_adp_job.py --job URL [--job URL ...] [--from-links] [--max 5] [--live]
Results: ADP/data/apply_results.jsonl; logs + screenshots: ADP/logs/<timestamp>/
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
ATS = ROOT.parent                               # ATS/ADP -> ATS
sys.path.insert(0, str(ATS))
from shared.llm_answer import ask_llm  # noqa: E402  DeepSeek for questions with no rule
from shared.otp import find_code  # noqa: E402
from shared.dns_pin import ADP_HOSTS, chrome_dns_args  # noqa: E402  router DNS workaround
from shared.human import pause, signin_allowed, think  # noqa: E402  human-speed rule (AGENTS.md section 3)

A = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
RULES = json.loads((ATS / "config" / "answers.json").read_text(encoding="utf-8"))["rules"]
ST = json.loads((ATS / "config" / "search_terms.json").read_text(encoding="utf-8"))
CREDS = json.loads((ATS / "data" / "ats_credentials.json").read_text(encoding="utf-8"))
EMAIL = CREDS["user_id"]
CV = (ATS / A["cv_path"]).resolve()
COVER = (ATS / "config" / "cover_letter.md").read_text(encoding="utf-8").strip()
RESULTS = ROOT / "data" / "apply_results.jsonl"
RUN_DIR = ROOT / "logs" / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
RUN_DIR.mkdir(parents=True, exist_ok=True)
DIGITS = re.sub(r"\D", "", A["phone"])[-10:]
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


def captcha_present(pg: Page) -> list[str]:
    found = []
    for sel, name in (("iframe[src*='recaptcha']", "reCAPTCHA"), ("iframe[src*='hcaptcha']", "hCaptcha"),
                      ("iframe[src*='turnstile']", "Turnstile"), (".g-recaptcha", "reCAPTCHA")):
        try:
            if pg.locator(sel).count():
                found.append(name)
        except Exception:
            pass
    return found


# ------------------------------------------------------------------ fields (recruiting.adp.com step pages)
# One snapshot of every visible control with its label, so each step can be filled and logged.
FIELDS_JS = r"""() => {
  const vis = e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
  const labelOf = e => {
    if (e.id) { const l = document.querySelector(`label[for="${CSS.escape(e.id)}"]`); if (l) return l.innerText; }
    const l = e.closest('label'); if (l) return l.innerText;
    let p = e.parentElement;
    for (let i = 0; i < 5 && p; i++, p = p.parentElement) {
      const t = (p.innerText || '').trim();
      if (t && t.length < 400) return t;
    }
    return e.getAttribute('aria-label') || e.name || '';
  };
  const out = [];
  document.querySelectorAll('[data-adp-i]').forEach(e => e.removeAttribute('data-adp-i'));
  document.querySelectorAll('input, select, textarea').forEach((e, i) => {
    if (['hidden', 'submit', 'button', 'image'].includes(e.type) || !vis(e) && e.type !== 'file') return;
    e.setAttribute('data-adp-i', i);
    const box = e.closest('div');
    const req = e.required || e.getAttribute('aria-required') === 'true' ||
                /\*/.test(((box && box.innerText) || '').slice(0, 200));
    out.push({i, tag: e.tagName, type: e.type, name: e.name || '', id: e.id || '',
              label: labelOf(e).replace(/\s+/g, ' ').trim().slice(0, 250), value: e.type === 'checkbox' || e.type === 'radio' ? (e.checked ? 'on' : '') : (e.value || ''),
              req, options: e.tagName === 'SELECT' ? [...e.options].map(o => o.text.trim()) : undefined,
              sel: e.tagName === 'SELECT' ? e.selectedIndex : undefined});
  });
  return out; }"""


INDIA = True      # set per job in apply_one(): outside India the rule's "abroad" answers apply
JOB_HEAD = ""     # title + location block of the job page (sign_in), used for the India / abroad decision


def rule_for(q: str) -> dict | None:
    """answers.json rule for this question, with its 'abroad' answers merged in for jobs outside India
    (e.g. authorized to work: Yes in India / No abroad; sponsorship: No in India / Yes abroad)."""
    for r in RULES:
        try:
            if re.search(r["match"], q, re.I):
                return r if INDIA or not r.get("abroad") else {**r, **r["abroad"]}
        except re.error:
            continue
    return None


def rule_text(q: str, india: bool) -> str | None:
    r = rule_for(q)
    if not r or r.get("type") in ("skip", "file", "check"):
        return None
    if not india and r.get("abroad"):              # 2026-12-13: abroad answers (USD salary ...) were ignored here
        r = {**r, **r["abroad"]}
    ans = r.get("answer") if r.get("answer") is not None else r.get("text")
    if ans is None:
        return None
    if r.get("type") == "date" and str(ans).startswith("+"):
        return (dt.date.today() + dt.timedelta(days=int(re.sub(r"\D", "", str(ans)) or 14))).strftime("%m/%d/%Y")
    return str(ans)


def rule_choice(q: str, options: list[str]) -> str | None:
    r = rule_for(q)
    if not r:
        return None
    rx = r.get("answer_regex") or (rf"^\s*{re.escape(str(r['answer']))}\b" if r.get("answer") not in (None, "") else None)
    if not rx:
        return None
    return next((o for o in options if o and re.search(rx, o, re.I)), None)


def eeo_pick(options: list[str]) -> str | None:
    """User's EEO answers chosen from the OPTIONS themselves (ADP groups several EEO questions in one
    container, so the question text is unreliable): Asian, Male, not a protected veteran, no disability."""
    o = options
    if any(re.search(r"\basian\b", x, re.I) for x in o) and any(re.search(r"\bwhite\b", x, re.I) for x in o):
        return next(x for x in o if re.search(r"\basian\b", x, re.I))
    if any(re.fullmatch(r"\s*male\s*", x, re.I) for x in o) and any(re.search(r"female", x, re.I) for x in o):
        return next(x for x in o if re.fullmatch(r"\s*male\s*", x, re.I))
    if any(re.search(r"protected veteran", x, re.I) for x in o):
        return next((x for x in o if re.search(r"\bnot a protected veteran", x, re.I)), None)
    if any(re.search(r"have a disability", x, re.I) for x in o):
        return next((x for x in o if re.search(r"^\s*no,? i (do not|don.t) have a disability", x, re.I)), None)
    return None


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


def edu_pick(q: str, options: list[str]) -> str | None:
    """Highest education = Master's level (PGDM IIM Lucknow, MBA equivalent; applicant.json degree_regex)."""
    if not re.search(r"education|degree|qualification", q, re.I):
        return None
    for rx in (r"master|post ?grad|mba|pgdm|graduate degree", A["education"].get("degree_regex", "master")):
        hit = next((o for o in options if re.search(rx, o, re.I) and not re.search(r"some |in progress|pursuing", o, re.I)), None)
        if hit:
            return hit
    return None


def best_option(q: str, options: list[str]) -> str | None:
    """Option that maximises the chance of being considered (user decision 2026-12-07)."""
    opts = [o for o in options if o and not re.match(r"^\s*(select|choose|--|please select)", o, re.I)]
    if not opts:
        return None
    ql = q.lower()
    pref = []
    if re.search(r"gender|sex\b", ql):
        pref = [r"^male$", r"\bmale\b"]
    elif re.search(r"race|ethnic", ql):
        pref = [r"asian"]
    elif re.search(r"hispanic|latino", ql):
        pref = [r"^no\b", r"not hispanic"]
    elif re.search(r"veteran", ql):
        pref = [r"not a (protected )?veteran", r"i am not", r"^no\b"]
    elif re.search(r"disab", ql):
        pref = [r"no,? i (do not|don.t) have", r"^no\b"]
    elif re.search(r"sponsor", ql):
        pref = [r"^no\b"]
    elif re.search(r"relative|related|convict|felony|criminal|non-?compete|terminated|dismissed|"
                   r"ever been employed by|previously (been )?(employed|worked)|former employee|worked (for|at) .{0,40} before|"
                   r"current(ly)? (an )?employee of|currently employed (by|at)", ql):
        pref = [r"^no\b"]
    elif re.search(r"^where\b|source|hear about|how did you (find|learn)", ql) and any(re.search(r"linkedin", o, re.I) for o in opts):
        pref = [r"linkedin"]
    elif re.search(r"shift", ql) and any(re.search(r"day|1st|first", o, re.I) for o in opts):
        pref = [r"day shift|1st|first"]
    elif re.search(r"employment type|type of employment|job type", ql) and any(re.search(r"full", o, re.I) for o in opts):
        pref = [r"full[- ]?time"]
    elif re.search(r"agree|acknowledge|consent|certify|confirm|understand", ql):
        pref = [r"agree|acknowledge|accept|^yes\b|i do\b|confirm"]
    else:
        pref = [r"^yes\b", r"willing|able|can\b"]
    for p in pref:
        for o in opts:
            if re.search(p, o, re.I):
                return o
    return opts[0] if len(opts) <= 2 else None


# ------------------------------------------------------------------ sign-in (email + one-time code)
def sign_in(pg: Page, job: str) -> str:
    """Job page -> Apply -> email -> Gmail code -> privacy Agree -> recruiting.adp.com. Returns '' on
    success or a reason."""
    for attempt in range(2):               # the job page renders slowly and sometimes not at all: reload once
        pg.goto(job, wait_until="domcontentloaded", timeout=60000)
        try:
            pg.get_by_role("button", name="Apply", exact=True).first.wait_for(state="visible", timeout=30000)
            break
        except Exception:
            log(f"  Apply button not shown (attempt {attempt + 1})")
    pg.wait_for_timeout(1500)
    body = pg.locator("body").inner_text()
    global JOB_HEAD
    JOB_HEAD = body[:600]
    if re.search(r"problem with the service|no longer (available|accepting)|job (has been )?(closed|filled)", body, re.I) \
            and not pg.get_by_role("button", name="Apply", exact=True).count():
        return "posting closed / not available"
    apply_btn = pg.get_by_role("button", name="Apply", exact=True)
    if not apply_btn.count():
        # signed in + already applied / started: ADP shows another label
        alt = pg.get_by_role("button", name=re.compile(r"^\s*(continue|resume|complete|finish)( (your )?application)?\s*$", re.I))
        if alt.count():
            log("  job page: continuing the saved application")
            apply_btn = alt
        else:
            labels = pg.evaluate("""() => [...document.querySelectorAll('sdf-button, button')].filter(e => e.getClientRects().length)
                        .map(e => (e.innerText || '').trim()).filter(t => t && t.length < 40)""")
            shot(pg, "no_apply")
            if re.search(r"already applied|you applied|application submitted|applied on", body, re.I) or \
                    any(re.fullmatch(r"applied|view application", x, re.I) for x in labels):
                return "already applied"
            return "no Apply button (buttons: " + ", ".join(labels[:8]) + ")"
    apply_btn.first.click()
    pg.wait_for_timeout(7000)
    if "/auth" in pg.url:
        if not signin_allowed("adp.com", log):
            return "sign-in limit reached (human pace) - try later"
        box = pg.locator("input:visible").first
        think()
        box.press_sequentially(EMAIL, delay=90)
        think()
        t0 = time.time()
        pg.get_by_role("button", name="Continue").first.click()
        pg.wait_for_timeout(5000)
        if re.search(r"security code|verification code", pg.locator("body").inner_text(), re.I):
            code = find_code(t0, sender=r"adp", timeout=180)
            if not code:
                return "no ADP security code email within 3 min"
            pg.locator("input:visible").first.fill(code)
            pg.wait_for_timeout(800)
            for name in ("Verify", "Continue", "Submit"):
                b = pg.get_by_role("button", name=name)
                if b.count():
                    b.first.click()
                    break
            log("  signed in with emailed security code")
            pg.wait_for_timeout(8000)
        agree = pg.locator("#accept-button")
        if agree.count():
            agree.first.click()
            log("  employer privacy policy: Agree")
    for _ in range(24):          # recruiting.adp.com: spinner / "Please wait ..."
        pg.wait_for_timeout(5000)
        if "/cx/app" in pg.url and pg.locator("sdf-button").filter(has_text=re.compile(r"^\s*(next|submit)\s*$", re.I)).count():
            return ""                # newer in-site application (sdf components)
        if "recruiting.adp.com" in pg.url and pg.locator("input:visible, select:visible").count() \
                and not pg.get_by_text("Please wait").first.is_visible():
            return ""
    return f"application form did not load ({pg.url[:80]})"


# ------------------------------------------------------------------ step filling
def wait_ready(pg: Page):
    for _ in range(30):
        try:
            if not pg.get_by_text("Please wait", exact=False).first.is_visible():
                return
        except Exception:
            return
        pg.wait_for_timeout(1000)


def set_value(pg: Page, i: int, val: str):
    el = pg.locator(f"[data-adp-i='{i}']").first
    el.click()
    el.fill(val)
    el.press("Tab")


def pick_select(pg: Page, i: int, opt: str):
    pg.locator(f"[data-adp-i='{i}']").first.select_option(label=opt)


KNOWN = [  # (label regex, value)  - contact / address step
    (r"^email", lambda: EMAIL),
    (r"^first name", lambda: A["first_name"]),
    (r"^last name", lambda: A["last_name"]),
    (r"^(mobile |cell |primary )?phone", lambda: DIGITS),
    (r"^((mailing|home|street|residential) )?address( \(?line)? ?1\)?|^street", lambda: A["address_line1"]),
    (r"^((mailing|home|street|residential) )?address( \(?line)? ?2\)?", lambda: A.get("address_line2", "")),
    (r"^city", lambda: A["city"]),
    (r"^zip|^postal|^post ?code|^pin ?code", lambda: A["postal_code"]),   # 'Postcode' once Country = India
    (r"linkedin", lambda: A.get("linkedin_url", "")),
    # follow-up to 'Candidate Source' (where exactly / which site / referral name)
    (r"^where\b|^which (site|website|job board)|^source (detail|name)|^please specify( source)?$|^\W*(if )?other\b", lambda: "LinkedIn"),
    # follow-up to 'Willing to relocate = Yes'
    (r"^if yes,? (what|which) location", lambda: "Anywhere in India" if INDIA else "Willing to relocate to the job location"),
    # follow-up to 'legal right to work = No' on jobs abroad (user is an Indian citizen)
    (r"describe your (work authori[sz]ation|visa|immigration) status|work authori[sz]ation status",
     lambda: "Indian citizen. I would need employer visa sponsorship / a work permit to work in this country."),
]


def _job_is_current() -> bool:
    to = re.sub(r"\D", "", A["latest_job"].get("to", ""))
    if len(to) != 6:
        return True
    return (int(to[2:]), int(to[:2])) >= (dt.date.today().year, dt.date.today().month)


# Employment History step: same labels as the contact step (Address 1, City ...) but about the EMPLOYER
EMP_KNOWN = [
    (r"^employer phone", lambda: "Not available"),
    (r"^address 1", lambda: A["latest_job"].get("location", A["city"])),
    (r"^address 2", lambda: ""),
    (r"^zip|^postal", lambda: ""),
    (r"^start position", lambda: A["latest_job"]["title"]),
    (r"^end position", lambda: A["latest_job"]["title"]),
    (r"^supervisor", lambda: ""),
    (r"^reason for leaving", lambda: rule_text("reason for leaving", INDIA) or
     "Looking for a larger programme / delivery leadership role."),
]
STEP = ""          # title of the step being filled (fill_step uses EMP_KNOWN on Employment History)
SCHOOL = ""        # school name in the Education entry being filled


def _school_place() -> tuple[str, str]:
    """(city, state) of the school in the current Education entry: IIM Lucknow / IIT Kanpur -> Uttar Pradesh."""
    for city, state in (("lucknow", "Uttar Pradesh"), ("kanpur", "Uttar Pradesh"), ("delhi", "Delhi"),
                        ("bombay|mumbai", "Maharashtra"), ("pune", "Maharashtra"), ("bangalore|bengaluru", "Karnataka")):
        if re.search(city, SCHOOL, re.I):
            return city.split("|")[0].title(), state
    return "", ""


EDU_KNOWN = [
    (r"^city", lambda: _school_place()[0] or "Lucknow"),
    (r"^address", lambda: ""),
    (r"^zip|^postal", lambda: ""),
]


def prepare_employment(pg: Page):
    """Remove the 'Previous Employer N' entries ADP parsed from the CV (each needs phone, type, dates...);
    the CV stays attached, and one entry - the latest job - is kept and completed."""
    removed = 0
    for _ in range(15):
        tiles = pg.evaluate("""() => new Set([...document.querySelectorAll('*')].filter(e => e.children.length <= 3
                 && /^previous employer\\s*\\d+$/i.test((e.innerText || '').replace(/\\s+/g, ' ').trim()) && e.getClientRects().length)
                 .map(e => e.innerText.replace(/\\s+/g, ' ').trim().toLowerCase())).size""")
        rm = pg.get_by_text("Remove Last Previous Employer", exact=True)
        if tiles <= 1 or not rm.count() or not rm.first.is_visible():
            break                                   # keep one entry: the latest job
        rm.first.click(timeout=8000)
        pg.wait_for_timeout(1500)
        ok = pg.get_by_role("button", name=re.compile(r"^\s*(ok|yes|remove|confirm)\s*$", re.I))
        if ok.count() and ok.first.is_visible():
            ok.first.click(); pg.wait_for_timeout(1000)
        wait_ready(pg)
        removed += 1
    if removed:
        log(f"  employment: removed {removed} CV-parsed previous employer entr{'y' if removed == 1 else 'ies'}")
    for sdef in pg.evaluate(DIJIT_JS):
        if sdef["label"] == "Type" and re.search(r"please specify", sdef["current"], re.I):
            want = "Current" if _job_is_current() else "Previous"
            dijit_options(pg, sdef["k"])
            if dijit_pick(pg, want):
                log(f"  employment Type -> {want}")


def fill_step(pg: Page, job: str, india: bool) -> list[str]:
    """Fill every visible empty field of the current step. Returns required fields left empty."""
    left = []
    fields = pg.evaluate(FIELDS_JS)
    radios_done = set()
    for f in fields:
        lab = f["label"]
        first_line = lab.split("  ")[0]
        if f["type"] == "file":
            try:
                pg.locator(f"[data-adp-i='{f['i']}']").set_input_files(str(CV))
                log(f"  CV uploaded: {CV.name}")
                pg.wait_for_timeout(6000); wait_ready(pg)
            except Exception as e:
                log("  CV upload failed:", str(e)[:80])
            continue
        if f["tag"] == "SELECT":
            opts = f["options"] or []
            chosen = opts[f["sel"]] if opts and f["sel"] is not None and f["sel"] >= 0 else ""
            if chosen and not re.match(r"^\s*(select|choose|--|please)", chosen, re.I):
                continue                                    # already answered (prefilled or by us)
            if re.search(r"^country", lab, re.I):
                opt = next((o for o in opts if re.fullmatch(r"india", o.strip(), re.I)), None)
            elif re.search(r"^state|province", lab, re.I):
                opt = next((o for o in opts if re.search(A.get("state_regex", "maharashtra"), o, re.I)), None)
            else:
                opt = rule_choice(lab, opts) or workauth_pick(opts, INDIA) or ask_llm(lab, "select", opts, job) or best_option(lab, opts)
            if opt and opt in opts:
                try:
                    pick_select(pg, f["i"], opt); log(f"  select {lab[:60]!r} -> {opt!r}")
                except Exception as e:
                    log("  select failed:", lab[:50], str(e)[:60])
            elif f["req"]:
                left.append(lab[:90])
            continue
        if f["type"] in ("radio", "checkbox"):
            key = f["name"] or lab
            if f["type"] == "radio":
                if key in radios_done:
                    continue
                radios_done.add(key)
                group = [g for g in fields if g["type"] == "radio" and (g["name"] or g["label"]) == key]
                eeo = eeo_pick([g["label"] for g in group])
                if eeo:                                     # always enforce (overrides a saved draft answer)
                    g = group[[x["label"] for x in group].index(eeo)]
                    if not g["value"]:
                        pg.locator(f"[data-adp-i='{g['i']}']").evaluate("e => { e.click(); e.dispatchEvent(new Event('change', {bubbles: true})); }")
                    log(f"  EEO -> {eeo[:50]!r}")
                    continue
                if any(g["value"] for g in group):
                    continue
                # option text = the radio's own label; question = text above the group
                opts = [g["label"] for g in group]
                q = pg.locator(f"[data-adp-i='{f['i']}']").evaluate(
                    "e => { let p = e.closest('fieldset, [role=radiogroup]') || e.parentElement.parentElement.parentElement; return (p.innerText || '').slice(0, 300); }")
                opt = rule_choice(q, opts) or workauth_pick(opts, INDIA) or ask_llm(q, "radio", opts, job) or best_option(q, opts)
                if opt:
                    g = group[opts.index(opt)]
                    try:
                        pg.locator(f"[data-adp-i='{g['i']}']").check(force=True, timeout=5000)
                    except Exception:      # dijit radios: click the input from JavaScript instead
                        pg.locator(f"[data-adp-i='{g['i']}']").evaluate("e => { e.click(); e.dispatchEvent(new Event('change', {bubbles: true})); }")
                    log(f"  radio {q[:60]!r} -> {opt[:40]!r}")
                elif f["req"]:
                    left.append(q[:90])
            else:
                multi = pg.locator(f"[data-adp-i='{f['i']}']").evaluate(
                    "e => { let p = e.parentElement; for (let k = 0; k < 5 && p; k++, p = p.parentElement) { const t = p.innerText || '';"
                    " if (/all that apply|check all|select all/i.test(t)) return t.slice(0, 200); } return ''; }")
                if multi and not f["value"]:
                    if re.search(r"days of the week|days (you are|you're) (willing|available)", multi, re.I) and \
                            re.search(r"^\s*(mon|tue|wed|thu|fri|sat|sun|any|all)", lab, re.I):
                        pg.locator(f"[data-adp-i='{f['i']}']").evaluate("e => { e.click(); e.dispatchEvent(new Event('change', {bubbles: true})); }")
                        log(f"  ticked (days willing to work, all days - user 2026-12-12): {lab[:30]!r}")
                        continue
                    if re.search(r"^\s*(full[- ]?time|day shift|1st shift|first shift|permanent|regular)\b", lab, re.I):
                        pg.locator(f"[data-adp-i='{f['i']}']").evaluate("e => { e.click(); e.dispatchEvent(new Event('change', {bubbles: true})); }")
                        log(f"  ticked (multi-choice): {lab[:50]!r}")
                    continue
                if not f["value"] and not re.search(r"opt out|opt-in|text message|sms", lab, re.I) and \
                        re.search(r"agree|acknowledge|certify|consent|confirm|attest|i have read|^\s*reviewed\b", lab, re.I):
                    pg.locator(f"[data-adp-i='{f['i']}']").check(force=True)
                    log(f"  ticked: {lab[:60]!r}")
            continue
        if (f["value"] or "").strip():
            continue
        f["req"] = f["req"] or "**" in lab              # ADP '**' = required once shown
        if re.match(r"\s*if (yes|no)\b", lab, re.I):
            f["req"] = False    # conditional follow-up: only needed for the other answer; ADP flags it if so
        val = None
        known = (EMP_KNOWN + KNOWN) if re.search(r"employment history", STEP, re.I) else \
                (EDU_KNOWN + KNOWN) if re.search(r"education history", STEP, re.I) else KNOWN
        for rx, fn in known:
            if re.search(rx, first_line.strip(), re.I):
                val = fn(); break
        if val == "":
            continue                                       # deliberately left empty
        if val is None and re.search(r"preferred first name|middle name|alternate phone", lab, re.I):
            continue                                       # optional, leave empty (site asks for blank)
        if val is None:
            val = rule_text(lab, india)
        if val is None and f["req"]:
            val = ask_llm(lab, "text", None, job) or ("Please see my CV for details; happy to discuss."
                                                     if f["tag"] == "TEXTAREA" else None)
        if val:
            try:
                set_value(pg, f["i"], val[:1500]); log(f"  {lab[:60]!r} -> {val[:50]!r}")
            except Exception as e:
                log("  fill failed:", lab[:50], str(e)[:60])
        elif f["req"]:
            left.append(lab[:90])
    return left


# Dojo dijitSelect widgets (Country, State, most dropdown questions): a <table class=dijitSelect> showing
# the current text; click opens a popup menu of <tr role=option> rows.
DIJIT_JS = r"""() => { document.querySelectorAll('[data-adp-sel]').forEach(e => e.removeAttribute('data-adp-sel'));
  return [...document.querySelectorAll('table.dijitSelect')].filter(t => t.getClientRects().length).map((t, k) => {
  t.setAttribute('data-adp-sel', k);
  let p = t.parentElement, lab = '';
  for (let i = 0; i < 6 && p && !lab; i++, p = p.parentElement) {
    // a label that is NOT inside the widget itself (the widget shows its current value)
    const l = [...p.querySelectorAll('label, legend')].find(x => !t.contains(x) && !x.contains(t) && x.innerText.trim());
    if (l) lab = l.innerText;
    else if (i >= 2) lab = (p.innerText || '').replace(t.innerText, '');
  }
  const hid = t.querySelector('input[type=hidden]') || (t.parentElement && t.parentElement.querySelector('input[type=hidden]'));
  return {k, label: lab.replace(/\s+/g, ' ').trim().slice(0, 250), current: t.innerText.replace(/[\u200b\u00a0]/g, ' ').trim(),
          name: hid ? hid.name : '', req: /\*/.test((t.closest('div') || t).innerText.slice(0, 200)) || /\*/.test(lab)}; }); }"""


def dijit_options(pg: Page, k: int) -> list[str]:
    wait_ready(pg)
    el = pg.locator(f"[data-adp-sel='{k}']")
    try:
        el.scroll_into_view_if_needed(timeout=5000)
    except Exception:                      # inside a scrolled panel: scroll from JavaScript
        el.evaluate("e => e.scrollIntoView({block: 'center'})")
    try:
        el.click(timeout=8000)
    except Exception:                      # covered by an overlay / label: force the click
        el.click(force=True, timeout=8000)
    pg.wait_for_timeout(1200)
    return [o.replace("\u200b", "").replace("\u00a0", " ").strip()
            for o in pg.locator(".dijitPopup:visible tr[role=option]").all_inner_texts()]


def dijit_pick(pg: Page, opt: str) -> bool:
    row = pg.locator(".dijitPopup:visible tr[role=option]").filter(
        has_text=re.compile(rf"^\W*{re.escape(opt)}\W*$", re.I)).first
    if not row.count():
        pg.keyboard.press("Escape"); return False
    try:
        row.scroll_into_view_if_needed(timeout=4000)
        row.click(timeout=8000)
    except Exception:                      # long menu: scroll + click from JavaScript
        row.evaluate("e => { e.scrollIntoView({block: 'center'}); e.click(); }")
    pg.wait_for_timeout(1500); wait_ready(pg)
    return True


def fill_dijit_selects(pg: Page, job: str) -> list[str]:
    left = []
    for _ in range(2):              # second pass: State options appear after Country changes
        for s in pg.evaluate(DIJIT_JS):
          try:
              lab, cur = s["label"], s["current"]
              is_country = re.search(r"^country", lab, re.I) or s["name"] == "country"
              is_state = re.search(r"^state|province", lab, re.I) or s["name"] == "state"
              answered = cur and not re.search(r"please specify|select|choose|^-+$", cur, re.I)
              if answered and not is_country and not is_state:
                  # a saved answer is kept unless an answers.json rule / work-authorization check says otherwise
                  opts = dijit_options(pg, s["k"])
                  real = [o for o in opts if not re.search(r"please specify|^-+$", o, re.I)]
                  want = rule_choice(lab, real) or workauth_pick(real, INDIA)
                  if not want and re.search(r"relocate to", lab, re.I) and not INDIA and re.search(r"united states|\bUSA?\b", JOB_HEAD, re.I):
                      want = next((o for o in real if re.search(r"within/to us\b", o, re.I)), None)
                  if want and want.strip().lower() != cur.strip().lower() and dijit_pick(pg, want):
                      log(f"  dropdown {lab[:60]!r}: {cur!r} -> {want!r} (rule)")
                  else:
                      pg.keyboard.press("Escape")
                  continue
              if answered and not is_country:
                  continue
              if answered and is_country and re.fullmatch(r"india", cur, re.I):
                  continue
              opts = dijit_options(pg, s["k"])
              if is_country:
                  opt = next((o for o in opts if re.fullmatch(r"india", o, re.I)), None)
              elif is_state and re.search(r"education history", STEP, re.I):
                  opt = next((o for o in opts if re.fullmatch(_school_place()[1] or "Uttar Pradesh", o, re.I)), None)
              elif is_state:
                  opt = next((o for o in opts if re.search(A.get("state_regex", "maharashtra"), o, re.I)), None)
              elif re.search(r"relocate to", lab, re.I) and not INDIA:
                  region = r"within/to us\b|united states" if re.search(r"united states|\bUSA?\b", JOB_HEAD, re.I) else \
                           r"north america" if re.search(r"canada", JOB_HEAD, re.I) else r"emea|europe" if re.search(
                               r"united kingdom|germany|france|ireland|netherlands|spain|italy|poland|uae|emirates|saudi|qatar", JOB_HEAD, re.I) else r"apac|asia"
                  opt = next((o for o in opts if re.search(region, o, re.I)), None)
              else:
                  real = [o for o in opts if not re.search(r"please specify|^-+$", o, re.I)]
                  opt = edu_pick(lab, real) or rule_choice(lab, real) or workauth_pick(real, INDIA) or ask_llm(lab, "select", real, job) or best_option(lab, real)
              if opt and dijit_pick(pg, opt):
                  log(f"  dropdown {lab[:60]!r} -> {opt!r}")
              else:
                  pg.keyboard.press("Escape")
                  if s["req"]:
                      left.append(lab[:90])
          except Exception as e:
            log(f"  dropdown {s.get('label', '')[:50]!r} failed: {str(e).splitlines()[0][:80]}")
            try:
                pg.keyboard.press("Escape")
            except Exception:
                pass
    return list(dict.fromkeys(left))


FINAL_RE = re.compile(r"click the arrow below to submit|thank you for completing the application", re.I)
CONFIRM_RE = re.compile(r"application complete|thank you for submitting|application (has been |was )?(submitted|received)|"
                        r"successfully (submitted|applied)|thank you for (applying|your (application|interest))|"
                        r"(^|\n)\s*thank you!\s*(\n|$)", re.I)


def confirmation_text(txt: str) -> str:
    m = re.search(r".{0,40}(thank you for submitting|application complete|submitted|received).{0,120}", txt, re.I | re.S)
    return (m.group(0) if m else "").replace("\n", " ").strip()[:200]


def step_title(pg: Page) -> str:
    t = pg.evaluate("""() => { const h = [...document.querySelectorAll('h1,h2,h3,legend,[class*=step][class*=title],[class*=header]')]
                         .filter(e => e.getClientRects().length).map(e => e.innerText.trim()).filter(Boolean);
                         return h.slice(0, 3).join(' / '); }""")
    return (t or pg.locator("body").inner_text()[:80]).replace("\n", " ")[:120]


def nav_button(pg: Page, names: list[str]):
    for n in names:
        b = pg.get_by_role("button", name=re.compile(rf"^\s*{n}\s*$", re.I))
        if b.count() and b.first.is_visible():
            return b.first
        b = pg.locator(f"input[type=button][value='{n}']:visible, input[type=submit][value='{n}']:visible, a:visible:text-is('{n}')")
        if b.count():
            return b.first
    return None


def page_errors(pg: Page) -> list[str]:
    """ADP rejects a step with an 'Errors Found' popup and red-outlined fields. Returns the labels of
    the flagged fields (popup closed), or [] when the step was accepted."""
    if not pg.get_by_text("Errors Found", exact=True).first.is_visible():
        return []
    flagged = pg.evaluate(r"""() => [...document.querySelectorAll('.dijitError, .dijitTextBoxError, [aria-invalid=true]')]
        .filter(e => e.getClientRects().length).map(e => { let p = e.parentElement, t = '';
          for (let i = 0; i < 5 && p && !t; i++, p = p.parentElement) { const l = p.querySelector('label'); if (l) t = l.innerText; }
          return (t || e.id || 'field').replace(/\s+/g, ' ').trim().slice(0, 80); })""")
    close = pg.locator(".dijitDialogCloseIcon:visible").first
    try:
        close.click(timeout=3000) if close.count() else pg.keyboard.press("Escape")
    except Exception:
        pg.keyboard.press("Escape")
    return list(dict.fromkeys(flagged)) or ["Errors Found (field not identified)"]


# ------------------------------------------------------------------ newer flow: myjobs.adp.com/<site>/cx/app
# 'sdf-*' web components (open shadow DOM, which Playwright CSS pierces). Field label = the component's
# name / label attribute or the first line of the text around it; '*' = required.
CX_JS = r"""() => {
  document.querySelectorAll('[data-cx-i]').forEach(e => e.removeAttribute('data-cx-i'));
  const out = [];
  const tags = 'sdf-input, sdf-textarea, sdf-select-simple, sdf-checkbox, sdf-radio-group, sdf-date-picker, sdf-file-upload, input[type=file]';
  [...document.querySelectorAll(tags)].filter(e => e.getClientRects().length || e.type === 'file').forEach((e, i) => {
    if (e.parentElement && e.parentElement.closest('sdf-select-simple, sdf-radio-group')) return;
    e.setAttribute('data-cx-i', i);
    // text around the field, minus the field's own text (a dropdown shows 'Select' / its value)
    const ownText = (e.innerText || '').trim();
    let around = '';
    for (let p = e.parentElement, k = 0; p && k < 5 && !around; p = p.parentElement, k++) {
      const lines = (p.innerText || '').split('\n').map(x => x.trim())
        .filter(x => x && x !== ownText && !/^(select|add response\.?|-)$/i.test(x));
      around = lines[0] || '';
    }
    const nm = e.getAttribute('name') || '';
    const own = e.tagName === 'SDF-RADIO-GROUP' || e.tagName === 'SDF-CHECKBOX' && !e.getAttribute('label')
                ? (e.innerText || '').trim().split('\n')[0] : '';
    // generic names (SINGLE_CHOICE, MULTI_CHOICE ...) are not labels
    // sdf components often render their label inside the shadow root
    const sh = e.shadowRoot && e.shadowRoot.querySelector('label, [part=label], legend');
    const shLabel = sh ? (sh.textContent || '').trim() : '';
    const label = (e.getAttribute('label') || shLabel || own || (/^[A-Z_]+$/.test(nm) ? '' : nm) || around || '').replace(/\s+/g, ' ').trim();
    const req = e.hasAttribute('required') || /\*\s*$/.test(around) || /\*\s*$/.test(label) ||
                (e.className || '').toString().includes('ng-invalid');
    let value = e.value;
    if (value && typeof value === 'object') value = value.label || value.text || value.value || '';
    if (e.tagName === 'SDF-SELECT-SIMPLE') {        // answered = the shown text is not the placeholder
      const shown = ((e.shadowRoot && e.shadowRoot.textContent) || e.innerText || '').replace(shLabel, '').replace(/\s+/g, ' ').trim();
      value = /^(select|-|)/i.test(shown.replace(shLabel, '').trim()) && !value ? '' : (value || '');
    }
    if (e.tagName === 'SDF-CHECKBOX') value = e.checked ? 'on' : '';
    const rbs = e.tagName === 'SDF-RADIO-GROUP' ? [...e.querySelectorAll('sdf-radio-button, sdf-radio')] : [];
    const rbText = r => (r.getAttribute('label') || (r.shadowRoot && r.shadowRoot.textContent) || r.innerText || '').replace(/\s+/g, ' ').trim();
    if (e.tagName === 'SDF-RADIO-GROUP') value = rbs.some(r => r.getAttribute('aria-checked') === 'true' || r.checked) ? 'checked' : '';
    const opts = e.tagName === 'SDF-RADIO-GROUP' ? rbs.map(rbText) : undefined;
    out.push({i, tag: e.tagName, type: e.getAttribute('type') || e.type || '', id: e.id || '', label: label.replace(/\*$/, '').trim().slice(0, 250),
              req, value: value == null || value === 'null' ? '' : String(value), options: opts});
  });
  return out; }"""


def _cx_open(pg: Page, i: int):
    """Open an sdf-select-simple: click its inner trigger (the host element ignores clicks)."""
    host = pg.locator(f"[data-cx-i='{i}']")
    host.scroll_into_view_if_needed(timeout=8000)
    trig = host.locator(".trigger-button").first           # Playwright CSS pierces the open shadow root
    try:
        (trig if trig.count() else host).click(timeout=6000)
    except Exception:                                       # hidden label overlay: force the click
        try:
            (trig if trig.count() else host).click(force=True, timeout=6000)
        except Exception:
            host.evaluate("e => { const t = e.shadowRoot && e.shadowRoot.querySelector('.trigger-button'); (t || e).click(); }")
    pg.wait_for_timeout(1200)
    return host


def _cx_items(host):
    return host.locator("sdf-select-item")


def cx_options(pg: Page, i: int) -> list[str]:
    host = _cx_open(pg, i)
    items = _cx_items(host)
    texts = [(items.nth(k).get_attribute("aria-label") or items.nth(k).inner_text() or "").strip() for k in range(items.count())]
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(400)
    if not texts:                                           # older sdf build: options in the page
        host = _cx_open(pg, i)
        texts = [t.strip() for t in pg.get_by_role("option").all_inner_texts()]
        pg.keyboard.press("Escape")
    return [t for t in texts if t and t != "-"]


def cx_pick(pg: Page, i: int, want_re: str, typed: str = "") -> str | None:
    """Open an sdf-select-simple, optionally type into its filter, click the first option matching want_re."""
    host = _cx_open(pg, i)
    if typed:
        pg.keyboard.type(typed, delay=60)
        pg.wait_for_timeout(1500)
    # 2026-12-13: the visible list may be rendered outside the field / inside shadow roots: find a VISIBLE option
    # anywhere whose text matches and click its screen position with the real mouse (a trusted click)
    hit = pg.evaluate(DEEP_OPT_JS, want_re)
    for _ in range(2):                                      # long lists (Country, State) render a moment later
        if hit:
            break
        pg.wait_for_timeout(1500)
        hit = pg.evaluate(DEEP_OPT_JS, want_re)
    if hit and hit.get("x"):
        think()
        pg.mouse.click(hit["x"], hit["y"])
        pg.wait_for_timeout(1500)
        if _cx_shown(host, hit["text"]):
            log(f"    ({hit['text']!r} picked with a mouse click on the visible list)")
            return hit["text"]
        log(f"    mouse click on visible {hit['text']!r} ({hit.get('tag')}) did not set it; shown {_cx_text(host)[:30]!r}")
    else:
        vis = pg.evaluate(DEEP_VISIBLE_JS)
        log(f"    no visible option matching {want_re!r}; visible list items: {vis[:12]}")
        shot(pg, "dropdown_" + re.sub(r"\W+", "", want_re)[:12])
    for loc in (_cx_items(host), pg.get_by_role("option")):
        n = loc.count()
        for k in range(n):
            el = loc.nth(k)
            t = (el.get_attribute("aria-label") or el.inner_text() or "").strip()
            if t and t != "-" and re.search(want_re, t, re.I):
                # 2026-12-13: Phone Type / Country / State: the options exist but the popup stays hidden ("Element is
                # not visible"), so a Playwright click is refused. Fallbacks, each checked on the field's shown value:
                # real click -> JavaScript click on the option -> keyboard (focus, type, Enter).
                try:
                    el.scroll_into_view_if_needed(timeout=5000)
                    el.click(timeout=6000)
                    how = "click"
                except Exception:
                    try:
                        el.evaluate("e => { e.scrollIntoView({block: 'center'}); e.click(); }")
                        how = "js click"
                    except Exception:
                        how = ""
                pg.wait_for_timeout(1200)
                if _cx_shown(host, t):
                    return t
                pg.keyboard.press("Escape")
                try:
                    trig = host.locator(".trigger-button").first
                    (trig if trig.count() else host).focus()
                    pg.keyboard.press("Enter"); pg.wait_for_timeout(800)
                    pg.keyboard.type(t[:12], delay=80); pg.wait_for_timeout(1200)
                    pg.keyboard.press("Enter"); pg.wait_for_timeout(1200)
                except Exception:
                    pass
                if _cx_shown(host, t):
                    log(f"    ({t!r} set with the keyboard)")
                    return t
                log(f"    option {t!r} found but not set ({how or 'no click'}; keyboard too); shown: {_cx_text(host)[:40]!r}")
                pg.keyboard.press("Escape")
                return None
        if n:
            break
    pg.keyboard.press("Escape")
    return None


DEEP_OPT_JS = r"""(want) => {
  const rx = new RegExp(want, 'i'); const found = [];
  const walk = root => root.querySelectorAll('*').forEach(e => {
    if (e.shadowRoot) walk(e.shadowRoot);
    const role = e.getAttribute && e.getAttribute('role');
    const tag = e.tagName.toLowerCase();
    if (!(role === 'option' || /select-item|option|list-item|menu-item/.test(tag) || tag === 'li')) return;
    const r = e.getBoundingClientRect();
    if (!r.width || !r.height || r.bottom < 0 || r.top > innerHeight) return;
    const txt = (e.getAttribute('aria-label') || e.innerText || e.textContent || '').trim();
    if (txt && txt.length < 60 && rx.test(txt)) found.push({x: r.left + r.width / 2, y: r.top + r.height / 2, text: txt, tag});
  });
  walk(document);
  return found[0] || null; }"""
DEEP_VISIBLE_JS = r"""() => { const out = [];
  const walk = root => root.querySelectorAll('*').forEach(e => { if (e.shadowRoot) walk(e.shadowRoot);
    const role = e.getAttribute && e.getAttribute('role'); const tag = e.tagName.toLowerCase();
    if (!(role === 'option' || role === 'listbox' || /select-item|popup|overlay|listbox/.test(tag))) return;
    const r = e.getBoundingClientRect(); if (!r.width || !r.height) return;
    out.push(tag + (role ? '[' + role + ']' : '') + ':' + (e.innerText || e.textContent || '').trim().slice(0, 25)); });
  walk(document); return out; }"""
def _cx_text(host) -> str:
    """What an sdf-select-simple shows now (its value / label, light or shadow DOM)."""
    try:
        return host.evaluate("""e => { const v = e.value; const s = (v && (v.label || v.text || v.value)) || '';
            const sh = e.shadowRoot ? (e.shadowRoot.querySelector('.trigger-button, [part=trigger]') || {}).textContent || '' : '';
            return String(s || sh || e.innerText || '').replace(/\\s+/g, ' ').trim(); }""")
    except Exception:
        return ""
def _cx_shown(host, want: str) -> bool:
    return want.strip().lower()[:10] in _cx_text(host).lower()
def cx_upload_resume(pg: Page) -> bool:
    """Documents step: 'upload Resume' button -> dialog 'Upload or Drop Resume' -> hidden file input -> Save."""
    btn = pg.locator("sdf-button[aria-label='upload Resume'], sdf-button[aria-label^='upload' i]").first
    if not btn.count() or not btn.is_visible():
        # 2026-12-13 (Auro Hotels): Documents step with an upload ARROW ICON per row (Resume first, required)
        btn = pg.locator("[aria-label*='upload' i]:visible, sdf-icon-button:visible, sdf-button[icon*='upload' i]:visible").first
        if not btn.count():
            return False
    # already attached = the upload field itself shows a file (not just any text on the page)
    shown = pg.evaluate("""() => { const u = document.querySelector('dynamic-form-sdf-upload'); if (!u) return '';
                 let t = ''; const walk = r => r.querySelectorAll('*').forEach(e => { if (e.children.length === 0) t += ' ' + (e.textContent || '');
                 if (e.shadowRoot) walk(e.shadowRoot); }); walk(u); return t; }""")
    if re.search(r"\.(docx?|pdf)\b", shown or "", re.I):
        return True
    ck = pg.locator(".onetrust-close-btn-handler")
    if ck.count() and ck.first.is_visible():
        ck.first.click(timeout=3000)
    try:                                                    # the icon may open the system file picker directly
        with pg.expect_file_chooser(timeout=6000) as fc:
            btn.click(timeout=8000)
        fc.value.set_files(str(CV))
        pg.wait_for_timeout(6000)
        save = pg.locator("sdf-button:visible").filter(has_text=re.compile(r"^\s*save\s*$", re.I))
        if save.count():
            save.first.click(timeout=8000); pg.wait_for_timeout(5000)
        log(f"  CV uploaded (file picker): {CV.name}")
        return True
    except Exception:
        pass
    pg.wait_for_timeout(2000)
    fi = pg.locator("sdf-file-uploader input[type=file], input[type=file]")
    if not fi.count() and re.search(r"\.(docx?|pdf)\b", pg.locator("body").inner_text(), re.I):
        return True
    if not fi.count():
        return False
    fi.last.set_input_files(str(CV))
    pg.wait_for_timeout(5000)
    save = pg.locator("sdf-button:visible").filter(has_text=re.compile(r"^\s*save\s*$", re.I))
    if save.count():
        save.first.click(timeout=8000)
        pg.wait_for_timeout(5000)
    log(f"  CV uploaded: {CV.name}")
    return True


def cx_fill(pg: Page, job: str) -> list[str]:
    left = []
    try:
        cx_upload_resume(pg)
    except Exception as e:
        log("  CV upload failed:", str(e).splitlines()[0][:80])
    for f in pg.evaluate(CX_JS):
        lab, tag = f["label"], f["tag"]
        try:
            if tag == "INPUT" or tag == "SDF-FILE-UPLOAD":
                el = pg.locator(f"[data-cx-i='{f['i']}']")
                inp = el if tag == "INPUT" else el.locator("input[type=file]").first
                if inp.count():
                    inp.set_input_files(str(CV)); log(f"  CV uploaded: {CV.name}")
                    pg.wait_for_timeout(6000)
                continue
            if f["value"]:
                if tag == "SDF-SELECT-SIMPLE" and re.search(r"^country", lab, re.I) and not re.search(r"india", f["value"], re.I):
                    pass                                    # Country must be India
                else:
                    if tag != "SDF-INPUT":
                        log(f"    (already set) {lab[:50]!r} = {str(f['value'])[:30]!r}")
                    continue
            if tag == "SDF-SELECT-SIMPLE":
                if re.search(r"^country", lab, re.I):
                    got = cx_pick(pg, f["i"], r"^india$", "India")
                elif re.search(r"^state|province", lab, re.I):
                    got = cx_pick(pg, f["i"], A.get("state_regex", "maharashtra"), "Mahar")
                elif re.search(r"phone.*type|type$", lab, re.I) or f["id"] in ("field_phoneType",):
                    got = cx_pick(pg, f["i"], r"mobile|cell") if f["id"] == "field_phoneType" else None
                else:
                    opts = cx_options(pg, f["i"])
                    # a question in the application with no answer yet is treated as required (ADP marks it
                    # 'Add response' only after Next)
                    must = f["req"] or bool(re.search(r"\?\s*$", lab))
                    opt = eeo_pick(opts) or edu_pick(lab, opts) or rule_choice(lab, opts) or workauth_pick(opts, INDIA) or \
                        (ask_llm(lab, "select", opts, job) if must else None) or (best_option(lab, opts) if must else None)
                    got = cx_pick(pg, f["i"], rf"^\s*{re.escape(opt)}\s*$") if opt else None
                if got:
                    log(f"  dropdown {lab[:60]!r} -> {got!r}")
                elif f["req"] or re.search(r"\?\s*$", lab):
                    left.append(lab[:90])
            elif tag == "SDF-RADIO-GROUP":
                opts = [o for o in (f["options"] or []) if o]
                opt = eeo_pick(opts) or edu_pick(lab, opts) or rule_choice(lab, opts) or workauth_pick(opts, INDIA) or \
                    ask_llm(lab, "radio", opts, job) or best_option(lab, opts)
                if opt:
                    rb = pg.locator(f"[data-cx-i='{f['i']}']").locator("sdf-radio-button, sdf-radio").nth((f["options"] or []).index(opt))
                    # a real (trusted) click: ADP's Angular form ignores JavaScript clicks
                    ck = pg.locator(".onetrust-close-btn-handler")
                    if ck.count() and ck.first.is_visible():
                        ck.first.click(timeout=3000)
                    rb.scroll_into_view_if_needed(timeout=8000)
                    try:
                        rb.click(timeout=8000)
                    except Exception:
                        rb.click(force=True, timeout=8000)
                    pg.wait_for_timeout(1500)
                    if rb.get_attribute("aria-checked") != "true":
                        rb.focus(); pg.keyboard.press("Space"); pg.wait_for_timeout(1000)
                    log(f"  radio {lab[:60]!r} -> {opt[:40]!r}")
                elif f["req"]:
                    left.append(lab[:90])
            elif tag == "SDF-CHECKBOX":
                if not re.search(r"opt out|sms|text message", lab, re.I) and \
                        re.search(r"agree|acknowledge|certify|consent|confirm|attest|i have read|reviewed|accept", lab, re.I):
                    pg.locator(f"[data-cx-i='{f['i']}']").click(timeout=8000)
                    log(f"  ticked: {lab[:60]!r}")
                elif f["req"]:
                    left.append(lab[:90])
            else:                                            # sdf-input / sdf-textarea / sdf-date-picker
                val = None
                for rx, fn in KNOWN:
                    if re.search(rx, lab, re.I):
                        val = fn(); break
                if val is None and re.search(r"preferred first name|middle name|alternate|secondary", lab, re.I):
                    continue
                if val is None and re.search(r"signature|full name|type your name", lab, re.I):
                    val = f"{A['first_name']} {A['last_name']}"
                if val is None and re.search(r"^date$|today.?s date|signature date", lab, re.I):
                    val = dt.date.today().strftime("%m/%d/%Y")
                if val is None:
                    val = rule_text(lab, INDIA)
                if val is None and f["req"]:
                    val = ask_llm(lab, "text", None, job) or ("Please see my CV for details; happy to discuss."
                                                             if tag == "SDF-TEXTAREA" else None)
                if val:
                    inp = pg.locator(f"[data-cx-i='{f['i']}']").locator("input, textarea").first
                    inp.fill(val[:1500]); inp.press("Tab")
                    log(f"  {lab[:60]!r} -> {val[:50]!r}")
                elif f["req"]:
                    left.append(lab[:90])
        except Exception as e:
            log(f"  could not fill {lab[:50]!r}: {str(e).splitlines()[0][:80]}")
            if f["req"]:
                left.append(lab[:90])
    return list(dict.fromkeys(left))


def cx_apply(pg: Page, res: dict, live: bool) -> dict:
    ck = pg.locator(".onetrust-close-btn-handler, #onetrust-close-btn-handler, #onetrust-accept-btn-handler")
    try:
        if ck.count() and ck.first.is_visible():
            ck.first.click(timeout=5000); log("  cookie banner closed")
    except Exception:
        pass
    last_title, same = None, 0
    for step in range(15):
        pg.wait_for_timeout(2500)
        title = pg.evaluate("""() => { const h = [...document.querySelectorAll('h1, h2, h3, [role=heading]')].filter(e => e.getClientRects().length)
                                 .map(e => e.innerText.trim()).filter(t => t && t.length < 80); return h.slice(0, 2).join(' / '); }""")
        title = title or pg.evaluate("""() => { const t = document.body.innerText.match(/Step \\d+ of \\d+\\s*\\n\\s*([^\\n]+)/); return t ? t[0].replace(/\\s+/g, ' ') : ''; }""")
        # 2026-12-13: newer ADP forms show no heading the script can read (title ''), so the step is recognised by its
        # left-menu step name + field labels; an empty title alone no longer counts as "does not advance"
        cur_step = pg.evaluate("""() => { const t = [...document.querySelectorAll('[aria-current=step], [aria-current=true], .active, .selected')]
                   .map(e => (e.innerText || '').trim()).filter(x => x && x.length < 60); return t[0] || ''; }""")
        labels = "|".join(f["label"][:40] for f in pg.evaluate(CX_JS))[:400]
        key = f"{title}|{cur_step}|{labels}"
        title = title or cur_step
        log(f"  -- cx step {step + 1}: {title}")
        same = same + 1 if key == last_title else 0
        last_title = key
        if same >= 2:
            res.update(status="needs_review", error="step does not advance (unanswered field?)", step=title)
            shot(pg, "cx_stuck"); log("  step does not advance - stopping"); return res
        prev, stable = None, 0
        for _ in range(16):          # questions appear one after another, each a moment after the last answer
            left = cx_fill(pg, f"{res.get('title', '')} | {res['company']}")
            pg.wait_for_timeout(3000)
            snap = [(f["label"][:60], f["value"]) for f in pg.evaluate(CX_JS)]
            stable = stable + 1 if snap == prev else 0
            if stable >= 1 and not any(not v for _, v in snap if _):
                break                                        # unchanged twice and nothing left empty
            if stable >= 2:
                break
            prev = snap
        shot(pg, f"cx_step{step + 1}")
        body = pg.locator("body").inner_text()
        if CONFIRM_RE.search(body):
            res["status"] = "applied"; res["confirmation"] = confirmation_text(body)
            log("  result: applied", res["confirmation"][:100]); return res
        if left:
            res.update(status="needs_review", missing=left, step=title); log("  NOT continuing - required left empty:", left); return res
        btn_submit = pg.locator("sdf-button:visible").filter(has_text=re.compile(r"^\s*submit( application)?\s*$", re.I))
        btn_next = pg.locator("sdf-button:visible").filter(has_text=re.compile(r"^\s*(next|continue)\s*$", re.I))
        if btn_submit.count():
            if not live:
                res.update(status="dry_run_ok", step=title); log("  dry run: reached Submit, NOT clicked"); return res
            btn_submit.first.click(); log("  clicking Submit")
            for _ in range(30):
                pg.wait_for_timeout(2000)
                txt = pg.locator("body").inner_text()
                if CONFIRM_RE.search(txt):
                    res["status"] = "applied"; res["confirmation"] = confirmation_text(txt)
                    shot(pg, "confirmation"); log("  result: applied", res["confirmation"][:100]); return res
                if captcha_present(pg):
                    res["status"] = "captcha_at_submit"; return res
            res["status"] = "unconfirmed"; shot(pg, "after_submit"); return res
        if not btn_next.count():
            res.update(status="needs_review", error="no Next/Submit button", step=title); return res
        # on the LAST wizard step, 'Next' submits the application
        # ADP adds wizard steps as you go, so 'last step' = the signature / consent page (its Next submits)
        last = bool(re.search(r"electronic signature|signature notice|consent|review and submit",
                              pg.locator("body").inner_text()[:2500], re.I)) and \
            not pg.locator("sdf-button:visible").filter(has_text=re.compile(r"^\s*previous\s*$", re.I)).count() == 0 and \
            bool(re.search(r"signature|consent", title or "", re.I) or
                 pg.get_by_text(re.compile(r"I agree to the above|Electronic Signature Notice", re.I)).count())
        if last and not live:
            res.update(status="dry_run_ok", step=title); log("  dry run: last step reached, final Next NOT clicked"); return res
        think()
        btn_next.first.click()
        pause("between_steps")
        if last:
            log("  clicking Next on the last step (= submit)")
        pg.wait_for_timeout(5000)
        txt = pg.locator("body").inner_text()
        if CONFIRM_RE.search(txt):
            res["status"] = "applied"; res["confirmation"] = confirmation_text(txt)
            shot(pg, "confirmation"); log("  result: applied", res["confirmation"][:100]); return res
        if re.search(r"fix the errors below", pg.locator("body").inner_text(), re.I):
            bad = pg.evaluate("""() => [...document.querySelectorAll('[data-cx-i]')].filter(e => e.getAttribute('state') === 'error'
                     || e.getAttribute('aria-invalid') === 'true' || e.hasAttribute('invalid')).map(e => e.getAttribute('name') || e.getAttribute('label') || e.id)""")
            res.update(status="needs_review", error="ADP: fix the errors: " + ", ".join(bad)[:200], step=title)
            log("  step rejected:", bad[:5]); shot(pg, "cx_rejected"); return res
    res.update(status="needs_review", error="more than 15 steps"); return res


def apply_one(pg: Page, job: str, live: bool) -> dict:
    res = {"job": job, "live": live, "company": (re.search(r"adp\.com/([^/]+)/", job) or [None, ""])[1]}
    why = sign_in(pg, job)
    if why:
        res["status"] = "applied" if why == "already applied" else "skipped" if re.search(r"closed|no Apply", why) else "failed"
        res["error"] = why; log("  ", why); return res
    cap = captcha_present(pg)
    if cap:
        res["status"] = "captcha"; res["captcha"] = cap; return res
    global INDIA
    # decided from the JOB page (title + location), never from the form (its Country field says India)
    india = INDIA = bool(re.search(r"\bindia\b|bengaluru|bangalore|pune|mumbai|hyderabad|chennai|gurgaon|noida|delhi", JOB_HEAD, re.I))
    res["title"] = next((l.strip() for l in JOB_HEAD.split("\n")[2:6] if len(l.strip()) > 3 and not re.match(r"#|back$|sign in", l.strip(), re.I)), "")
    log(f"  job location: {'India' if india else 'abroad (abroad answers)'} | {res['title'][:60]}")
    if "/cx/app" in pg.url:
        log("  newer ADP application (cx/app)")
        return cx_apply(pg, res, live)
    # ADP resumes at the last step reached: go back to step 1 so every step (EEO included) is re-checked
    # (the step bar scrolls sideways, so the '1.' tab is clicked from JavaScript)
    tab1 = pg.evaluate("""() => { const t = [...document.querySelectorAll('*')].find(e => e.children.length <= 2
                 && /^\\s*1\\.\\s+\\S/.test(e.innerText || '') && (e.innerText || '').length < 60 && e.getClientRects().length);
                 if (!t) return ''; t.click(); return t.innerText.trim(); }""")
    if tab1:
        pg.wait_for_timeout(4000); wait_ready(pg)
        log(f"  restarted at step 1 ({tab1[:40]})")
    seen = []
    for step in range(15):
        wait_ready(pg)
        title = step_title(pg)
        log(f"  -- step {step + 1}: {title}")
        if re.search(r"^\s*(thank you|application complete)", title or "", re.I):
            body = pg.locator("body").inner_text()
            res["status"] = "applied"; res["confirmation"] = confirmation_text(body) or title
            shot(pg, "confirmation"); log("  result: applied", (res["confirmation"] or "")[:100]); return res
        jobctx = f"{res.get('title', '')} | {res['company']}"
        # questions can appear one after another (Preliminary Questions: answering one shows the next),
        # so fill until the set of fields stops changing
        global STEP
        STEP = title
        if re.search(r"employment history", title, re.I):
            prepare_employment(pg)
        if re.search(r"education history", title, re.I):
            global SCHOOL
            SCHOOL = pg.evaluate("""() => { const i = [...document.querySelectorAll('input')].find(e => e.getClientRects().length
                        && /school|institution|college|university/i.test((e.closest('div') && e.closest('div').parentElement || e).innerText.slice(0, 80)));
                        return i ? i.value : ''; }""") or A["education"]["school"]
            log(f"  education entry: {SCHOOL[:60]}")
        prev = None
        for _ in range(14):
            left = fill_dijit_selects(pg, jobctx)      # Country first: it reloads State
            left += fill_step(pg, jobctx, india)
            pg.wait_for_timeout(1500); wait_ready(pg)
            snap = [(f["label"][:60], f["value"]) for f in pg.evaluate(FIELDS_JS)]
            if snap == prev:
                break
            prev = snap
        pg.evaluate("""() => document.querySelectorAll('*').forEach(e => { if (e.scrollHeight > e.clientHeight + 50
                       && /auto|scroll/.test(getComputedStyle(e).overflowY)) e.scrollTop = e.scrollHeight; })""")
        pg.wait_for_timeout(800)
        shot(pg, f"step{step + 1}")
        submit = nav_button(pg, ["Submit", "Submit Application", "Finish"])
        nxt = nav_button(pg, ["Next", "Continue", "Save and Continue", "Save & Continue", "Save and Next"])
        if nxt is None and pg.locator(".appGo:visible").count():
            nxt = pg.locator(".appGo:visible").last         # ADP's round arrow 'next' button (right of 'back')
        if left:
            res.update(status="needs_review", missing=left, step=title); log("  NOT continuing - required left empty:", left); return res
        body = pg.locator("body").inner_text()
        if CONFIRM_RE.search(body):
            res["status"] = "applied"; res["confirmation"] = confirmation_text(body)
            log("  result: applied", res["confirmation"][:100]); return res
        # ADP's final page: "Click the ARROW below to submit your information" - the arrow IS the submit
        if FINAL_RE.search(body) and nxt is not None:
            submit, nxt = nxt, None
        if submit and not nxt:
            if not live:
                res.update(status="dry_run_ok", step=title); log("  dry run: reached Submit, NOT clicked"); return res
            submit.click(); log("  clicking Submit")
            for _ in range(30):
                pg.wait_for_timeout(2000)
                txt = pg.locator("body").inner_text()
                if CONFIRM_RE.search(txt):
                    res["status"] = "applied"
                    res["confirmation"] = confirmation_text(txt)
                    shot(pg, "confirmation"); log("  result: applied", res["confirmation"][:100]); return res
                if captcha_present(pg):
                    res["status"] = "captcha_at_submit"; return res
            res["status"] = "unconfirmed"; shot(pg, "after_submit"); return res
        if not nxt:
            res.update(status="needs_review", error="no Next/Submit button", step=title); return res
        think()
        nxt.click()
        pause("between_steps")
        wait_ready(pg)
        errs = page_errors(pg)
        if errs:
            res.update(status="needs_review", error="; ".join(errs)[:250], step=title); log("  step rejected:", errs[:3]); shot(pg, "rejected"); return res
        seen.append(title)
    res.update(status="needs_review", error="more than 15 steps"); return res


def title_ok(title: str) -> bool:
    t = title.lower()
    inc = [k.lower() for k in ST.get("apply_title_keywords", [])]
    exc = [k.lower() for k in ST.get("apply_title_exclude", [])]
    return (not inc or any(k in t for k in inc)) and not any(k in t for k in exc)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", action="append", default=[])
    ap.add_argument("--from-links", action="store_true", help="use ATS/Survey/links_adp.txt")
    ap.add_argument("--links-file")
    ap.add_argument("--max", type=int, default=5)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--retry", action="store_true", help="also jobs already marked applied (ADP said incomplete)")
    ap.add_argument("--hard-stop-minutes", type=float, default=0, help="stop starting new jobs after N minutes (0 = no limit)")
    a = ap.parse_args()
    done = set()
    if RESULTS.exists():
        for l in RESULTS.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            if r.get("status") == "applied":
                done.add(r["job"])
    jobs = list(a.job)
    if a.from_links:
        jobs += [l.strip() for l in (ATS / "Survey" / "links_adp.txt").read_text().splitlines() if l.strip()]
    if a.links_file:
        jobs += [l.strip() for l in Path(a.links_file).read_text().splitlines() if l.strip()]
    jobs = [j for j in dict.fromkeys(jobs) if a.retry or j not in done]
    log(f"{len(jobs)} candidate job(s), max {a.max}, live={a.live}, logs={RUN_DIR}")
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False, timeout=60000, args=chrome_dns_args(ADP_HOSTS))
        ctx = b.new_context(viewport={"width": 1280, "height": 1000})
        pg = ctx.new_page()
        pg.set_default_timeout(15000)
        t_start = time.time()
        for n, job in enumerate(jobs):
            if sum(r["status"] in ("applied", "dry_run_ok") for r in out) >= a.max:
                break
            if a.hard_stop_minutes and time.time() - t_start > a.hard_stop_minutes * 60:
                log(f"hard stop: {a.hard_stop_minutes:.0f} min reached - remaining jobs stay for the next run"); break
            if n:
                pause("between_jobs", log)              # human speed between applications
            log(f"=== {job}")
            try:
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
    log("SUMMARY:", [(r.get("company", ""), r["status"], r.get("error", "")[:60]) for r in out])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
