"""Apply to one SAP SuccessFactors (classic career site) job.

    python 02_Apply_Jobs\\apply_sf_job.py --job <careers job url>          # register/sign in, fill, stop before Apply/Submit
    python 02_Apply_Jobs\\apply_sf_job.py --job <careers job url> --live   # also submits

Rules:
- Captchas are never solved; a visible captcha stops the job.
- One user id + one password for every ATS (Workday project's data\\ats_credentials.json); this site is recorded there.
- Applicant details, CV and answers come from ATS\\. Unknown required questions stop the job (needs_review).
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, Page

ROOT = Path(__file__).resolve().parents[1]
ATS = ROOT.parent          # ATS\<project> -> ATS
A = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
RULES = json.loads((ATS / "config" / "answers.json").read_text(encoding="utf-8"))["rules"]
CV = (ATS / A["cv_path"]).resolve()

# Workday project's credential helpers (loaded by path to avoid a package-name clash)
_spec = importlib.util.spec_from_file_location("ats_common", ATS / "shared" / "common.py")
C = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(C)

RUN_DIR = ROOT / "logs" / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
RUN_DIR.mkdir(parents=True, exist_ok=True)
SHOT = 0

FIELDS = r"""() => [...document.querySelectorAll('input,select,textarea')]
  .filter(e => e.type === 'file' || e.getBoundingClientRect().width > 0)
  .map(e => { const l = e.labels && e.labels[0] ? e.labels[0].innerText.trim() : '';
     const v = e.type === 'checkbox' || e.type === 'radio' ? (e.checked ? 'checked' : '') :
               e.tagName === 'SELECT' ? (e.options[e.selectedIndex] || {}).text : e.value;
     return {tag: e.tagName, type: e.type || '', id: e.id || '', name: e.name || '',
             label: (l || e.getAttribute('aria-label') || e.title || e.placeholder || '').replace(/\s+/g,' ').trim().slice(0, 90),
             req: !!(e.required || e.getAttribute('aria-required') === 'true' || /\*/.test(l)), value: String(v || '').slice(0, 40)}; })"""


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


def captcha_visible(pg: Page) -> bool:
    for fr in pg.frames:
        if re.search(r"recaptcha.*bframe|hcaptcha.*challenge|challenges\.cloudflare|captcha-delivery", fr.url, re.I):
            try:
                el = fr.frame_element()
                bb = el.bounding_box()
                if bb and bb["width"] > 50 and bb["height"] > 50:
                    return True
            except Exception:
                pass
    return pg.locator(".g-recaptcha:visible, .h-captcha:visible, .cf-turnstile:visible, img[src*=captcha i]:visible").count() > 0


def dismiss_cookies(pg: Page):
    for sel in ("#truste-consent-required", "button:has-text('Reject All')", "button:has-text('Decline')"):
        loc = pg.locator(sel)
        if loc.count() and loc.first.is_visible():
            loc.first.click(); pg.wait_for_timeout(1200); return


def dump(pg: Page, tag: str) -> list[dict]:
    fields = pg.evaluate(FIELDS)
    log(f"===== {tag}: {pg.url[:110]}")
    for f in fields:
        print(f"    {'REQ' if f['req'] else '   '} {f['tag']:8s} {f['type']:10s} {f['label'][:70]!r:72s} = {f['value']!r}  [{f['id'] or f['name']}]", flush=True)
    shot(pg, tag)
    return fields


def open_apply(pg: Page, job: str):
    pg.goto(job, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(5000)
    dismiss_cookies(pg)
    pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"\bapply now\b", re.I)).first.click()
    pg.wait_for_timeout(8000)
    if len(pg.context.pages) > 1:
        pg = pg.context.pages[-1]
        pg.wait_for_timeout(4000)
    dismiss_cookies(pg)
    return pg


def accept_privacy(pg: Page) -> bool:
    """Open 'Read and acknowledge the data privacy statement' and accept it (dialog, iframe or popup)."""
    link = pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"data privacy statement|privacy agreement|terms of use", re.I))
    if not link.count():
        return False
    before = len(pg.context.pages)
    link.first.click()
    pg.wait_for_timeout(3500)
    scopes = [pg] + list(pg.frames)
    if len(pg.context.pages) > before:
        scopes = [pg.context.pages[-1]] + scopes
    acc = re.compile(r"^\s*(i\s+)?(accept|agree|acknowledge)\b.*$", re.I)
    for sc in scopes:
        btn = sc.locator("button:visible, input[type=button]:visible, input[type=submit]:visible, a:visible").filter(has_text=acc)
        if not btn.count():
            btn = sc.locator("input[type=button]:visible, input[type=submit]:visible").filter(has=sc.locator("xpath=self::*[contains(translate(@value,'ACEPT','acept'),'accept')]"))
        if btn.count():
            log("privacy statement: clicking", repr(btn.first.inner_text().strip() or btn.first.get_attribute("value")))
            btn.first.click()
            pg.wait_for_timeout(2500)
            return True
    vis = [t.strip()[:30] for t in pg.locator("button:visible, input[type=button]:visible").all_inner_texts() if t.strip()]
    log("privacy statement: no accept button found; visible buttons:", vis[:12])
    shot(pg, "privacy_dialog")
    return False


def enter_passcode(pg: Page, since_ts: float) -> bool:
    """SuccessFactors emails a 6-digit one-time passcode after registration / sign-in on some sites."""
    box = pg.locator("#passcode:visible, input[name=passcode]:visible")
    if not box.count():
        return False
    sys.path.insert(0, str(ROOT))
    from shared_otp import find_passcode
    log("waiting for the passcode email...")
    code = find_passcode(since_ts, timeout=180)
    if not code:
        raise RuntimeError("passcode email did not arrive")
    box.first.fill(code)
    pg.locator("button:visible, input[type=submit]:visible, input[type=button]:visible, a:visible").filter(
        has_text=re.compile(r"^\s*continue\s*$", re.I)).first.click()
    pg.wait_for_timeout(8000)
    if pg.locator("#passcode:visible").count():
        errs = [e.strip()[:100] for e in pg.locator(".error:visible, [role=alert]:visible").all_inner_texts() if e.strip()]
        raise RuntimeError(f"passcode not accepted: {errs[:3]}")
    log("passcode accepted")
    return True


def sign_in_or_register(pg: Page, ident: dict) -> str:
    host = urlparse(pg.url).netloc
    company = re.search(r"company=([^&]+)", pg.url)
    company = company.group(1) if company else ""
    status = C.site_status(host, company)
    pw = ident["password"]
    mode = "sign_in" if status in ("registered", "applied") else "register"
    if mode == "sign_in":
        pg.locator("#username").fill(ident["user_id"])
        pg.locator("#password").fill(pw)
        pg.locator("button:visible, input[type=submit]:visible").filter(has_text=re.compile(r"^\s*sign in\s*$", re.I)).first.click()
        pg.wait_for_timeout(7000)
        if not pg.locator("#username:visible").count():
            log("signed in")
            return "signed_in"
        log("sign-in failed; trying registration")
        mode = "register"
    for _ in range(3):
        pg.locator("a:visible").filter(has_text=re.compile("create an account", re.I)).first.click()
        try:
            pg.locator("#fbclc_userName").wait_for(state="visible", timeout=10000)
            break
        except Exception:
            log("registration form not shown yet; clicking 'Create an account' again")
    pg.locator("#fbclc_userName").fill(ident["user_id"])
    pg.locator("#fbclc_emailConf").fill(ident["user_id"])
    pg.locator("#fbclc_pwd").fill(pw)
    pg.locator("#fbclc_pwdConf").fill(pw)
    pg.locator("#fbclc_fName").fill(A["first_name"])
    pg.locator("#fbclc_lName").fill(A["last_name"])
    pg.locator("#fbclc_country").select_option(label=A.get("country", "India"))
    # most private search preference; no marketing emails
    pref = pg.locator("input[name=fbclc_searPref]")
    if pref.count():
        pref.last.check()
    camp = pg.locator("#fbclc_campaignEmailEnabled")
    if camp.count() and camp.is_checked():
        camp.uncheck()
    accept_privacy(pg)
    shot(pg, "register_filled")
    if captcha_visible(pg):
        raise RuntimeError("captcha on registration form")
    pg.locator("#fbclc_createAccountButton").click()
    pg.wait_for_timeout(9000)
    errs = [e.strip() for e in pg.locator(".error:visible, .errorMessage:visible, [role=alert]:visible, .globalError:visible").all_inner_texts() if e.strip()]
    if pg.locator("#fbclc_createAccountButton:visible").count():
        shot(pg, "register_error")
        raise RuntimeError(f"registration not accepted: {errs[:4]}")
    log("account form accepted (confirmed only after the passcode)")
    return "registered_pending"


def rule_for(q: str) -> dict | None:
    for r in RULES:
        if re.search(r["match"], q, re.I):
            return r
    return None


def row_input(pg: Page, label_rx: str):
    """Input whose <label> text matches label_rx."""
    ids = pg.evaluate("""(rx) => { const re = new RegExp(rx, 'i');
        return [...document.querySelectorAll('label')].filter(l => l.getBoundingClientRect().width > 0 && re.test(l.innerText))
               .map(l => l.htmlFor).filter(Boolean); }""", label_rx)
    for i in ids:
        loc = pg.locator(f'[id="{i}"]')
        if loc.count():
            return loc.first
    return None


def pick(pg: Page, label_rx: str, typed: str, choice_rx: str, name: str) -> bool:
    """SuccessFactors picklist (autocomplete text input): type, then click the matching suggestion."""
    inp = row_input(pg, label_rx)
    if inp is None:
        log(f"  {name}: field not found"); return False
    cur = (inp.input_value() or "").strip()
    first_pref = choice_rx[0] if isinstance(choice_rx, list) else choice_rx
    # already answered (but never trust text we typed ourselves in an earlier, unmatched search)
    if cur and not re.match(r"^no selection$", cur, re.I) and re.search(first_pref, cur, re.I) \
            and cur.lower() != (typed or "").lower() and not getattr(pick, "_typed", {}).get(label_rx, "").lower() == cur.lower():
        return True
    pick._typed = {**getattr(pick, "_typed", {}), label_rx: typed}
    inp.scroll_into_view_if_needed()
    inp.click()
    inp.fill("")
    if typed:
        inp.type(typed, delay=70)
    else:
        inp.press("ArrowDown")
    opts = pg.locator("[role=option]:visible, li.sfAutoCompleteItem:visible, ul[role=listbox] li:visible, .autocompleteList li:visible, .ui-menu-item:visible")
    for _ in range(12):
        pg.wait_for_timeout(400)
        if opts.count():
            break
    texts = [t.strip() for t in opts.all_inner_texts()]
    prefs = choice_rx if isinstance(choice_rx, list) else [choice_rx]
    for pref in prefs:  # preference order; 'No Selection' is never an answer
        for i, t in enumerate(texts):
            if t and not re.match(r"^\s*no selection\s*$", t, re.I) and re.search(pref, t, re.I):
                opts.nth(i).click()
                pg.wait_for_timeout(700)
                log(f"  {name}: {t!r}")
                return True
    log(f"  {name}: no option matched {choice_rx!r}; options: {texts[:12]}")
    inp.press("Escape")
    return False


def text(pg: Page, label_rx: str, val: str, name: str):
    inp = row_input(pg, label_rx)
    if inp is None or not val:
        return
    if (inp.input_value() or "").strip():
        return
    inp.fill(val)
    inp.press("Tab")
    log(f"  {name}: set")


def fill_sap_form(pg: Page) -> list[str]:
    """Fill the SAP SuccessFactors application form. Returns the list of fields it could not answer."""
    misses = []
    digits = re.sub(r"\D", "", A["phone"])
    text(pg, r"^\*?\s*Primary Phone", "+91 " + digits[-10:], "phone")
    text(pg, r"^\*?\s*Address 1", A.get("address_line1", ""), "address 1")
    text(pg, r"^\s*Address 2", A.get("address_line2", ""), "address 2")
    text(pg, r"^\*?\s*City", A["city"], "city")
    text(pg, r"^\s*Postal Code", A.get("postal_code", ""), "postal code")
    plan = [
        (r"State/Province/Region", "Maha", A.get("state_regex", "Maharashtra"), "state"),
        (r"percentage are you willing to travel", "", [r"^\s*0\s*-\s*50\s*%", r"^\s*50\s*%", r"up to 50"], "travel"),
        (r"highest level of education", "", r"master|post ?grad|mba", "highest education"),
        (r"level of completion", "", r"complet|graduat|finished|awarded", "completion"),
        (r"Where did you study.{0,3}Region", "", r"asia|apj|apac", "study region"),
        (r"Where did you study.{0,3}Country", "India", r"^\s*India\s*$", "study country"),
        # IIM Lucknow only; never another IIM campus. 'Other' is the last resort (school list allows it)
        (r"Where did you study.{0,3}School", "Lucknow", [r"Indian Institute of Management.*Lucknow|IIM.*Lucknow"], "school"),
        (r"legally authori[sz]ed to work", "", [r"^\s*yes\s*$"], "work authorization"),
        (r"require sponsorship", "", [r"^\s*no\s*$"], "sponsorship"),
        (r"currently employed by", "", [r"none of the above|^\s*none\s*$|not employed|neither|^\s*no\s*$"], "current employer"),
        (r"previously employed by SAP", "", [r"^\s*no\s*$"], "previously SAP"),
        (r"confirm your current country of residence", "India", r"^\s*India\s*$", "country of residence"),
    ]
    for label_rx, typed, choice_rx, name in plan:
        ok = pick(pg, label_rx, typed, choice_rx, name)
        if not ok and name == "school":
            # the school search matches from the start of the name; try the full IIM name, then 'Other'
            for t in ("Indian Institute Of Management Lucknow", "Indian Institute Of Management Lu", "Indian Institute of Management, Lucknow", "IIM Lucknow", "Iim Lucknow"):
                ok = pick(pg, label_rx, t, choice_rx, f"school (search {t!r})")
                if ok:
                    break
            if not ok:
                # not listed: an 'other / not listed' entry is acceptable, another IIM campus is not
                for t in ("School Not On", "School not", "Other", "Not listed"):
                    # e.g. SAP: '*** School Not On List ***' (not the '- High School' variant)
                    ok = pick(pg, label_rx, t, [r"school not on list\W*$", r"\bother\b|not (listed|on (the )?list|in (the )?list)"], f"school -> {t!r}")
                    if ok:
                        break
        if not ok and name not in ("previously SAP",):
            misses.append(name)
    g = rule_for("gender")
    if not pick(pg, r"What is your gender", "", g["answer_regex"] if g else "prefer not|decline", "gender"):
        if not pick(pg, r"What is your gender", "", rf"^\s*{A.get('gender_if_no_decline_option', 'Male')}\s*$", "gender (no decline option)"):
            misses.append("gender")
    # data-processing consent required to apply
    box = pg.evaluate("""() => {
        const boxes = [...document.querySelectorAll('input[type=checkbox]')];
        const c = boxes.find(b => { let n = b; for (let k = 0; k < 5 && n; k++) { n = n.parentElement;
                    if (n && /I hereby consent that SAP/i.test(n.innerText || '')) return true; } return false; });
        if (c && !c.checked) c.click(); return !!(c && c.checked); }""")
    log(f"  data-processing consent: {box}")
    if not box:
        misses.append("consent")
    return misses


def upload_resume(pg: Page) -> bool:
    if pg.get_by_text(re.compile(re.escape(CV.name), re.I)).count():
        log("  resume already attached"); return True
    btn = pg.locator("a:visible, button:visible, [role=button]:visible").filter(has_text=re.compile(r"Upload a Resume", re.I))
    if not btn.count():
        info = pg.evaluate("""() => [...document.querySelectorAll('*')].filter(e => e.children.length < 3 && /Upload a Resume/i.test(e.textContent || '') && (e.textContent||'').length < 80)
             .slice(0, 8).map(e => e.tagName + '#' + (e.id||'') + '.' + String(e.className||'').slice(0,40) + ' role=' + (e.getAttribute('role')||'') + ' vis=' + (e.getBoundingClientRect().width > 0) + ' text=' + (e.textContent||'').trim().slice(0,40))""")
        log("  resume: upload control candidates:", info)
        btn = pg.locator("[aria-label*='Upload a Resume' i], [title*='Upload a Resume' i]")
        if not btn.count():
            el = pg.get_by_text(re.compile(r"^\s*Upload a Resume\s*$", re.I))
            btn = el if el.count() else btn
    if not btn.count():
        log("  resume: upload button not found"); return False
    act = pg.locator("div.attachActions:visible").filter(has_text=re.compile(r"Upload a Resume", re.I))
    target = act.first.locator("a, button, [role=button], span").first if act.count() else btn.first
    target.click()  # opens a small menu: Upload from Device / Dropbox / Google
    pg.wait_for_timeout(1500)
    dev = pg.locator(":is(a,button,li,span,div):visible").filter(has_text=re.compile(r"^\s*Upload from Device\s*$", re.I))
    if dev.count():
        try:
            with pg.expect_file_chooser(timeout=8000) as fc:
                dev.last.click()
            fc.value.set_files(str(CV))
            log("  resume: chosen via 'Upload from Device'")
        except Exception as e:
            log("  resume: 'Upload from Device' did not open a file chooser:", str(e)[:80])
            pg.keyboard.press("Escape")
            return False
    else:
        pg.wait_for_timeout(2000)
        vis = [t.strip()[:40] for t in pg.locator("[role=dialog] :is(a,button):visible, .sfDialogBox :is(a,button):visible").all_inner_texts() if t.strip()]
        log("  resume dialog controls:", vis[:12])
        shot(pg, "resume_dialog")
        fi = pg.locator("input[type=file]")
        log("  file inputs on page:", fi.count())
        if not fi.count():
            dev = pg.locator("[role=dialog] :is(a,button):visible").filter(has_text=re.compile(r"device|computer|browse|choose|select file", re.I))
            if dev.count():
                try:
                    with pg.expect_file_chooser(timeout=6000) as fc:
                        dev.first.click()
                    fc.value.set_files(str(CV))
                    log("  resume: chosen via", dev.first.inner_text().strip()[:30])
                except Exception as e:
                    log("  resume: device option did not open a file chooser:", str(e)[:80])
                    return False
            else:
                return False
        else:
            fi.last.set_input_files(str(CV))
    pg.wait_for_timeout(2500)
    # only a confirm button INSIDE a dialog (never the page's own Save / Apply buttons)
    ok = pg.locator("[role=dialog] button:visible, .sfDialogBox button:visible").filter(
        has_text=re.compile(r"^\s*(upload|ok|attach|done)\s*$", re.I))
    if ok.count():
        ok.last.click()
    for _ in range(20):
        pg.wait_for_timeout(1000)
        if pg.get_by_text(re.compile(re.escape(CV.stem), re.I)).count():
            log(f"  resume uploaded: {CV.name}"); return True
    log("  resume: upload not confirmed"); return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()
    ident = C.get_identity(A["email"], A["first_name"][:3])
    pw = ident["password"]
    if not (8 <= len(pw) <= 20) or " " in pw:
        log("shared password does not fit SuccessFactors rules (8-20 chars, no spaces); stopping")
        return 1
    result = {"job": args.job, "live": args.live, "started": dt.datetime.now().isoformat(timespec="seconds")}
    log(f"job {args.job} live={args.live} logs={RUN_DIR}")
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
        pg = b.new_page(viewport={"width": 1280, "height": 1000})
        pg.set_default_timeout(20000)
        try:
            pg = open_apply(pg, args.job)
            if captcha_visible(pg):
                result["status"] = "captcha"; raise RuntimeError("captcha on sign-in page")
            t_auth = time.time()
            host = urlparse(pg.url).netloc
            comp = (re.search(r"company=([^&]+)", pg.url) or [None, ""])[1]
            result["site"] = f"{host}/{comp}"
            result["auth"] = sign_in_or_register(pg, ident)
            pg.wait_for_timeout(4000)
            if pg.get_by_text(re.compile(r"Account Already Exists", re.I)).count():
                log("account already exists; recording it and signing in")
                C.record_site(host, comp, comp, "registered", note="SuccessFactors account (created by ATS\\SuccessFactors)")
                pg = open_apply(pg, args.job)
                t_auth = time.time()
                result["auth"] = sign_in_or_register(pg, ident)
                pg.wait_for_timeout(4000)
            enter_passcode(pg, t_auth)
            if result["auth"] == "registered_pending":
                C.record_site(host, comp, comp, "registered", note="SuccessFactors account (created by ATS\\SuccessFactors)")
                result["auth"] = "registered"
                log("account confirmed and recorded")
            if captcha_visible(pg):
                result["status"] = "captcha"; raise RuntimeError("captcha after sign-in")
            exp = pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"^\s*expand all sections\s*$", re.I))
            if exp.count():
                exp.first.click(); pg.wait_for_timeout(3000)
            result["resume"] = upload_resume(pg)
            result["unanswered"] = fill_sap_form(pg)
            pg.wait_for_timeout(1500)
            fields = dump(pg, "application_form")
            req_empty = [f["label"] or f["id"] for f in fields
                         if f["req"] and not f["value"] and f["type"] not in ("hidden", "checkbox")]
            log("required + empty:", req_empty)
            body = pg.inner_text("body")
            (RUN_DIR / "form_text.txt").write_text(body, encoding="utf-8")
            log("form text saved:", RUN_DIR / "form_text.txt")
            result["required_empty"] = req_empty
            if captcha_visible(pg):
                result["status"] = "captcha"
            elif req_empty or result["unanswered"] or not result["resume"]:
                result["status"] = "needs_review"
                log("NOT submitting:", {"required_empty": req_empty, "unanswered": result["unanswered"], "resume": result["resume"]})
            elif not args.live:
                result["status"] = "dry_run_ok"
                log("dry run complete; Apply NOT clicked")
            else:
                log("clicking Apply")
                pg.locator("button:visible, input[type=submit]:visible, a:visible").filter(
                    has_text=re.compile(r"^\s*apply\s*$", re.I)).last.click()
                for _ in range(40):
                    pg.wait_for_timeout(1500)
                    if captcha_visible(pg):
                        result["status"] = "captcha"; break
                    body = pg.inner_text("body")
                    if re.search(r"thank you for (your )?appl|application (has been|was) (submitted|received)|successfully applied|you have applied", body, re.I):
                        result["status"] = "applied"; break
                    errs = [e.strip()[:120] for e in pg.locator(".error:visible, .globalError:visible, [role=alert]:visible").all_inner_texts() if e.strip()]
                    if errs:
                        result.update(status="needs_review", issues=errs[:5]); break
                else:
                    result["status"] = "unconfirmed"
                shot(pg, "after_apply")
                log("after Apply:", pg.inner_text("body")[:400].replace("\n", " / "))
        except Exception as e:
            result.setdefault("status", "failed")
            result["error"] = str(e).splitlines()[0][:300]
            log("ERROR:", result["error"])
            shot(pg, "error")
        finally:
            pg.wait_for_timeout(2000)
            b.close()
    result["finished"] = dt.datetime.now().isoformat(timespec="seconds")
    (ROOT / "data").mkdir(exist_ok=True)
    with open(ROOT / "data" / "apply_results.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(result) + "\n")
    log("STATUS:", result["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
