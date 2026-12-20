"""Script 3: apply to PENDING Workday jobs from the DB (dry-run by default; --live submits).

Per job: open -> Apply -> (guest form | account needed).
  * guest   : fill My Information / Experience / Questions / Terms, stop at Review (dry) or Submit (--live)
  * account : with --live, register using the ONE shared user id + password (data\\ats_credentials.json),
              verify via Gmail IMAP, sign in, continue. In dry-run it only records apply_mode='account'.
  * captcha : never solved. Site is marked 'captcha' and skipped from then on.
  * any REQUIRED question not covered by config\\answers.json -> status needs_review (never guessed).

  python 03_Apply_Workday_Jobs\\apply_workday_jobs.py [--live] [--max 1] [--job URL] [--browser chrome|firefox]
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # ATS root (shared/, config/, data/)
from playwright.sync_api import Page, sync_playwright  # noqa: E402

from shared import common as C  # noqa: E402
from shared.human import pause, think, signin_allowed, check_block, SiteBlocked  # noqa: E402  human-speed rule (AGENTS.md section 3)

A = C.load_json("applicant.json")
ANSWERS = C.load_json("answers.json")["rules"]
SETTINGS = C.load_json("settings.json")
RESULTS = C.DATA / "results"
RESULTS.mkdir(exist_ok=True)


class NeedsReview(Exception):
    pass


class Later(Exception):
    """Human-pace limit or a site block: leave the job pending so a later run applies to it."""


class Skip(Exception):
    pass


# ------------------------------------------------------------------ page helpers
SHOT_DIR = C.LOGS          # set per job in main(): logs\jobs\<time>_<company>\


def shot(pg: Page, name: str):
    try:
        pg.screenshot(path=str(SHOT_DIR / f"wd3_{name}.png"), full_page=True)
    except Exception:
        pass


def save_html(pg):
    """Keep the page source next to the screenshots so new widgets can be studied without re-running."""
    try:
        (SHOT_DIR / "page_at_stop.html").write_text(pg.content(), encoding="utf8")
    except Exception:
        pass


def wrap(pg, fid):
    return pg.locator(f"[data-automation-id='{fid}']").first


def has(pg, fid) -> bool:
    return pg.locator(f"[data-automation-id='{fid}']").count() > 0


def captcha_visible(pg: Page) -> bool:
    """reCAPTCHA / hCaptcha iframes, and Cloudflare's 'Security Check - Verify you are human' (Turnstile,
    served from challenges.cloudflare.com - no 'captcha' in its address). Never solved: the site is skipped."""
    try:
        return pg.evaluate("""() => {
            const vis = e => e.offsetWidth > 10 && e.offsetHeight > 10;
            if ([...document.querySelectorAll('iframe')].some(f =>
                    /captcha|challenges\\.cloudflare\\.com|turnstile/i.test(f.src || '') && vis(f))) return true;
            const t = (document.body && document.body.innerText || '').slice(0, 3000);
            return /verify you are human/i.test(t) && /security check|cloudflare/i.test(t); }""")
    except Exception:
        return False


def type_into(pg, fid, text):
    if not text or not has(pg, fid):
        return
    el = wrap(pg, fid).locator("input, textarea").first
    if not el.count():                     # read-only on this tenant (e.g. email when signed in)
        return
    try:
        el.evaluate("e => e.scrollIntoView({block:'center'})")
        el.click(timeout=5000)
    except Exception as e:                 # covered / re-rendering: focus directly instead of clicking
        print(f"   note: click on {fid} failed ({str(e).splitlines()[0][:80]}); focusing instead")
        wait_settled(pg, 5000)
        el = wrap(pg, fid).locator("input, textarea").first
        try:
            el.focus(timeout=5000)
        except Exception:                  # Barry-Wehmiller: focus() timed out and failed the whole job
            try:
                el.evaluate("e => e.focus()", timeout=3000)
            except Exception:
                print(f"   note: {fid} not focusable; skipped (page validation will flag it if required)")
                return
    try:
        think()
        el.fill("", timeout=8000)
        if len(text) <= 120:
            el.press_sequentially(text, delay=95, timeout=60000)   # human speed: key by key
        else:
            el.fill(text, timeout=8000)                             # long text (cover letter): paste, like a person
        if (el.input_value(timeout=3000) or "").strip() != text.strip():
            el.fill(text, timeout=8000)
    except Exception as e:
        print(f"   note: fill on {fid} failed ({str(e).splitlines()[0][:80]})")


OPT_SEL = "[role=option]:visible, [data-automation-id='promptOption']:visible"


_POPUP_OPTS_JS = """() => {
    // Options of the OPEN popup only. Selected items ('selectedItem' pills such as School or
    // India (+91)) also carry role=option but live inside a formField: exclude those.
    document.querySelectorAll('[data-ats-opt]').forEach(e => e.removeAttribute('data-ats-opt'));
    // Some tenants draw the open list inside the formField (Visa, JLL), so only the selected-item
    // list is excluded, not the whole field.
    const els = [...document.querySelectorAll('[role=option], [data-automation-id=promptOption]')].filter(e =>
        (e.offsetWidth || e.offsetHeight) &&
        e.getAttribute('data-automation-id') !== 'selectedItem' &&
        !e.closest('[data-automation-id=selectedItemList], [data-automation-id=selectedItem], ' +
                   '[data-automation-id=multiSelectContainer]'));
    return els.map((e, i) => { e.setAttribute('data-ats-opt', i); return (e.innerText || '').trim(); });
}"""


def open_listbox(pg, btn, wait_ms=6000) -> list[str]:
    """Open a Workday dropdown and wait until ITS options are rendered. Returns option texts
    ([] if none appeared - a screenshot is saved for diagnosis)."""
    # Centre it first: Workday's sticky Back/Next footer covers controls near the bottom edge, and a
    # click there lands on the footer (JLL, Visa). If the list still does not open, use the keyboard.
    btn.evaluate("e => e.scrollIntoView({block:'center'})")
    pg.wait_for_timeout(300)
    openers = (lambda: btn.click(timeout=4000),
               lambda: (btn.focus(), pg.keyboard.press("Enter")),
               lambda: (btn.focus(), pg.keyboard.press("ArrowDown")))
    per_try = wait_ms / 1000 / len(openers)
    for opener in openers:
        try:
            opener()
        except Exception:
            continue
        end = time.time() + per_try
        while time.time() < end:
            texts = pg.evaluate(_POPUP_OPTS_JS)
            if any(t and not re.match(r"select one", t, re.I) for t in texts):
                return texts
            pg.wait_for_timeout(300)
    shot(pg, f"listbox_empty_{int(time.time())}")
    print(f"   diag: dropdown opened no options (aria-expanded={btn.get_attribute('aria-expanded')})")
    return []


def click_option(pg, texts: list[str], k: int):
    pg.locator(f"[data-ats-opt='{k}']").first.click()
    pg.wait_for_timeout(500)


def match_option(texts: list[str], option_regex: str):
    """First option matching the alternatives in priority order (e.g. 'Master|Post|Diploma')."""
    for alt in option_regex.split("|"):
        for k, t in enumerate(texts):
            if t and re.search(alt, t, re.I):
                return k
    return None


def pick_dropdown(pg, fid, option_regex):
    if not has(pg, fid) or not wrap(pg, fid).locator("button").count():
        return
    dd = wrap(pg, fid).locator("button[aria-haspopup]")
    btn = dd.first if dd.count() else wrap(pg, fid).locator("button").first
    if re.search(option_regex, btn.inner_text() or "", re.I):
        return
    texts = open_listbox(pg, btn)
    k = match_option(texts, option_regex)
    if k is None:
        pg.keyboard.press("Escape")   # option not offered here; a required field will surface as a page error
        print(f"   note: no option matching /{option_regex}/ in {fid}; offered: {', '.join(t for t in texts if t)[:200]}")
        return
    click_option(pg, texts, k)


def pick_search(pg, fid, text):
    """Searchable select: type, then choose ONLY a genuine match; otherwise clear (never pick a wrong one)."""
    if not has(pg, fid) or not wrap(pg, fid).locator("input").count():
        return
    if wrap(pg, fid).locator("[data-automation-id='selectedItem']").count():   # already chosen (pre-filled profile)
        return
    el = wrap(pg, fid).locator("input").first
    el.click()
    el.fill(text)
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(1200)
    target = pg.locator("[role=option]").filter(has_text=text)
    if target.count():
        target.first.click()
        pg.wait_for_timeout(500)
    else:
        el.fill("")
        pg.keyboard.press("Escape")


def set_radio(pg, block, value: str):
    """React radios ignore Playwright's check(); click the label (or the input on screen) and verify."""
    inp = block.locator(f"input[type=radio][value='{value}']").first
    if not inp.count():
        return

    def checked():   # Workday radios expose state via aria-checked, not the DOM 'checked' property
        return inp.get_attribute("aria-checked") == "true" or inp.is_checked()

    if checked():
        return
    rid = inp.get_attribute("id")
    lab = block.locator(f"label[for='{rid}']") if rid else None
    for attempt in (lambda: human_click(pg, lab.first) if lab is not None and lab.count() else human_click(pg, inp),
                    lambda: human_click(pg, inp),
                    lambda: inp.press("Space")):
        attempt()
        pg.wait_for_timeout(500)
        if checked():
            return
    raise NeedsReview(f"could not set radio value={value}")


def pick_prompt(pg, fid, prefs: list[str], leaf_pref: str = "linkedin") -> bool:
    """Workday hierarchical prompt (e.g. How Did You Hear: Social Media > LinkedIn).
    Tries each preference in order: search it; if it is a category, open it and pick the leaf matching
    leaf_pref (else the first leaf). Returns True once the field shows a selected item."""
    if not has(pg, fid):
        return True
    w = wrap(pg, fid)
    if w.locator("[data-automation-id='selectedItem']").count():
        return True
    inp = w.locator("input").first

    def type_search(text: str):
        """Focus the search box and type. On many tenants the <input> is covered by its container
        (Nidec, Barry-Wehmiller, Airbus, Mizuho...): clicking it waits forever for 'visible, enabled'.
        Click the visible container instead, then type with the keyboard."""
        try:
            inp.click(timeout=3000)
        except Exception:
            box = w.locator("[data-automation-id='multiselectInputContainer'], "
                            "[data-automation-id='multiSelectContainer'], [data-automation-id='promptIcon']")
            human_click(pg, box.first if box.count() else w)
            pg.wait_for_timeout(500)
            try:
                inp.focus()
            except Exception:
                pass
        pg.keyboard.press("ControlOrMeta+A")  # Cmd+A on Mac, Ctrl+A on Windows
        pg.keyboard.press("Delete")
        if text:
            pg.keyboard.type(text, delay=95)

    # pass 1 (strict): only accept a leaf matching leaf_pref or the preference itself.
    # pass 2 (lenient): first leaf of the first category found - better than leaving a required field empty.
    for strict in (True, False):
        for pref in prefs:
            type_search(pref)
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(1500)
            # search results may drop punctuation ("Management, Lucknow" vs "Management Lucknow"): match word by word
            words = [re.escape(x) for x in re.findall(r"\w+", pref)]
            pref_re = re.compile(r"\W+".join(words), re.I)
            opt = pg.locator("[data-automation-id='promptOption']:visible").filter(has_text=pref_re)
            if not opt.count():
                type_search("")
                continue
            opt.first.click()
            pg.wait_for_timeout(1200)
            if w.locator("[data-automation-id='selectedItem']").count():
                return True
            leaves = pg.locator("[data-automation-id='promptLeafNode']:visible")       # opened a category
            if leaves.count():
                pick = leaves.filter(has_text=re.compile(leaf_pref, re.I))
                if not pick.count():
                    pick = leaves.filter(has_text=pref_re)
                if pick.count() or not strict:
                    (pick.first if pick.count() else leaves.first).click()
                    pg.wait_for_timeout(1000)
                    if w.locator("[data-automation-id='selectedItem']").count():
                        return True
            pg.keyboard.press("Escape")
            type_search("")
    return browse_prompt(pg, w, leaf_pref)


_BROWSE_PREF = re.compile(r"linkedin|social|job ?board|website|career site|internet|online|web|advert|job posting", re.I)


def browse_prompt(pg, w, leaf_pref: str) -> bool:
    """Last resort for a prompt whose search found nothing: open its full list (list icon), choose the closest
    top-level entry (LinkedIn / social / job board / website ...) else the first, then a leaf if it is a category."""
    icon = w.locator("[data-automation-id='promptIcon']")
    try:
        human_click(pg, icon.first if icon.count() else w.locator("input").first)
    except Exception:
        return False
    pg.wait_for_timeout(1500)
    for depth in range(3):                       # category -> sub-category -> leaf
        texts = pg.evaluate(_POPUP_OPTS_JS)
        real = [(k, t) for k, t in enumerate(texts) if t and not re.match(r"select one", t, re.I)]
        if not real:
            break
        if depth == 0:
            print(f"   prompt options offered: {', '.join(t for _, t in real)[:200]}")
        lp = re.compile(leaf_pref, re.I) if leaf_pref else None
        k = next((k for k, t in real if lp and lp.search(t)), None)
        if k is None:
            k = next((k for k, t in real if _BROWSE_PREF.search(t)), real[0][0])
        click_option(pg, texts, k)
        pg.wait_for_timeout(1200)
        if w.locator("[data-automation-id='selectedItem']").count():
            log_qa("How did you hear / search list", texts[k], "GUESS (closest option)")
            return True
    pg.keyboard.press("Escape")
    return False


def set_checkbox(pg, block, box):
    """Workday checkboxes: the <input> is a tiny hidden element; clicking its <label> is what registers
    (Barry-Wehmiller disability form). Verify via aria-checked, fall back to the input itself."""
    def on():
        return box.get_attribute("aria-checked") == "true" or box.is_checked()
    if on():
        return True
    cid = box.get_attribute("id")
    lab = block.locator(f"label[for='{cid}']") if cid else None
    def settled_on(ms=2500):
        # the tick can take a moment to render; deciding too early made a 2nd click UN-tick it (Interpublic)
        end = time.time() + ms / 1000
        while time.time() < end:
            if on():
                return True
            pg.wait_for_timeout(250)
        return on()

    for attempt in ((lambda: human_click(pg, lab.first)) if lab is not None and lab.count() else None,
                    lambda: box.evaluate("e => e.click()"),          # DOM click: Sprinklr ignored the others
                    lambda: box.press("Space")):
        if attempt is None:
            continue
        try:
            attempt()
        except Exception:
            pass
        if settled_on():
            return True
    return settled_on(500)


def type_date(pg, fid, digits):
    if not has(pg, fid):
        return
    w = wrap(pg, fid)
    month, year = (digits[:2], digits[2:]) if len(digits) == 6 else (None, digits)
    if month:
        m = w.locator("[data-automation-id='dateSectionMonth-input']").first
        m.evaluate("e => e.scrollIntoView({block:'center'})")
        m.focus()
        pg.keyboard.type(month, delay=95)
    y = w.locator("[data-automation-id='dateSectionYear-input']").first
    y.focus()
    pg.keyboard.press("ControlOrMeta+A")  # Cmd+A on Mac, Ctrl+A on Windows
    pg.keyboard.type(year, delay=95)
    pg.wait_for_timeout(300)


def page_errors(pg) -> list[str]:
    errs = pg.evaluate("""() => [...document.querySelectorAll('[data-automation-id=errorMessage],[role=alert]')]
        .map(e => (e.innerText || "").trim()).filter(Boolean)""")
    errs = [e for e in errs if "successfully" not in e.lower()]
    if not errs:
        body = pg.inner_text("body")
        if "Errors Found" in body:          # Workday error summary banner (not always role=alert)
            errs = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("Error")][:5] or ["Errors Found"]
    return errs


def click_next(pg):
    pg.locator("[data-automation-id='pageFooterNextButton']").click()
    pg.wait_for_timeout(4500)


# ------------------------------------------------------------- entry + account
def detect_state(pg, timeout=25) -> str:
    end = time.time() + timeout
    while time.time() < end:
        if captcha_visible(pg):
            shot(pg, "captcha")
            return "captcha"
        if has(pg, "formField-legalName--firstName") or has(pg, "formField-emailAddress"):
            return "form"
        if pg.locator("input[data-automation-id='email'], [data-automation-id='createAccountLink'], "
                      "[data-automation-id='signInSubmitButton'], "
                      "button:has-text('Sign in with email'), button:has-text('Sign in with Google')").count():
            return "account"
        pg.wait_for_timeout(500)
    return "unknown"


def dismiss_cookies(pg):
    """Cookie banners can sit over buttons. Decline non-essential cookies (privacy-friendly choice)."""
    for sel in ("[data-automation-id='legalNoticeDeclineButton']", "button:visible:has-text('Decline')",
                "[data-automation-id='legalNoticeAcceptButton']", "button:visible:has-text('Accept Cookies')"):
        b = pg.locator(sel)
        if b.count():
            try:
                b.first.click(timeout=3000)
                pg.wait_for_timeout(800)
                return
            except Exception:
                pass


# --------------------------------------------------------- job country / posting requirements
JOB = {"abroad": False, "location": ""}          # set per job from the posting page
_INDIA = re.compile(r"\b(india|pune|bengaluru|bangalore|hyderabad|mumbai|chennai|gurgaon|gurugram|noida|delhi|"
                    r"kolkata|ahmedabad|coimbatore|kochi|trivandrum|thiruvananthapuram|jaipur|indore|nagpur|"
                    r"chandigarh|vadodara|mysore|mysuru|visakhapatnam|bhubaneswar)\b", re.I)
_SOFT = re.compile(r"\b(plus|advantage|advantageous|preferred|nice to have|desirable|bonus|beneficial|ideally|asset)\b", re.I)


def requirement_hit(desc: str) -> str | None:
    """Return the snippet that makes an ABROAD posting ineligible (citizenship, PR, local-only, required
    language), or None. Patterns live in config\\search_terms.json 'abroad_skip_patterns'; a match followed
    closely by 'plus / preferred / nice to have' is treated as optional and ignored."""
    for pat in TERMS.get("abroad_skip_patterns", []):
        for m in re.finditer(pat, desc, re.I):
            tail = desc[m.end(): m.end() + 40]
            if _SOFT.search(tail) or _SOFT.search(desc[max(0, m.start() - 25): m.start()]):
                continue
            return desc[max(0, m.start() - 40): m.end() + 40].replace("\n", " ").strip()
    return None


def posting_check(pg):
    """Read location + description from the posting page. India: always eligible. Abroad: skip only when
    the posting itself demands citizenship / PR / local candidate / a language."""
    loc_el = pg.locator("[data-automation-id='locations']")
    loc = (loc_el.first.inner_text() if loc_el.count() else "") or JOB.get("db_location") or ""
    JOB["location"] = " ".join(loc.split()).replace("locations", "").strip()
    JOB["abroad"] = not _INDIA.search(loc)
    if not JOB["abroad"]:
        return
    d = pg.locator("[data-automation-id='jobPostingDescription']")
    desc = d.first.inner_text() if d.count() else pg.inner_text("body")
    hit = requirement_hit(desc)
    if hit:
        raise Skip(f"posting requirement (not applied): ...{hit[:160]}...")


def english_url(url: str) -> str:
    """Always use the English site: a /zh-TW/ link (Entegris) rendered the whole form in Chinese, so no label,
    option or error banner matched and the job looped."""
    return re.sub(r"(myworkday(?:jobs|site)\.com/)[a-z]{2}-[A-Za-z]{2}/", r"\1en-US/", url)


def open_application(pg, job_url) -> str:
    job_url = english_url(job_url)
    pg.goto(job_url, wait_until="domcontentloaded")
    pg.wait_for_timeout(5000)
    dismiss_cookies(pg)
    if captcha_visible(pg):
        return "captcha"
    try:
        pg.locator("[data-automation-id='jobPostingDescription'], [data-automation-id='adventureButton']"
                   ).first.wait_for(state="visible", timeout=20000)
    except Exception:
        pass
    posting_check(pg)
    # 'Apply' for a new application; 'Continue Application' when a draft exists from an earlier attempt (Visa)
    btn = pg.locator("[data-automation-id='adventureButton'], [data-automation-id='continueButton']")
    try:                                 # slow tenants (Intel after sign-in) render the posting late
        btn.first.wait_for(state="visible", timeout=20000)
    except Exception:
        shot(pg, "no_apply_button")
        save_html(pg)
        body = pg.inner_text("body").lower()
        print(f"   diag: no Apply button at {pg.url}; buttons: "
              + str(pg.evaluate("() => [...document.querySelectorAll('button,a[role=button]')].filter(e=>e.offsetWidth)"
                                ".map(e=>(e.getAttribute('data-automation-id')||'')+':'+(e.innerText||'').trim()).slice(0,12)")))
        if re.search(r"already applied|you('ve| have) applied", body):
            raise Skip("already applied to this posting")
        raise Skip("no Apply button (posting closed?)")
    btn.first.click()
    pg.wait_for_timeout(3000)
    m = pg.locator("[data-automation-id='applyManually']")
    if m.count():
        m.first.click()
    return detect_state(pg)


def human_click(pg, loc):
    """Click at the element's on-screen position (whatever is on top receives it, like a real user).
    Needed for Workday's aria-hidden submit buttons covered by a 'click_filter' overlay."""
    think()
    try:
        loc.evaluate("e => e.scrollIntoView({block:'center'})")
        pg.wait_for_timeout(300)
        bb = loc.bounding_box()
    except Exception:
        bb = None
    if bb and bb["width"] > 2 and bb["height"] > 2:
        pg.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
    else:
        loc.click(force=True)


def _submit_account_form(pg):
    creating = pg.locator("input[data-automation-id='verifyPassword']").count() > 0
    btn_id = "createAccountSubmitButton" if creating else "signInSubmitButton"
    btn = pg.locator(f"[data-automation-id='{btn_id}']")
    if not btn.count():
        btn = pg.locator("[data-automation-id='click_filter']:visible")
    human_click(pg, btn.first)
    pg.wait_for_timeout(5000)
    # Slow tenants (JCI) take >5s; wait for the form to go away before deciding the click had no effect.
    vp = pg.locator("input[data-automation-id='verifyPassword']")
    for _ in range(10):
        if not creating or not vp.count():
            return
        pg.wait_for_timeout(1000)
    if not page_errors(pg):           # still showing, no message: one more try via Enter
        try:
            vp.first.press("Enter", timeout=3000)
            pg.wait_for_timeout(5000)
        except Exception:
            pass                       # form disappeared meanwhile = the first click worked


def fill_credentials(pg, ident, create: bool):
    """Shared password everywhere, except sites that demand a longer one (Red Hat: 14+): there the shared
    password is padded once at account creation and remembered per site in ats_credentials.json."""
    import urllib.parse as up
    host = up.urlparse(pg.url).hostname or ""
    pw = C.site_password(host) or ident["password"]
    if create:
        m = re.search(r"minimum of (\d+) characters", pg.inner_text("body"), re.I)
        need = int(m.group(1)) if m else 0
        if need > len(pw):
            pw = C.extend_password(ident["password"], need)
            C.set_site_password(host, pw)
            print(f"   site requires {need}+ characters - using a longer per-site password (saved)")
    pg.locator("input[data-automation-id='email']").first.fill(ident["user_id"])
    pg.locator("input[data-automation-id='password']").first.fill(pw)
    if create:
        pg.locator("input[data-automation-id='verifyPassword']").first.fill(pw)
        cb = pg.locator("input[data-automation-id='createAccountCheckbox']")
        if cb.count():
            cb.first.check(force=True)


_VERIFY_RE = re.compile(r"verif\w* your (e-?mail|account)|check your (e-?mail|inbox)|sent (you )?an? e-?mail|"
                        r"verification (code|link|e-?mail)")


def _wait_register_outcome(pg, timeout=40):
    """After submitting Create Account, wait for what actually happens: signed_in | verify | exists | timeout."""
    end = time.time() + timeout
    while time.time() < end:
        if has(pg, "formField-legalName--firstName") or has(pg, "formField-emailAddress"):
            return "signed_in", ""
        body = pg.inner_text("body").lower()
        if _VERIFY_RE.search(body) or has(pg, "formField-verificationCode"):
            return "verify", ""
        if "already" in body and ("exist" in body or "registered" in body or "in use" in body):
            return "exists", ""
        pg.wait_for_timeout(1000)
    hints = pg.evaluate("""() => [...document.querySelectorAll('[data-automation-id=errorMessage],[role=alert],[id*=error]')]
        .map(e => (e.innerText || "").trim()).filter(Boolean).slice(0, 5)""")
    return "timeout", "messages: " + " | ".join(hints)[:300]


def register_and_sign_in(pg, site, job_url, ident) -> str:
    """Create an email/password account (never Google/Apple/LinkedIn - those break when the browser or PC
    changes), verify by email, sign in. Returns detect_state() result."""
    if social_only(pg):
        C.record_site(site["host"], site["tenant"], site["site"], "skipped_social_only",
                      "only Google/Apple/LinkedIn sign-in offered; not used by policy", auth_method="social_only")
        raise Skip("site offers only social sign-in (Google/Apple/LinkedIn) - not used by policy")
    reveal = pg.locator("button:has-text('Sign in with email')")      # PTC/Intel-style: social buttons first
    if reveal.count() and not pg.locator("input[data-automation-id='email']").count():
        reveal.first.click()
        pg.wait_for_timeout(2000)
    link = pg.locator("[data-automation-id='createAccountLink']")
    if link.count() and link.first.is_visible():
        link.first.click()
        pg.wait_for_timeout(1500)
    since = time.time()
    fill_credentials(pg, ident, create=True)
    shot(pg, "reg_1_filled")
    _submit_account_form(pg)
    shot(pg, "reg_2_after_submit")
    outcome, detail = _wait_register_outcome(pg)
    shot(pg, "reg_3_outcome")
    print(f"   registration outcome: {outcome} {detail}")
    if outcome == "signed_in":                      # e.g. Northern Trust: signed in straight away, no email step
        C.record_site(site["host"], site["tenant"], site["site"], "registered", "no email verification needed")
        return detect_state(pg)
    if outcome == "timeout" and pg.locator("input[data-automation-id='verifyPassword']").count():
        raise NeedsReview("Create Account click had no effect (form still showing, no message) - check screenshots")
    if outcome in ("exists", "timeout"):
        # Some tenants (Intel) silently send an activation email and return to the sign-in page.
        if outcome == "timeout":
            print("   no form yet - checking Gmail for an activation link...")
            if activate_from_email(pg, site, since, wait=90):
                state = open_application(pg, job_url)
                return state if state != "account" else sign_in(pg, site, job_url, ident)
        return sign_in(pg, site, job_url, ident)
    if outcome != "verify":
        raise NeedsReview(f"account creation did not complete: {detail}")
    C.record_site(site["host"], site["tenant"], site["site"], "registered_pending_verification", "")
    print("   waiting for verification email...")
    if not activate_from_email(pg, site, since, wait=240):
        raise NeedsReview("no verification email within 4 minutes")
    state = open_application(pg, job_url)
    return state if state != "account" else sign_in(pg, site, job_url, ident)


def activate_from_email(pg, site, since: float, wait: int) -> bool:
    """Find this employer's activation link in Gmail (sent after `since`), open it. No user action needed."""
    link_url = C.find_verification_link(since, timeout=wait, host=site["host"])
    if not link_url:
        return False
    print("   activation link found in Gmail - opening it")
    pg.goto(link_url, wait_until="domcontentloaded")
    pg.wait_for_timeout(5000)
    shot(pg, "reg_5_activated")
    C.record_site(site["host"], site["tenant"], site["site"], "registered_verified", "activated via emailed link")
    return True


def _show_signin_form(pg):
    """Get to the email/password sign-in form: social landing (Intel/PTC) -> 'Sign in with email';
    Create Account form -> 'Already have an account? Sign In'."""
    reveal = pg.locator("button:visible:has-text('Sign in with email'), a:visible:has-text('Sign in with email')")
    if reveal.count() and not pg.locator("input[data-automation-id='password']:visible").count():
        reveal.first.click()
        pg.wait_for_timeout(2000)
    if pg.locator("input[data-automation-id='verifyPassword']").count():
        pg.locator("[data-automation-id='signInLink']:visible, button:visible:has-text('Sign In'), "
                    "a:visible:has-text('Sign In')").last.click()
        pg.wait_for_timeout(2000)


def social_only(pg) -> bool:
    """True when the page offers Google/Apple/LinkedIn sign-in but no email/password route at all."""
    social = pg.locator("button:visible:has-text('Sign in with Google'), button:visible:has-text('Sign in with Apple'), "
                        "button:visible:has-text('Sign in with LinkedIn')").count()
    email = pg.locator("button:visible:has-text('Sign in with email'), input[data-automation-id='email'], "
                       "[data-automation-id='createAccountLink']").count()
    return social > 0 and email == 0


def sign_in(pg, site, job_url, ident, allow_activation=True) -> str:
    """Sign in with the shared password. If that fails, the account may be unverified: look for an
    activation link from the last 24 h, open it, and try once more."""
    _show_signin_form(pg)
    shot(pg, "reg_4_signin_form")
    if not pg.locator("input[data-automation-id='password']").count():
        if social_only(pg):
            C.record_site(site["host"], site["tenant"], site["site"], "skipped_social_only",
                          "only Google/Apple/LinkedIn sign-in offered; not used by policy", auth_method="social_only")
            raise Skip("site offers only social sign-in (Google/Apple/LinkedIn) - not used by policy")
        raise NeedsReview("sign-in form not found")
    fill_credentials(pg, ident, create=False)
    _submit_account_form(pg)
    if detect_state(pg, 25) == "form" or signed_in(pg, ident, wait=30):
        # signed-in header visible but the form still loading (Wiley/TEP/Pfizer/Mastercard): that IS success;
        # the page-load check in run_steps handles a form that never arrives
        C.record_site(site["host"], site["tenant"], site["site"], "registered", "signed in with shared password")
        return "form"
    shot(pg, "signin_failed")
    msgs = " | ".join(page_errors(pg))
    print(f"   diag: sign-in failed at {pg.url}; messages: {msgs[:200]}")
    if allow_activation:
        # an unverified account fails sign-in too: use an activation link if one is already in Gmail
        print("   sign-in failed - checking Gmail for an unused activation link (last 24 h)...")
        if activate_from_email(pg, site, time.time() - 24 * 3600, wait=15):
            state = open_application(pg, job_url)
            return state if state != "account" else sign_in(pg, site, job_url, ident, allow_activation=False)
        # wrong password (account made earlier with another password, e.g. HPE from the old PC):
        # reset it to the shared password via Gmail - ONE attempt, never repeated sign-ins (lockout risk)
        if _BAD_LOGIN.search(msgs) or _BAD_LOGIN.search(pg.inner_text("body")):
            if reset_password(pg, site, ident):
                state = open_application(pg, job_url)
                return state if state != "account" else sign_in(pg, site, job_url, ident, allow_activation=False)
    C.record_site(site["host"], site["tenant"], site["site"], "exists_password_unknown",
                  "Account exists; shared password did not sign in; reset did not complete")
    raise BadLogin("shared password rejected and automatic reset did not complete - employer parked "
                   "(no further sign-in attempts, to avoid locking the account)")


def signed_in(pg, ident, wait: int = 0) -> bool:
    """True when the header shows the signed-in account (email in the utility menu) and no password box."""
    end = time.time() + wait
    while True:
        try:
            menu = pg.locator("[data-automation-id='utilityMenuButton']").filter(has_text=ident["user_id"])
            if menu.count() and not pg.locator("input[data-automation-id='password']:visible").count():
                return True
            if _BAD_LOGIN.search(" ".join(page_errors(pg))):
                return False
        except Exception:
            pass
        if time.time() >= end:
            return False
        pg.wait_for_timeout(1000)


_BAD_LOGIN = re.compile(r"wrong email address or password|account might be locked|invalid (email|user|credentials)|"
                        r"incorrect (email|password)", re.I)


class BadLogin(Skip):
    """Shared password does not work and could not be reset. Parked at once: repeating sign-ins locks accounts."""


def reset_password(pg, site, ident) -> bool:
    """Workday 'Forgot your password?' -> reset email (Gmail) -> set the shared password. Returns True if done."""
    link = pg.locator("[data-automation-id='forgotPasswordLink']:visible, button:visible:has-text('Forgot your password'), "
                      "a:visible:has-text('Forgot your password')")
    if not link.count():
        print("   reset: no 'Forgot your password?' link")
        return False
    print("   resetting password to the shared one via Gmail...")
    since = time.time()
    link.first.click()
    pg.wait_for_timeout(2500)
    em_box = pg.locator("input[data-automation-id='email']:visible, input[type=email]:visible, input[type=text]:visible")
    if not em_box.count():
        print("   reset: no email box on the reset page")
        shot(pg, "reset_no_email_box")
        return False
    em_box.first.fill(ident["user_id"])
    btn = pg.locator("[data-automation-id='resetPasswordSubmitButton'], [data-automation-id='click_filter']:visible, "
                     "button:visible:has-text('Submit'), button:visible:has-text('Reset Password'), button:visible:has-text('Send')")
    if btn.count():
        human_click(pg, btn.first)
    else:
        em_box.first.press("Enter")
    pg.wait_for_timeout(4000)
    shot(pg, "reset_1_requested")
    url = C.find_verification_link(since, timeout=180, host=site["host"], link_pattern=r"(reset|password|passwordreset)")
    if not url:
        print("   reset: no reset email within 3 minutes")
        return False
    pg.goto(url, wait_until="domcontentloaded")
    pg.wait_for_timeout(4000)
    boxes = pg.locator("input[type=password]:visible")
    if boxes.count() < 1:
        shot(pg, "reset_no_password_boxes")
        print("   reset: reset page shows no password fields")
        return False
    for k in range(boxes.count()):                      # new password + confirm
        boxes.nth(k).fill(ident["password"])
    sub = pg.locator("[data-automation-id='click_filter']:visible, button:visible:has-text('Submit'), "
                     "button:visible:has-text('Reset'), button:visible:has-text('Save'), button:visible:has-text('Change')")
    if sub.count():
        human_click(pg, sub.first)
    else:
        boxes.last.press("Enter")
    pg.wait_for_timeout(5000)
    shot(pg, "reset_2_done")
    errs = page_errors(pg)
    # Workday confirms with an alert ("Password has been reset") above the sign-in form - that is success
    ok_msg = re.search(r"has been (reset|changed|updated)|successfully", " ".join(errs), re.I)
    if errs and not ok_msg and pg.locator("input[type=password]:visible").count():
        print(f"   reset: rejected: {' | '.join(errs)[:150]}")
        return False
    C.record_site(site["host"], site["tenant"], site["site"], "registered", "password reset to shared password via Gmail")
    print("   password reset done")
    return True


# --------------------------------------------------------------------- form steps
def fill_my_information(pg):
    if A["postal_code"] == "" or A["address_line1"] == "":
        print("   note: address_line1 / postal_code blank in config\\applicant.json (skipped if optional)")
    prefs = A["hear_about"] if isinstance(A["hear_about"], list) else [A["hear_about"]]
    if not pick_source(pg, prefs):
        print("   note: could not set 'How did you hear about us' from", prefs)
    # Montefiore: "What's their name or email address?" is required after ANY source, even LinkedIn
    pg.wait_for_timeout(800)
    if has(pg, "formField-referredBy"):
        type_into(pg, "formField-referredBy", "LinkedIn")
    prev = wrap(pg, "formField-candidateIsPreviousWorker")
    if prev.count():
        set_radio(pg, prev, "false")
    # Your country of residence is India even when the job is abroad (the form defaults to the job's country,
    # which changes the State list and phone code). Set it first; dependent fields re-render after.
    if has(pg, "formField-country"):
        set_country(pg, "formField-country", A["country"])
    for pfx in ("formField-legalName--title", "formField-legalName--prefix"):     # required on some tenants (Carrier)
        if has(pg, pfx):
            pick_dropdown(pg, pfx, A.get("prefix_regex", r"^Mr\.?$|^Mr\b"))
    type_into(pg, "formField-legalName--firstName", A["first_name"])
    type_into(pg, "formField-legalName--lastName", A["last_name"])
    # 'Local' (native-script) name: required on some tenants (Arch Group); same as the legal name for us
    type_into(pg, "formField-legalName--firstNameLocal", A["first_name"])
    type_into(pg, "formField-legalName--lastNameLocal", A["last_name"])
    type_into(pg, "formField-addressLine1", A["address_line1"])
    type_into(pg, "formField-addressLine2", A.get("address_line2", ""))      # required on some tenants (GEHC)
    # 'Local' (native-script) address copies, required on Sanofi / Maersk: same values as the main address
    type_into(pg, "formField-addressLine1Local", A["address_line1"])
    type_into(pg, "formField-addressLine2Local", A.get("address_line2", ""))
    type_into(pg, "formField-cityLocal", A["city"])
    type_into(pg, "formField-postalCodeLocal", A["postal_code"])
    type_into(pg, "formField-city", A["city"])
    type_into(pg, "formField-postalCode", A["postal_code"])
    if has(pg, "formField-countryRegion"):
        pick_dropdown(pg, "formField-countryRegion", A["state_regex"])
    type_into(pg, "formField-emailAddress", A["email"])
    if has(pg, "formField-phoneType"):
        pick_dropdown(pg, "formField-phoneType", "Mobile|Cell")
    fix_phone_code(pg, A["country"])
    type_into(pg, "formField-phoneNumber", A["phone"])


def pick_source(pg, prefs: list[str]) -> bool:
    """'How did you hear about us' comes in two shapes: a search prompt (most tenants) or a plain dropdown
    button with a hidden <input> beside it (Nidec, Barry-Wehmiller, Airbus, Mizuho...). Clicking that hidden
    input is what used to time out."""
    fid = "formField-source"
    if not has(pg, fid):
        return True
    w = wrap(pg, fid)
    dd = w.locator("button[aria-haspopup='listbox']")
    if not dd.count():
        return pick_prompt(pg, fid, prefs)
    current = (dd.first.inner_text() or "").strip()
    if current and not re.match(r"select one", current, re.I):
        return True
    texts = open_listbox(pg, dd.first)
    k = None
    for p in prefs:                                         # configured preferences first, in order
        k = next((i for i, t in enumerate(texts) if t and re.search(re.escape(p), t, re.I)), None)
        if k is not None:
            break
    if k is None:
        k = next((i for i, t in enumerate(texts) if t and _BROWSE_PREF.search(t)), None)
    if k is None:
        k = next((i for i, t in enumerate(texts) if t and not re.match(r"select one", t, re.I)), None)
    if k is None:
        pg.keyboard.press("Escape")
        return False
    click_option(pg, texts, k)
    log_qa("How did you hear about us?", texts[k], "rule" if any(re.search(re.escape(p), texts[k], re.I) for p in prefs)
           else "GUESS (closest option)")
    return True


def set_country(pg, fid, country: str):
    """Country dropdowns hold ~250 entries rendered lazily: open, type the name to jump, then pick."""
    btn = wrap(pg, fid).locator("button[aria-haspopup]").first
    if not btn.count() or country.lower() in (btn.inner_text() or "").lower():
        return
    open_listbox(pg, btn)
    pg.keyboard.type(country, delay=95)
    pg.wait_for_timeout(1000)
    texts = pg.evaluate(_POPUP_OPTS_JS)
    k = next((i for i, t in enumerate(texts) if t.strip().lower() == country.lower()), None)
    if k is None:
        pg.keyboard.press("Enter")                    # type-ahead highlighted it
    else:
        click_option(pg, texts, k)
    wait_settled(pg, 8000)
    now = (btn.inner_text() or "").strip()
    print(f"   country set to: {now}")


def fix_phone_code(pg, country: str):
    """Phone country code should match the phone number's country (India +91)."""
    fid = "formField-countryPhoneCode"
    if not has(pg, fid):
        return
    w = wrap(pg, fid)
    sel = w.locator("[data-automation-id='selectedItem']")
    if sel.count() and country.lower() in (sel.first.inner_text() or "").lower():
        return
    if sel.count():                                   # remove the wrong pill (its 'x' charm)
        x = w.locator("[data-automation-id='DELETE_charm'], [data-automation-id*='delete'], "
                      "[aria-label*='Remove'], [aria-label*='Delete']")
        if x.count():
            x.first.click(force=True)
            pg.wait_for_timeout(800)
    if not pick_prompt(pg, fid, [country], leaf_pref=country):
        print(f"   note: could not set phone country code to {country}")


def upload_documents(pg):
    """CV into the resume upload; the common cover letter into any upload labelled cover / motivation letter.
    Each file input is classified by the text of its surrounding section, so the CV never lands in the
    cover-letter slot even when that slot comes first."""
    cv = C.ROOT / A["cv_path"]
    cl = C.ROOT / "CV" / "Cover_Letter_Sandeep_Jain.pdf"
    labels = pg.evaluate("""() => [...document.querySelectorAll('input[type=file]')].map(inp => {
        let n = inp, txt = '';
        for (let i = 0; i < 8 && n; i++) { n = n.parentElement; if (n && (n.innerText || '').trim().length > 15) { txt = n.innerText; break; } }
        return txt.slice(0, 300); })""")
    if not labels:
        if cv.name.lower() in pg.inner_text("body").lower():
            print("   CV already attached (saved draft) - not re-uploading")
        else:
            print("   note: no file upload control on this page")
        return
    inputs = pg.locator("input[type=file]")
    cv_done = False
    for k, txt in enumerate(labels):
        is_cover = bool(re.search(r"cover|motivation", txt, re.I)) and not re.search(r"resume|\bcv\b", txt, re.I)
        if is_cover and cl.exists():
            inputs.nth(k).set_input_files(str(cl))
            log_qa("Cover letter upload", cl.name, "rule (file uploaded)")
            print("   cover letter uploaded")
        elif not cv_done:
            inputs.nth(k).set_input_files(str(cv))
            cv_done = True
            log_qa("Resume/CV upload", cv.name, "rule (file uploaded)")
        pg.wait_for_timeout(3000)
    # a single shared 'attachments' upload whose text asks for a cover letter: add it there too
    if len(labels) == 1 and re.search(r"cover letter", labels[0], re.I) and cl.exists() and \
            inputs.first.get_attribute("multiple") is not None:
        inputs.first.set_input_files(str(cl))
        log_qa("Cover letter (shared attachments upload)", cl.name, "rule (file uploaded)")
        pg.wait_for_timeout(3000)


_PROFICIENCY = r"native|bilingual|fluent|full professional|expert|advanced|excellent|proficient|professional working|5"


def fill_languages(pg):
    """Languages section (Adobe, Eng): language + its proficiency ratings. The rating fields have generated
    ids, so they are found by their labels (Comprehension / Overall / Reading / Speaking / Writing)."""
    if not has(pg, "formField-language"):
        return
    lang = A.get("languages", ["English"])[0]
    pick_dropdown(pg, "formField-language", rf"^{re.escape(lang)}\b")
    pg.wait_for_timeout(800)
    blocks = pg.locator("[data-automation-id^='formField-']")
    for i in range(blocks.count()):
        b = blocks.nth(i)
        try:
            if not b.is_visible():
                continue
            lab = (b.locator("label").first.inner_text() if b.locator("label").count() else "").strip()
        except Exception:
            continue
        if not re.match(r"(comprehension|overall|reading|speaking|writing|listening|proficiency)", lab, re.I):
            continue
        dd = b.locator("button[aria-haspopup]")
        if not dd.count() or not re.match(r"select one", (dd.first.inner_text() or "").strip(), re.I):
            continue
        texts = open_listbox(pg, dd.first)
        k = match_option(texts, _PROFICIENCY)
        if k is None:                                   # unknown scale: take the highest (last) real option
            real = [j for j, t in enumerate(texts) if t and not re.match(r"select one", t, re.I)]
            k = real[-1] if real else None
        if k is None:
            pg.keyboard.press("Escape")
            continue
        click_option(pg, texts, k)
        log_qa(f"Language {lang}: {lab}", texts[k], "rule")


def expand_section(pg, heading: str, field_id: str):
    """Click the section's 'Add' button when its fields are not rendered yet (JLL-style collapsed sections)."""
    if has(pg, field_id):
        return
    clicked = pg.evaluate("""(h) => {
        const head = [...document.querySelectorAll('h2,h3,h4,legend,[role=heading]')]
            .find(e => (e.innerText || '').trim().toLowerCase() === h.toLowerCase());
        if (!head) return false;
        let box = head.closest('[role=group]') || head.parentElement;
        for (let i = 0; i < 3 && box && !box.querySelector('button'); i++) box = box.parentElement;
        const b = box && [...box.querySelectorAll('button')].find(x => /^add( another)?$/i.test((x.innerText || '').trim()));
        if (!b) return false;
        b.scrollIntoView({block: 'center'}); b.click(); return true; }""", heading)
    if clicked:
        pg.wait_for_timeout(1500)
        print(f"   expanded '{heading}' section")


def fill_my_experience(pg):
    j, e = A["latest_job"], A["education"]
    expand_section(pg, "Work Experience", "formField-jobTitle")
    # open Education only if NEITHER school field exists: on search-list tenants ('school', Bank of America,
    # Eng) the old check clicked 'Add' again on every retry, piling up empty Education entries (the loop)
    if not has(pg, "formField-schoolName") and not has(pg, "formField-school"):
        expand_section(pg, "Education", "formField-schoolName")
    type_into(pg, "formField-jobTitle", j["title"])
    type_into(pg, "formField-companyName", j["company"])
    type_into(pg, "formField-location", j["location"])
    type_date(pg, "formField-startDate", j["from"])
    type_date(pg, "formField-endDate", j["to"])
    if has(pg, "formField-skills") and not wrap(pg, "formField-skills").locator("[data-automation-id='selectedItem']").count():
        for skill in A.get("skills", []):                     # required on some tenants (IQVIA)
            pick_prompt(pg, "formField-skills", [skill], leaf_pref=skill)
            if wrap(pg, "formField-skills").locator("[data-automation-id='selectedItem']").count():
                log_qa("Skills", skill, "rule")
                break
    rd = wrap(pg, "formField-roleDescription").locator("textarea, input")
    if has(pg, "formField-roleDescription") and rd.count():     # optional field, absent on some tenants (WK, Northeastern)
        rd.first.fill(j["description"])
    # School: free text on most tenants (schoolName); a search list on others (Visa: 'school')
    type_into(pg, "formField-schoolName", e["school"])
    if has(pg, "formField-school") and not pick_prompt(pg, "formField-school", e.get("school_search", [e["school"], "Other"]),
                                                        leaf_pref=e.get("school_search", ["Other"])[0]):
        print("   note: could not pick School from list")
    pick_dropdown(pg, "formField-degree", e["degree_regex"])
    if not pick_prompt(pg, "formField-fieldOfStudy", e.get("field_search", [e["field"], "Other"]),
                       leaf_pref=e.get("field_search", [e["field"]])[0]):
        print("   note: could not pick Field of Study from list")
    type_into(pg, "formField-gradeAverage", e.get("gpa", ""))         # required on some tenants (Carrier)
    fill_languages(pg)
    type_date(pg, "formField-firstYearAttended", e["from_year"])
    type_date(pg, "formField-lastYearAttended", e["to_year"])
    upload_documents(pg)
    type_into(pg, "formField-linkedInAccount", A["linkedin_url"])


# ------------------------------------------------------------ question & answer log
QA: list[dict] = []        # every question met on this job and what was answered (written to data\qa_log.csv)
# visible only: Workday dropdowns carry a hidden <input type=text> next to the button; typing into it
# timed out with 'scroll into view... element is not visible' (Arch Group, Healthcare)
_TEXTBOX = "input:not([type=radio]):not([type=checkbox]):not([type=hidden]):not([type=file]):visible, textarea:visible"


def log_qa(question: str, answer: str, source: str):
    QA.append({"question": " ".join(question.split())[:400], "answer": str(answer)[:200], "source": source})


def write_qa_log(job, result: str):
    """Append this job's questions/answers to data\\qa_log.csv (open in Excel for review)."""
    import csv
    path = C.DATA / "qa_log.csv"
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "company", "job_title", "location", "abroad", "result", "question", "answer", "source"])
        company = job["job_url"].split("//")[1].split(".")[0]
        for q in QA:
            w.writerow([C.now(), company, job["title"], JOB.get("location") or job["location"] or "",
                        "yes" if JOB.get("abroad") else "no", result, q["question"], q["answer"], q["source"]])


def _numbers(t: str) -> list[float]:
    out = []
    for m in re.finditer(r"(\d[\d,.]*)\s*(k|K|lakh|lac|L\b|million|M\b|mn)?", t):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        unit = (m.group(2) or "").lower()
        v *= {"k": 1e3, "lakh": 1e5, "lac": 1e5, "l": 1e5, "million": 1e6, "m": 1e6, "mn": 1e6}.get(unit, 1)
        out.append(v)
    return out


def pick_range(texts: list[str], value: float):
    """Option whose range contains value ('$90,001 - $120,000', '100k+', 'Above 150,000')."""
    best = None
    for k, t in enumerate(texts):
        if not t or re.match(r"select one", t, re.I):
            continue
        nums = _numbers(t)
        if len(nums) >= 2 and nums[0] <= value <= nums[1]:
            return k
        if len(nums) == 1 and re.search(r"\+|above|over|more than|greater|or more", t, re.I) and value >= nums[0]:
            best = k
        if len(nums) == 1 and re.search(r"below|under|less than|up to", t, re.I) and value <= nums[0] and best is None:
            best = k
    if best is None:
        # single-value buckets ('1 Year', '2 Years' ... '15 Years'): the highest one not above value
        single = [(_numbers(t)[0], k) for k, t in enumerate(texts) if t and len(_numbers(t)) == 1
                  and not re.search(r"below|under|less than|up to", t, re.I) and _numbers(t)[0] <= value]
        if single:
            best = max(single)[1]
    return best


def answer_questions(pg, questionnaire_only: bool = False) -> list[str]:
    """Answer generic question blocks from answers.json. Returns labels of REQUIRED questions left unanswered.
    Every answer (rule or fallback) is recorded in QA for the review log.
    questionnaire_only: touch only employer questionnaire fields (used on My Experience, where the other
    fields are your job/education entries)."""
    unanswered = []
    blocks = pg.locator("[data-automation-id^='formField-']")
    for i in range(blocks.count()):
        b = blocks.nth(i)
        try:
            if not b.is_visible() or b.get_attribute("data-automation-id") == "formField-acceptTermsAndAgreements":
                continue
            if questionnaire_only and "Questionnaire" not in (b.get_attribute("data-fkit-id") or ""):
                continue
            text = b.inner_text().strip()
        except Exception:
            continue
        q = text.splitlines()[0][:300] if text else ""
        rule = next((r for r in ANSWERS if re.search(r["match"], text, re.I)), None)
        if rule and JOB["abroad"] and "abroad" in rule:      # country-aware answers (e.g. sponsorship)
            rule = {**rule, **rule["abroad"]}
        if rule and isinstance(rule.get("answer"), str):
            rule = {**rule, "answer": rule["answer"].replace("{job_location}", JOB["location"] or A["city"])}
        required = "*" in text
        if rule is None or rule["type"] == "skip":
            if rule is None and required and b.locator(
                    "button[aria-haspopup], input[type=radio], input[type=checkbox], input[type=text], textarea, "
                    "input[type=file], [data-automation-id='dateSectionYear-input']").count():
                if not _already_answered(b):
                    if FALLBACK and (ans := fallback_answer(pg, b, text)):
                        FALLBACKS.append(f"{q[:120]} -> {ans}")
                        log_qa(q, ans, "GUESS (no rule)")
                    else:
                        unanswered.append(q[:120])
                        log_qa(q, "", "UNANSWERED")
            continue
        # "answer_regex": pick the first option matching a pattern (wording differs per tenant)
        ans_re = (re.compile(rule["answer_regex"], re.I) if rule.get("answer_regex")
                  else re.compile(f"^{re.escape(str(rule.get('answer', '')))}$", re.I))
        may_guess = FALLBACK and not rule.get("no_fallback")
        kind = rule["type"]
        has_radio = b.locator("input[type=radio]").count() > 0
        has_dd = b.locator("button[aria-haspopup]").count() > 0
        has_box = b.locator(_TEXTBOX).count() > 0
        if kind == "select" and not has_radio and not has_dd and has_box:      # same question asked as a text box
            kind, rule = "text", {**rule, "answer": rule.get("text") or rule.get("answer") or ""}
        if kind == "number" and not has_box and (has_dd or has_radio):         # salary as ranges
            kind = "range"
        if kind == "text" and not has_box and (has_dd or has_radio):
            # e.g. 'Do you have 7+ years of experience in program management?' asked as Yes/No (Healthcare):
            # a requirement question -> Yes; anything else is left to the select logic / fallback
            kind = "select"
            rule = {**rule, "answer": "Yes" if _REQUIREMENT_Q.search(q) else str(rule.get("answer", "")),
                    "answer_regex": None}
            ans_re = re.compile(f"^{re.escape(rule['answer'])}\\b", re.I)

        if kind in ("select", "range") and has_radio:
            labels = radio_labels(b)
            k = (pick_range(labels, float(rule["answer"])) if kind == "range"
                 else next((i for i, t in enumerate(labels) if ans_re.search(t)), None))
            guessed = False
            if k is None and may_guess:
                k = _best_option(labels, text)
                guessed = k is not None
                if guessed:
                    FALLBACKS.append(f"{q[:100]} -> {labels[k]} (rule had no matching option)")
            if k is None:
                unanswered.append(f"{q[:100]} (no option matched; offered: {', '.join(labels)[:200]})")
                log_qa(q, "", f"UNANSWERED (offered: {', '.join(labels)[:150]})")
                continue
            set_radio(pg, b, b.locator("input[type=radio]").nth(k).get_attribute("value"))
            log_qa(q, labels[k], "GUESS (rule had no match)" if guessed else "rule")
        elif kind in ("select", "range"):
            # the dropdown is button[aria-haspopup]; a block can hold other buttons first (JLL: richText links)
            if not has_dd:
                if _already_answered(b):
                    continue
                # checkbox list (pick the matching box) or search-list prompt (Mastercard ethnicity)
                boxes = b.locator("input[type=checkbox]")
                if boxes.count():
                    labels = b.evaluate("""b => [...b.querySelectorAll('input[type=checkbox]')].map(c => {
                        const l = c.id && b.querySelector(`label[for="${c.id}"]`);
                        return ((l && l.innerText) || (c.closest('label') || c.parentElement.parentElement).innerText || '').trim(); })""")
                    k = next((i for i, t in enumerate(labels) if ans_re.search(t)), None)
                    # no decline box (Brenntag 'ethnicityMulti'): the configured truthful answer, as for dropdowns
                    where = text + " " + (b.get_attribute("data-automation-id") or "")
                    for q_re, key in ((r"gender|\bsex\b", "gender_if_no_decline_option"),
                                      (r"ethnic|\brace\b", "ethnicity_if_no_decline_option"),
                                      (r"veteran", "veteran_if_no_decline_option")):
                        if k is None and A.get(key) and re.search(q_re, where, re.I):
                            for alt in A[key].split("|"):
                                g_re = re.compile(rf"(?<![a-z]){re.escape(alt.strip())}\b", re.I)
                                k = next((i for i, t in enumerate(labels) if g_re.search(t)), None)
                                if k is not None:
                                    break
                    if k is not None:
                        ok = set_checkbox(pg, b, boxes.nth(k))
                        log_qa(q, labels[k], "rule (checkbox)" if ok is not False else "rule (checkbox NOT confirmed)")
                        continue
                    if required:
                        log_qa(q, "", f"UNANSWERED (checkboxes offered: {', '.join(labels)[:150]})")
                if b.locator("[data-automation-id='multiselectInputContainer'] input, input[placeholder='Search']").count():
                    fid = b.get_attribute("data-automation-id")
                    prefs = [p for p in re.split(r"\|", rule.get("answer_regex") or rule.get("answer", ""))
                             if p and not re.search(r"[\\()?\[\]]", p)] or [rule.get("answer", "")]
                    if re.search(r"ethnic|\brace\b", text, re.I) and A.get("ethnicity_if_no_decline_option"):
                        prefs.append(A["ethnicity_if_no_decline_option"])     # no decline entry: truthful fallback
                    if pick_prompt(pg, fid, prefs, leaf_pref=prefs[0]):
                        log_qa(q, "picked from search list", "rule (prompt)")
                        continue
                if required:
                    unanswered.append(f"{q[:100]} (rule is 'select' but no usable control here)")
                    log_qa(q, "", "UNANSWERED (no usable control)")
                continue
            btn = b.locator("button[aria-haspopup]").first
            current = (btn.inner_text() or "").strip()
            if kind == "select" and ans_re.search(current):
                log_qa(q, current, "rule (already set)")
                continue
            texts = open_listbox(pg, btn)
            guessed = False
            if kind == "range":
                hit = pick_range(texts, float(rule["answer"]))
            else:   # match on the option's own text only; never fall back to page text (could click instructions)
                hit = next((k for k, t in enumerate(texts) if t and ans_re.search(t)), None)
            # forms without a decline option: use the configured truthful answer
            for q_re, key in ((r"gender|\bsex\b", "gender_if_no_decline_option"),
                              (r"ethnic|\brace\b", "ethnicity_if_no_decline_option"),
                              (r"veteran", "veteran_if_no_decline_option")):
                g = A.get(key, "")
                if hit is None and g and re.search(q_re, text, re.I):
                    # '|' separates alternatives tried in order (country-specific wording);
                    # whole words, so 'Male' matches 'M - Man/Male' but never 'Female'
                    for alt in g.split("|"):
                        g_re = re.compile(rf"(?<![a-z]){re.escape(alt.strip())}\b", re.I)
                        hit = next((k for k, t in enumerate(texts) if g_re.search(t)), None)
                        if hit is not None:
                            break
            if hit is None and may_guess:
                hit = _best_option(texts, text)
                guessed = hit is not None
                if guessed:
                    FALLBACKS.append(f"{q[:100]} -> {texts[hit]} (rule had no matching option)")
            if hit is None:
                pg.keyboard.press("Escape")
                offered = ", ".join(t for t in texts if t)[:200]
                unanswered.append(f"{q[:100]} (no option matched; offered: {offered})")
                log_qa(q, "", f"UNANSWERED (offered: {offered[:150]})")
                continue
            click_option(pg, texts, hit)
            log_qa(q, texts[hit], "GUESS (rule had no match)" if guessed else "rule")
        elif kind == "check":
            target = b.get_by_text(re.compile(re.escape(rule["answer"]), re.I))
            if target.count():
                target.first.click()
                log_qa(q, rule["answer"], "rule")
            elif has_radio or has_dd:
                # same question asked as Yes/No instead of a checkbox list: never worked there -> No
                no_re = re.compile(r"^no\b", re.I)
                if has_radio:
                    labels = radio_labels(b)
                    k = next((i for i, t in enumerate(labels) if no_re.search(t)), None)
                    if k is not None:
                        set_radio(pg, b, b.locator("input[type=radio]").nth(k).get_attribute("value"))
                        log_qa(q, labels[k], "rule (as Yes/No)")
                else:
                    texts = open_listbox(pg, b.locator("button[aria-haspopup]").first)
                    k = next((i for i, t in enumerate(texts) if no_re.search(t)), None)
                    if k is not None:
                        click_option(pg, texts, k)
                        log_qa(q, texts[k], "rule (as Yes/No)")
                    else:
                        pg.keyboard.press("Escape")
            elif required:
                unanswered.append(f"{q[:100]} (expected option '{rule['answer']}' not found)")
                log_qa(q, "", "UNANSWERED")
        elif kind == "date":
            if b.locator("[data-automation-id='dateSectionYear-input']").count() or not has_box:
                fill_date_block(pg, b, rule["answer"])
                log_qa(q, rule["answer"], "rule")
            else:                                   # date asked as a plain text box
                type_text(pg, b.locator(_TEXTBOX).first, str(rule.get("text") or rule["answer"]))
                log_qa(q, rule.get("text") or rule["answer"], "rule (text)")
        elif kind in ("text", "number"):
            if not has_box:
                if required and not _already_answered(b):
                    unanswered.append(f"{q[:100]} (rule is '{kind}' but no text box here)")
                    log_qa(q, "", "UNANSWERED (no text box)")
                continue
            type_text(pg, b.locator(_TEXTBOX).first, str(rule["answer"]))
            log_qa(q, rule["answer"], "rule")
        elif kind == "file":
            fi = b.locator("input[type=file]")
            path = C.ROOT / rule["answer"]
            if fi.count() and path.exists():
                fi.first.set_input_files(str(path))
                pg.wait_for_timeout(3000)
                log_qa(q, path.name, "rule (file uploaded)")
            elif has_box and path.exists() and path.suffix == ".pdf":
                letter = (C.CONFIG / "cover_letter.md").read_text(encoding="utf8")
                type_text(pg, b.locator(_TEXTBOX).first, letter)
                log_qa(q, "cover letter text", "rule (pasted)")
            elif (has_dd or has_radio) and rule.get("choice"):
                # 'Would you like to upload your letter of motivation?' (Yes/No): answer, upload appears after
                c_re = re.compile(rf"^{re.escape(rule['choice'])}\b", re.I)
                if has_radio:
                    labels = radio_labels(b)
                    k = next((i for i, t in enumerate(labels) if c_re.search(t)), None)
                    if k is not None:
                        set_radio(pg, b, b.locator("input[type=radio]").nth(k).get_attribute("value"))
                else:
                    texts = open_listbox(pg, b.locator("button[aria-haspopup]").first)
                    k = next((i for i, t in enumerate(texts) if c_re.search(t)), None)
                    if k is not None:
                        click_option(pg, texts, k)
                    else:
                        pg.keyboard.press("Escape")
                log_qa(q, rule["choice"], "rule (choice)")
                pg.wait_for_timeout(1500)
                fi = b.locator("input[type=file]")                    # upload control shown after 'Yes'
                if fi.count() and path.exists():
                    fi.first.set_input_files(str(path))
                    pg.wait_for_timeout(3000)
                    log_qa(q, path.name, "rule (file uploaded)")
            elif required:
                unanswered.append(f"{q[:100]} (file rule but no upload control)")
                log_qa(q, "", "UNANSWERED (no upload control)")
        pg.wait_for_timeout(400)
    return unanswered


# ------------------------------------------------------------- feasibility fallback
# settings.json "fallback_answers": true -> a required question with no rule gets a best-effort default
# instead of stopping. Every guess is listed in the run report so it can become a real rule later.
FALLBACK = SETTINGS.get("fallback_answers", False)
FALLBACKS: list[str] = []
_DECLINE = re.compile(r"prefer not|not declared|decline|not (wish|want) to|choose not", re.I)


_AGREE_Q = re.compile(r"\bI (understand|agree|certify|acknowledge|confirm|declare|attest)\b|terms and conditions|"
                      r"privacy (notice|policy)|true and (complete|accurate)", re.I)
_AGREE_OPT = re.compile(r"^(yes|i agree|agree|i accept|accept|i understand|i acknowledge|i certify|i confirm)", re.I)


_REQUIREMENT_Q = re.compile(r"^\W*(\d+\.\s*)?(do you (have|possess|hold|meet)|are you (able|willing|comfortable|available|"
                            r"open)|can you|will you be able|would you be (able|willing)|have you (completed|earned|"
                            r"obtained)|is your)", re.I)
_CONFLICT_Q = re.compile(r"related|relative|family|employ(ed|ee) (of|by)|worked (for|at)|government|official|"
                         r"disciplinary|convicted|terminated|relationship|conflict|contractor|interest in|sponsor|"
                         r"clearance|citizen|non-?compete|restrict", re.I)


_WITHDRAW_OPT = re.compile(r"withdraw|no longer (be )?consider|not (be )?considered|remove (me|my application)|"
                           r"disqualif|ineligible|not eligible", re.I)


_EEO_Q = re.compile(r"gender|\bsex\b|ethnic|\brace\b|hispanic|latino|veteran|disab|sexual orientation|religio|"
                    r"\bcaste\b|pronoun|self.?identif", re.I)


def _best_option(texts: list[str], question: str = ""):
    """Index of the option that best keeps the application in consideration (user decision 2026-12-07:
    getting the application submitted comes first; a small risk is acceptable).
    Acknowledgements -> agree. Disqualifying-type questions (relatives, convictions, sponsorship needed,
    non-compete, clearance...) -> No. Self-identification (gender, race, veteran...) -> decline.
    Everything else (willing / able / open to / do you have...) -> Yes, then agree, then decline, then No."""
    real = [(k, t) for k, t in enumerate(texts) if t and not re.match(r"select one", t, re.I)]
    # never guess an option that takes the application out of consideration (GE HealthCare location question)
    real = [(k, t) for k, t in real if not _WITHDRAW_OPT.search(t)] or real
    q = question or ""
    if _AGREE_Q.search(q):
        pats = (_AGREE_OPT, re.compile(r"^yes\b", re.I))
    elif _CONFLICT_Q.search(q):
        # "Are you related to / were you convicted / do you need sponsorship ..." -> No keeps you eligible
        pats = (re.compile(r"^no\b", re.I), _DECLINE)
    elif _EEO_Q.search(q):
        pats = (_DECLINE, re.compile(r"^no\b", re.I))
    else:
        # requirement / willingness / availability questions: Yes keeps you in consideration
        pats = (re.compile(r"^yes\b", re.I), _AGREE_OPT, _DECLINE, re.compile(r"^no\b", re.I))
    for pat in pats:
        for k, t in real:
            if pat.search(t):
                return k
    return real[0][0] if real else None


def type_text(pg, box, value: str):
    """Type like a user (clear, key presses, blur). Some Workday questionnaire fields ignore fill()."""
    box.scroll_into_view_if_needed()
    box.click()
    pg.keyboard.press("ControlOrMeta+A")  # Cmd+A on Mac, Ctrl+A on Windows
    pg.keyboard.press("Delete")
    pg.keyboard.type(value, delay=95)
    pg.keyboard.press("Tab")          # Workday validates on blur
    pg.wait_for_timeout(300)


def radio_labels(block) -> list[str]:
    """Visible text for each radio in the block: label[for=id], else the label/row text around the input."""
    return block.evaluate("""b => [...b.querySelectorAll('input[type=radio]')].map(r => {
        const l = r.id && b.querySelector(`label[for="${r.id}"]`);
        if (l && l.innerText.trim()) return l.innerText.trim();
        const row = r.closest('label') || r.parentElement && r.parentElement.parentElement;
        return row ? (row.innerText || '').trim() : (r.value || '');
    })""")


def fallback_answer(pg, b, text: str) -> str | None:
    """Fill one unanswered required question with a neutral default. Returns what was entered."""
    q = text.lower()
    if b.locator("input[type=file]").count():                 # unknown required upload: send the cover letter
        cl = C.ROOT / "CV" / "Cover_Letter_Sandeep_Jain.pdf"
        if cl.exists() and re.search(r"letter|motivation|statement|additional|document|attach", q):
            b.locator("input[type=file]").first.set_input_files(str(cl))
            pg.wait_for_timeout(3000)
            return cl.name
        return None
    if b.locator("[data-automation-id='dateSectionYear-input']").count():
        d = "+60 days" if JOB.get("abroad") else "+14 days"
        fill_date_block(pg, b, d)
        return d
    radios = b.locator("input[type=radio]")
    if radios.count():
        labels = radio_labels(b)
        k = _best_option(labels, text)
        if k is not None:
            set_radio(pg, b, radios.nth(k).get_attribute("value"))
            return labels[k]
    btn = b.locator("button[aria-haspopup]")
    if btn.count():
        texts = open_listbox(pg, btn.first)
        k = _best_option(texts, text)
        if k is None:
            pg.keyboard.press("Escape")
            return None
        click_option(pg, texts, k)
        return texts[k]
    boxes = b.locator("input[type=checkbox]")
    if boxes.count():
        set_checkbox(pg, b, boxes.first)
        return "first checkbox"
    box = b.locator("input[type=text], textarea")
    if box.count():
        if re.search(r"^\W*(\d+\.\s*)?(please )?(describe|explain|tell us|summari[sz]e|provide (details|a brief)|why)", q):
            val = ("25+ years in technology delivery, programme and portfolio management: established and scaled an "
                   "India GCC (5 to 50 people), led ISO 27001 readiness, 11 years as Global Delivery Manager at IBM "
                   "for telecom clients. PGDM IIM Lucknow, B.Tech IIT Kanpur, PMP. Details in the attached CV.")
        elif re.search(r"\b(how many|number of|days|months|amount|ctc|salary|\(in )", q):
            val = "0"
        elif re.search(r"\byears\b", q):
            val = "25"
        elif re.search(r"location|city|where", q):
            val = A["city"]
        else:
            val = "Not applicable"
        type_text(pg, box.first, val)
        return val
    return None


def fill_date_block(pg, block, answer: str):
    """Workday date question (MM / DD / YYYY segments). answer: 'YYYY-MM-DD', 'today' or '+N days'."""
    import datetime as dt
    a = str(answer).strip().lower()
    if a == "today":
        d = dt.date.today()
    elif m := re.match(r"\+(\d+)\s*days?", a):
        d = dt.date.today() + dt.timedelta(days=int(m.group(1)))
    else:
        d = dt.date.fromisoformat(a)
    for seg, val in (("dateSectionMonth-input", f"{d.month:02d}"), ("dateSectionDay-input", f"{d.day:02d}"),
                     ("dateSectionYear-input", str(d.year))):
        box = block.locator(f"[data-automation-id='{seg}']")
        if box.count():
            box.first.evaluate("e => e.scrollIntoView({block:'center'})")
            box.first.focus()
            pg.keyboard.type(val, delay=95)
    pg.keyboard.press("Tab")


def _already_answered(block) -> bool:
    try:
        if block.locator("input[type=checkbox]:checked, input[type=radio]:checked, "
                         "input[type=radio][aria-checked=true]").count():
            return True
        btn = block.locator("button[aria-haspopup]")
        if btn.count():
            return "select one" not in (btn.first.inner_text() or "select one").lower()
        inp = block.locator("input[type=text]")
        return inp.count() > 0 and bool(inp.first.input_value())
    except Exception:
        return False


def step_kind(pg) -> str:
    nxt = pg.locator("[data-automation-id='pageFooterNextButton']")
    if nxt.count() and (nxt.first.inner_text() or "").strip().lower() == "submit":
        return "review"
    if has(pg, "formField-legalName--firstName"):
        return "info"
    active = pg.locator("[data-automation-id='progressBarActiveStep']")
    active_txt = (active.first.inner_text() if active.count() else "").lower()
    # My Experience may show only 'Add' buttons until expanded (JLL), so also trust the progress bar
    if (has(pg, "formField-jobTitle") or has(pg, "formField-schoolName") or "experience" in active_txt
            or pg.locator("[data-automation-id='file-upload-input-ref'], input[type=file]").count()):
        return "experience"
    if has(pg, "formField-acceptTermsAndAgreements"):
        return "terms"
    return "questions"


def page_signature(pg) -> str:
    """Which page are we on: active progress step + visible field ids. Same signature twice = no progress."""
    return pg.evaluate("""() => {
        const act = document.querySelector('[data-automation-id=progressBarActiveStep]');
        const ids = [...document.querySelectorAll('[data-automation-id^=formField]')].filter(e => e.offsetWidth)
                     .map(e => e.getAttribute('data-automation-id')).join(',');
        return (act ? act.innerText : '') + '|' + ids; }""")


def wait_settled(pg, timeout_ms=15000):
    """Wait until Workday has finished loading the step (spinners gone, network quiet, fields rendered)."""
    try:
        pg.wait_for_load_state("networkidle", timeout=timeout_ms)
    except Exception:
        pass
    end = time.time() + timeout_ms / 1000
    while time.time() < end:
        busy = pg.locator("[data-automation-id='loadingSpinner']:visible, [aria-busy='true']:visible").count()
        if not busy and pg.locator("[data-automation-id^='formField']:visible, "
                                   "[data-automation-id='pageFooterNextButton']:visible").count():
            break
        pg.wait_for_timeout(500)
    pg.wait_for_timeout(1000)


CURRENT_STEP = "open"          # last step reached, for the stuck-employer log


_FIELD_COUNT_JS = """() => {
    // interactive controls actually rendered inside form fields (grey skeleton placeholders have none)
    return [...document.querySelectorAll('[data-automation-id^="formField"] input, ' +
        '[data-automation-id^="formField"] textarea, [data-automation-id^="formField"] button')]
        .filter(e => e.offsetWidth || e.offsetHeight).length; }"""


def _step_loaded(pg) -> bool:
    active = pg.locator("[data-automation-id='progressBarActiveStep']")
    step = (active.first.inner_text() if active.count() else "").lower()
    if "review" in step or not step:
        return True
    if re.search(r"assessment", step):
        # external online test (Maersk 'Take Assessment'): only you can do it -> handled by the caller
        raise AssessmentRequired(f"employer requires an online assessment ('{step.strip()}') - complete it by hand")
    # Fields must be VISIBLE and ENABLED: a frozen page (Cardinal Health) has the inputs in the DOM but
    # covered by grey placeholders, so merely counting them is not enough.
    if "information" in step:          # My Information always has the name fields
        return _usable(pg, "[data-automation-id='formField-legalName--firstName'] input")
    if "experience" in step:           # experience: upload control or Add buttons or the job fields
        return (_usable(pg, "[data-automation-id='formField-jobTitle'] input, input[type=file]")
                or pg.get_by_role("button", name=re.compile(r"^add", re.I)).count() > 0)
    # other steps: real fields, or no fields at all but the Next button is there (an information-only page).
    # Reloading such a page sent Workday back to step 1 (Maersk loop).
    return (pg.evaluate(_FIELD_COUNT_JS) >= 1
            or pg.locator("[data-automation-id='pageFooterNextButton']:visible").count() > 0)


class AssessmentRequired(Exception):
    pass


def _usable(pg, css: str) -> bool:
    return pg.evaluate("""(css) => [...document.querySelectorAll(css)].some(e => {
        const r = e.getBoundingClientRect();
        if (e.type !== 'file' && (r.width < 2 || r.height < 2)) return false;
        if (e.disabled || e.getAttribute('aria-disabled') === 'true') return false;
        if (e.type === 'file') return true;
        const x = r.left + r.width / 2, y = r.top + r.height / 2;
        if (y < 0 || y > innerHeight) return true;          // off-screen: can't hit-test, trust it
        const top = document.elementFromPoint(x, y);         // what a click here would actually hit
        return top === e || e.contains(top) || (top && top.contains(e)); })""", css)


class SiteFrozen(Skip):
    """The employer's page never becomes usable (also by hand). Not our technical failure:
    the employer is parked at once and the run moves on."""


def ensure_loaded(pg):
    """Page-load timeout: wait for the step's real fields; reload once; then quit the job.
    Stops a half-drawn Workday page (grey placeholders) from holding the run for minutes."""
    limit = SETTINGS.get("page_load_timeout_seconds", 40)
    for attempt in (1, 2):
        end = time.time() + limit
        while time.time() < end:
            if _step_loaded(pg):
                return
            pg.wait_for_timeout(1000)
        shot(pg, f"page_load_timeout_{attempt}")
        if attempt == 1:
            print(f"   page did not finish loading in {limit}s - reloading once")
            pg.reload(wait_until="domcontentloaded")
            pg.wait_for_timeout(4000)
    raise SiteFrozen(f"site frozen: form never became usable ({limit}s, reloaded once) - employer parked")


def run_steps(pg, live: bool, job_url: str) -> dict:
    global CURRENT_STEP
    prev_sig, refilled, repeats = None, set(), 0
    for n in range(1, 14):
        wait_settled(pg)
        ensure_loaded(pg)
        kind = step_kind(pg)
        CURRENT_STEP = kind
        print(f"   step {n}: {kind}")
        shot(pg, f"{n}_{kind}")
        sig = page_signature(pg)
        repeats = repeats + 1 if sig == prev_sig else 0
        # same page again after a re-fill, or 3x in a row even when no error banner is recognised
        if (sig == prev_sig and sig in refilled) or repeats >= 2:
            raise NeedsReview(f"stuck on '{kind}' page: " + (" | ".join(page_errors(pg))[:300] or "page did not advance"))
        prev_sig = sig
        if kind == "review":
            errs = page_errors(pg)
            if captcha_visible(pg):
                raise Skip("captcha at review")
            if errs:
                raise NeedsReview("errors on review: " + " | ".join(errs)[:300])
            if not live:
                return {"result": "dry_run_reached_review"}
            pg.locator("[data-automation-id='pageFooterNextButton']").click()
            ok_re = re.compile(r"successfully (submitted|applied)|application submitted|thank you for applying|"
                               r"Congratulations", re.I)
            text = ""
            for _ in range(20):                      # confirmation modal can take a while to render
                pg.wait_for_timeout(1000)
                text = pg.inner_text("body")
                if ok_re.search(text) or "Job_Application_ID" in pg.url:
                    shot(pg, "submitted")
                    return {"result": "applied", "url": pg.url}
            shot(pg, "submitted")
            raise NeedsReview("submit clicked but no confirmation seen: " + text[:200].replace("\n", " "))
        if kind == "info":
            fill_my_information(pg)
        elif kind == "experience":
            fill_my_experience(pg)
            missing = answer_questions(pg, questionnaire_only=True)   # e.g. WK asks sponsorship on this page
            if missing:
                raise NeedsReview("unanswered required questions: " + " || ".join(missing))
        elif kind == "terms":
            missing = answer_questions(pg)          # disclosures pages can hold required questions too (gender etc.)
            if missing:
                raise NeedsReview("unanswered required questions: " + " || ".join(missing))
            cb = wrap(pg, "formField-acceptTermsAndAgreements").locator("input[type=checkbox]").first
            if cb.count() and not cb.is_checked():
                human_click(pg, cb)
                log_qa("Terms and conditions / certification", "accepted (checked)", "rule")
        else:
            missing = answer_questions(pg)
            if missing:
                raise NeedsReview("unanswered required questions: " + " || ".join(missing))
        click_next(pg)
        errs = page_errors(pg)
        if errs:
            shot(pg, f"{n}_errors")
            if sig not in refilled:          # usually a timing issue: fill the same page once more
                refilled.add(sig)
                print(f"   page reported errors, re-filling once: {' | '.join(errs)[:150]}")
                continue
            raise NeedsReview(f"step '{kind}' errors: " + " | ".join(errs)[:300])
    raise NeedsReview("too many steps without reaching review")


# ------------------------------------------------------------------------ driver
ZOOM = SETTINGS.get("zoom", 0.8)   # whole browser rendered at 80% so the full form fits on screen


def launch(p, browser, fallback=False):
    # Scale the browser itself (not CSS zoom) so Playwright's click coordinates stay correct.
    try:
        if browser == "firefox":
            return p.firefox.launch(headless=False,
                                    firefox_user_prefs={"layout.css.devPixelsPerPx": str(ZOOM)})
        return p.chromium.launch(channel="chrome", headless=False,
                                 args=[f"--force-device-scale-factor={ZOOM}", "--start-maximized"])
    except Exception as e:
        if fallback:
            raise
        other = "chrome" if browser == "firefox" else "firefox"
        print(f"  {browser} failed to launch ({type(e).__name__}); falling back to {other}")
        return launch(p, other, fallback=True)


def new_page(b):
    """Page sized to the real (maximised) window instead of a fixed oversized viewport."""
    pg = b.new_context(no_viewport=True).new_page()
    pg.set_default_timeout(SETTINGS.get("action_timeout_ms", 15000))   # fail fast instead of 30s per missing element
    return pg


def process(pg, con, job, live, ident) -> dict:
    site = con.execute("SELECT * FROM workday_sites WHERE api_url=?", (job["api_url"],)).fetchone()
    if site_parked(con, job["api_url"]):             # also guards runs started before the employer was parked
        raise Skip(f"employer parked ({site['apply_mode']})")
    JOB.update(abroad=False, location="", db_location=job["location"] or "")
    if live and (not A["address_line1"] or not A["postal_code"]):
        raise NeedsReview("fill address_line1 and postal_code in config\\applicant.json before --live")
    state = open_application(pg, job["job_url"])
    if state == "captcha":
        C.set_site_mode(con, site["api_url"], "captcha", "visible captcha")
        raise Skip("captcha - site skipped")
    if state == "unknown":
        shot(pg, "unknown_state")
        raise NeedsReview("could not recognise page after clicking Apply")
    try:
        check_block(pg.locator("body").inner_text(timeout=5000)[:3000], site["host"])
    except SiteBlocked as e:
        raise Later(f"site blocked us ({e}) - no more activity to it for 45 min")
    if state == "account":
        C.set_site_mode(con, site["api_url"], "account", "needs account")
        known = C.site_status(site["host"], site["site"])
        if live and not signin_allowed(site["host"]):
            raise Later("sign-in limit for this employer this hour (human pace) - left pending")
        if not live and known not in ("registered", "registered_verified"):
            return {"result": "dry_run_account_required"}     # dry-run never creates accounts
        state = None
        if not live:
            # dry-run: signing in to an existing account is harmless and lets the forms be rehearsed
            print(f"   dry-run: signing in to known account ({known})")
            state = sign_in(pg, site, job["job_url"], ident, allow_activation=False)
        elif known and known != "not_registered":
            # registered before (maybe verified since): sign in with email first, create only if that fails
            print(f"   known account ({known}) - signing in with email")
            try:
                state = sign_in(pg, site, job["job_url"], ident)
            except BadLogin:
                raise                                    # account exists: creating another is pointless
            except NeedsReview as e:
                print(f"   sign-in did not work ({e}); trying Create Account")
                state = open_application(pg, job["job_url"])
                if state == "account":
                    state = register_and_sign_in(pg, site, job["job_url"], ident)
        else:
            state = register_and_sign_in(pg, site, job["job_url"], ident)
        if state != "form":
            shot(pg, "after_register")
            raise NeedsReview(f"after registration the form did not appear (state={state})")
    else:
        C.set_site_mode(con, site["api_url"], "guest", "")
    return run_steps(pg, live, job["job_url"])


TERMS = C.load_json("search_terms.json")


def eligible(job) -> tuple[bool, str]:
    """Title must match a keyword; location (when known) must be in an allowed place.
    Location matters because answers.json (e.g. sponsorship = No) is only valid for India jobs."""
    title = (job["title"] or "").lower()
    if not any(k.lower() in title for k in TERMS["apply_title_keywords"]):
        return False, "title not relevant"
    if any(k.lower() in title for k in TERMS.get("apply_title_exclude", [])):
        return False, "title excluded"
    # Location is NOT a filter: India and abroad are both applied to. Abroad postings are only skipped when
    # they legally exclude you (see posting_check), and answers switch to their 'abroad' variants.
    return True, ""


def req_id(url: str) -> str:
    """Workday requisition id = text after the last '_' of the job slug (Program-Manager_44097 -> 44097)."""
    slug = url.rstrip("/").split("/")[-1]
    return slug.rsplit("_", 1)[-1].lower() if "_" in slug else slug.lower()


def select_jobs(con, max_jobs: int, per_site: int, retry: bool = False) -> list:
    """Pending (and with retry: failed / needs_review) eligible jobs.
    Retries come first (they test the latest fix), then sites never attempted, max per_site each."""
    statuses = "('pending','failed','needs_review')" if retry else "('pending')"
    rows = con.execute(f"""
        SELECT j.*, (SELECT COUNT(*) FROM workday_jobs k WHERE k.api_url=j.api_url AND k.status!='pending') AS tried
        FROM workday_jobs j JOIN workday_sites s ON s.api_url=j.api_url
        WHERE j.status IN {statuses} AND s.apply_mode NOT IN ('captcha','blocked','parked','invalid')
        ORDER BY (j.status='pending'), tried, j.rowid""").fetchall()
    # one application per requisition: the same job can appear under several URLs
    done_ids = {(r[0].split("//")[1].split("/")[0], req_id(r[0]))
                for r in con.execute("SELECT job_url FROM workday_jobs WHERE status='applied'")}
    picked, per, filtered = [], {}, 0
    for r in rows:
        key = (r["job_url"].split("//")[1].split("/")[0], req_id(r["job_url"]))
        if key in done_ids:
            con.execute("UPDATE workday_jobs SET status='skipped', status_at=?, notes=? WHERE job_url=?",
                        (C.now(), "duplicate: already applied to this requisition under another URL", r["job_url"]))
            continue

        ok, _ = eligible(r)
        if not ok:                       # not persisted: changing keywords later re-includes these jobs
            filtered += 1
            continue
        if per.get(r["api_url"], 0) >= per_site:
            continue
        if any((p["job_url"].split("//")[1].split("/")[0], req_id(p["job_url"])) == key for p in picked):
            continue                          # same requisition twice in this batch
        per[r["api_url"]] = per.get(r["api_url"], 0) + 1
        picked.append(r)
        if len(picked) >= max_jobs:
            break
    con.commit()
    print(f"selection: {len(rows)} pending, {filtered} filtered out by title/location, {len(picked)} picked")
    return picked


def park_frozen(con, job, note):
    site_row = con.execute("SELECT * FROM workday_sites WHERE api_url=?", (job["api_url"],)).fetchone()
    if site_row:
        C.record_stuck(con, site_row, job["job_url"], job["title"], "site_frozen", note, CURRENT_STEP,
                       str(SHOT_DIR), park_after=1)
        print(f"   employer parked (site frozen): {site_row['host']}")


def site_parked(con, api_url) -> bool:
    r = con.execute("SELECT apply_mode FROM workday_sites WHERE api_url=?", (api_url,)).fetchone()
    return bool(r) and r[0] in ("parked", "captcha", "blocked", "invalid")


def run_isolated(con, jobs, a):
    """One child process per job. If a job does not finish within job_timeout_seconds (stuck on some
    page/widget), kill it and its browser, record it as stuck, and continue with the next job."""
    import subprocess
    tmo = SETTINGS.get("job_timeout_seconds", 420)
    every = SETTINGS.get("ntfy_every_n_applied", 20)
    run_start, notified, t0 = C.now(), 0, time.time()

    def progress_ping(done_jobs: int):
        nonlocal notified
        applied = con.execute("SELECT COUNT(*) FROM workday_jobs WHERE status='applied' AND status_at >= ?",
                              (run_start,)).fetchone()[0]
        if a.live and every and applied // every > notified:
            notified = applied // every
            mins = int((time.time() - t0) / 60)
            C.notify(f"Workday job applications: {applied} applied so far",
                     f"{applied} applications so far this run ({done_jobs} of {len(jobs)} jobs processed, {mins} min).",
                     tags="chart_with_upwards_trend", priority="low")

    hard_stop = SETTINGS.get("run_hard_stop_minutes", 240) * 60   # human pace makes runs long: stop in time
    for done, job in enumerate(jobs, 1):
        if done > 1:
            progress_ping(done - 1)
            if time.time() - t0 > hard_stop:
                print(f"   hard stop: {hard_stop // 60} min reached - remaining jobs stay pending for the next run")
                break
            pause("between_jobs", print)                 # human speed between applications
        if site_parked(con, job["api_url"]):          # parked during this run (e.g. frozen site): skip the rest
            print(f"   skip (employer parked this run): {job['title']}")
            continue
        args = [sys.executable, "-u", __file__, "--job", job["job_url"], "--browser", a.browser]
        if a.live:
            args.append("--live")
        # Own process group on Mac so a stuck job and its Chrome can be killed together
        child = subprocess.Popen(args, start_new_session=(os.name != "nt"))
        try:
            child.wait(timeout=tmo)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"], capture_output=True)
            else:
                import signal
                try:
                    os.killpg(child.pid, signal.SIGKILL)   # job process + the Chrome it started
                except ProcessLookupError:
                    pass
            note = f"stuck: did not finish within {tmo}s - quit and moved on (see latest logs\\jobs folder)"
            print(f"   -> {note}")
            C.set_job_status(con, job["job_url"], "needs_review", note)
            shots = max((p for p in (C.LOGS / "jobs").glob("*") if p.is_dir()), key=lambda p: p.stat().st_mtime, default="")
            res = {"result": "stuck", "why": note, "job_url": job["job_url"], "title": job["title"],
                   "live": a.live, "at": C.now(), "screenshots": str(shots)}
            site_row = con.execute("SELECT * FROM workday_sites WHERE api_url=?", (job["api_url"],)).fetchone()
            if site_row and C.record_stuck(con, site_row, job["job_url"], job["title"], "stuck", note,
                                           "timeout", str(shots), SETTINGS.get("stuck_park_after", 2)):
                print(f"   employer parked: {site_row['host']}")
            (RESULTS / f"result_{int(time.time())}.json").write_text(json.dumps(res, indent=2), encoding="utf8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="really register/submit (default: dry-run)")
    ap.add_argument("--max", type=int, default=SETTINGS["max_per_run"])
    ap.add_argument("--job", help="apply to this specific job URL (must be in DB)")
    ap.add_argument("--retry", action="store_true", help="also retry failed / needs_review jobs (after a fix)")
    ap.add_argument("--unpark", metavar="TENANT", help="re-enable a parked employer after fixing its case, e.g. --unpark jci")
    ap.add_argument("--per-site", type=int, default=SETTINGS.get("per_site_per_run", 1),
                    help="max jobs per company per run (learn each site on one job first)")
    ap.add_argument("--browser", default=SETTINGS["browser"], choices=["chrome", "firefox"])
    a = ap.parse_args()

    con = C.db()
    if a.unpark:
        print(f"unparked {C.unpark(con, a.unpark)} site(s) for tenant '{a.unpark}'")
        return
    ident = C.get_identity(A["email"], A["first_name"])
    if a.job:
        jobs = con.execute("SELECT * FROM workday_jobs WHERE job_url=?", (a.job,)).fetchall()
    else:
        jobs = select_jobs(con, a.max, a.per_site, a.retry)
    if not jobs:
        print("No pending jobs. Run Script 2 first (with --expand).")
        return
    print(f"{'LIVE' if a.live else 'DRY-RUN'}: {len(jobs)} job(s)")
    if not a.job:                       # several jobs: run each one isolated with a hard time limit
        run_isolated(con, jobs, a)
        return
    with sync_playwright() as p:
        b = launch(p, a.browser)
        for job in jobs:
            if job["status"] == "applied":
                print("already applied, skipping:", job["job_url"])
                continue
            print(f"\n>> {job['title']} | {job['job_url']}")
            global SHOT_DIR
            SHOT_DIR = C.LOGS / "jobs" / f"{time.strftime('%Y%m%d_%H%M%S')}_{job['job_url'].split('//')[1].split('.')[0]}"
            SHOT_DIR.mkdir(parents=True, exist_ok=True)
            pg = new_page(b)
            FALLBACKS.clear()
            QA.clear()
            try:
                res = process(pg, con, job, a.live, ident)
                status = "applied" if res["result"] == "applied" else "pending"
                C.set_job_status(con, job["job_url"], status, res["result"])
            except AssessmentRequired as e:
                # not a technical failure and not retried automatically: the test must be taken by you
                res = {"result": "skipped", "why": str(e)}
                C.set_job_status(con, job["job_url"], "skipped", str(e))
            except (SiteFrozen, BadLogin) as e:
                res = {"result": "needs_review" if isinstance(e, BadLogin) else "skipped", "why": str(e)}
                C.set_job_status(con, job["job_url"], res["result"], str(e))
                park_frozen(con, job, str(e))
            except Later as e:
                res = {"result": "later", "why": str(e)}
                print(f"   later: {e}")                  # status stays 'pending'
            except Skip as e:
                res = {"result": "skipped", "why": str(e)}
                C.set_job_status(con, job["job_url"], "skipped", str(e))
            except NeedsReview as e:
                res = {"result": "needs_review", "why": str(e)}
                C.set_job_status(con, job["job_url"], "needs_review", str(e))
                save_html(pg)
            except Exception as e:
                shot(pg, "exception")
                save_html(pg)
                # a click that waits forever for "visible, enabled" on a page whose fields are not usable
                # = the same frozen-site scenario, detected mid-step instead of at step start
                try:
                    frozen = "visible, enabled" in str(e) and not _step_loaded(pg)
                except Exception:
                    frozen = False
                if frozen:
                    note = "site frozen: field never became clickable (also unusable by hand) - employer parked"
                    res = {"result": "skipped", "why": note}
                    C.set_job_status(con, job["job_url"], "skipped", note)
                    park_frozen(con, job, note)
                    res.update(job_url=job["job_url"], title=job["title"], live=a.live, at=C.now(),
                               screenshots=str(SHOT_DIR), fallbacks=list(FALLBACKS), step=CURRENT_STEP)
                    (RESULTS / f"result_{int(time.time())}.json").write_text(json.dumps(res, indent=2), encoding="utf8")
                    print("   ->", res["result"], note)
                    pg.context.close()
                    continue
                res = {"result": "failed", "why": f"{type(e).__name__}: {str(e)[:300]}"}
                C.set_job_status(con, job["job_url"], "failed", res["why"])
            res.update(job_url=job["job_url"], title=job["title"], live=a.live, at=C.now(), screenshots=str(SHOT_DIR),
                       fallbacks=list(FALLBACKS), step=CURRENT_STEP)
            if a.live and res["result"] in ("needs_review", "failed"):
                site_row = con.execute("SELECT * FROM workday_sites WHERE api_url=?", (job["api_url"],)).fetchone()
                if site_row and C.record_stuck(con, site_row, job["job_url"], job["title"], res["result"], res["why"],
                                               CURRENT_STEP, str(SHOT_DIR), SETTINGS.get("stuck_park_after", 2)):
                    print(f"   employer parked (stuck {SETTINGS.get('stuck_park_after', 2)}x): {site_row['host']}")
            for f in FALLBACKS:
                print("   guessed:", f)
            if QA:
                res["qa"] = list(QA)
                try:
                    write_qa_log(job, res["result"] + ("" if a.live else " (dry-run)"))
                except Exception as e:
                    print("   qa log write failed:", e)
            if a.live and SETTINGS.get("ntfy_each_job", True):
                company = job["job_url"].split("//")[1].split(".")[0]
                icon = {"applied": "white_check_mark", "skipped": "fast_forward"}.get(res["result"], "warning")
                C.notify(f"{res['result']}: {company}",
                         f"{job['title']}\n{JOB.get('location') or job['location'] or ''}\n{(res.get('why') or '')[:200]}",
                         tags=icon, priority="low")
            (RESULTS / f"result_{int(time.time())}.json").write_text(json.dumps(res, indent=2), encoding="utf8")
            print("   ->", res["result"], res.get("why", ""))
            pg.context.close()
        b.close()


if __name__ == "__main__":
    main()

