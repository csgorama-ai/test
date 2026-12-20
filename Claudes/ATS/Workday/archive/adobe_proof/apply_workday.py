"""Workday guest apply (Adobe test job). Dry-run by default; --live submits.

Usage: python src/apply_workday.py [--live]
"""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright, Page

ROOT = Path(__file__).resolve().parent.parent
JOB = "https://adobe.wd5.myworkdayjobs.com/en-US/external_experienced/job/Bangalore/Senior-Program-Manager_R173828-1"
CV = ROOT / "CV" / "Sandeep_CV.docx"
LIVE = "--live" in sys.argv

A = dict(first="Sandeep", last="Jain", email="jainsandeep729@gmail.com", phone="9860090620",
         phone_code="India (+91)", city="Pune", state="Mah.r.shtra", postal="411001",
         address="Pune")


def shot(pg: Page, name: str):
    pg.screenshot(path=str(ROOT / "logs" / f"wd_{name}.png"), full_page=True)


def dump(pg: Page, name: str):
    """Print visible form fields + validation errors for the current step."""
    info = pg.evaluate("""() => [...document.querySelectorAll('[data-automation-id^=formField]')]
      .filter(w => w.offsetWidth || w.offsetHeight).map(w => ({
        id: w.getAttribute('data-automation-id'),
        label: ((w.querySelector('label')||{}).innerText||'').slice(0,90),
        value: [...w.querySelectorAll('input,button[aria-haspopup]')].map(e => (e.value||e.innerText||'').slice(0,25)).join('|')}))""")
    errs = pg.evaluate("""() => [...document.querySelectorAll('[data-automation-id=errorMessage],[role=alert]')]
      .map(e => e.innerText.trim()).filter(Boolean)""")
    print(f"--- {name}: {len(info)} fields; errors={errs}")
    for f in info:
        print("   ", f["id"], "|", f["label"], "|", f["value"])
    shot(pg, name)


def wrap(pg, fid):
    return pg.locator(f"[data-automation-id='{fid}']").first


def type_into(pg, fid, text):
    el = wrap(pg, fid).locator("input").first
    el.click()
    el.fill(text)


def pick_dropdown(pg, fid, option_text):
    """Workday single-select button -> listbox option."""
    btn = wrap(pg, fid).locator("button").first
    if option_text.lower() in (btn.inner_text() or "").lower():
        return  # already selected (e.g. defaults)
    btn.scroll_into_view_if_needed()
    btn.click(force=True)
    pg.wait_for_timeout(1000)
    # Options are plain list items (no role); match exact visible text.
    pg.get_by_text(re.compile(f"^({option_text})", re.I)).last.click()
    pg.wait_for_timeout(500)


def pick_search(pg, fid, text, choose=None):
    """Workday searchable multi-select input: type, Enter, choose option."""
    el = wrap(pg, fid).locator("input").first
    el.click()
    el.fill(choose or text)
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(1200)
    opts = pg.locator("[role=option]")
    target = opts.filter(has_text=choose) if choose else opts
    if target.count():
        target.first.click()
        pg.wait_for_timeout(500)
    else:  # no genuine match: clear the typed text rather than pick a wrong option
        el.fill("")
        pg.keyboard.press("Escape")


def next_step(pg):
    pg.locator("[data-automation-id='pageFooterNextButton']").click()
    pg.wait_for_timeout(4000)


def fill_my_information(pg):
    pick_search(pg, "formField-source", "LinkedIn", choose="LinkedIn")
    wrap(pg, "formField-candidateIsPreviousWorker").locator("input[value='false']").check(force=True)
    type_into(pg, "formField-legalName--firstName", A["first"])
    type_into(pg, "formField-legalName--lastName", A["last"])
    type_into(pg, "formField-addressLine1", A["address"])
    type_into(pg, "formField-city", A["city"])
    type_into(pg, "formField-postalCode", A["postal"])
    pick_dropdown(pg, "formField-countryRegion", A["state"])
    type_into(pg, "formField-emailAddress", A["email"])
    pick_dropdown(pg, "formField-phoneType", "Mobile")
    # Country phone code defaults to India (+91) once country = India; verify in dump.
    type_into(pg, "formField-phoneNumber", A["phone"])


def type_date(pg, fid, digits):
    """Workday date spinbuttons: click first segment and type digits (MMYYYY / YYYY)."""
    w = wrap(pg, fid)
    month, year = (digits[:2], digits[2:]) if len(digits) == 6 else (None, digits)
    if month:
        m = w.locator("[data-automation-id='dateSectionMonth-input']").first
        m.evaluate("e => e.scrollIntoView({block:'center'})"); m.focus(); pg.keyboard.type(month, delay=80)
    y = w.locator("[data-automation-id='dateSectionYear-input']").first
    y.focus(); pg.keyboard.press("Control+A"); pg.keyboard.type(year, delay=80)
    pg.wait_for_timeout(300)


def fill_my_experience(pg):
    type_into(pg, "formField-jobTitle", "Operations Manager")
    type_into(pg, "formField-companyName", "Unique Schools App India LLP")
    type_into(pg, "formField-location", "Pune, India")
    type_date(pg, "formField-startDate", "042023")
    type_date(pg, "formField-endDate", "102026")
    wrap(pg, "formField-roleDescription").locator("textarea").first.fill(
        "Established and scaled the India GCC from 5 to 50 people; led ISO 27001 readiness; "
        "set product direction and delivery priorities across Ireland HQ and Pune engineering.")
    type_into(pg, "formField-schoolName", "Indian Institute of Management, Lucknow")
    pick_dropdown(pg, "formField-degree", "Master|Post|Diploma")
    pick_search(pg, "formField-fieldOfStudy", "Business Administration", choose="Business Administration")
    type_date(pg, "formField-firstYearAttended", "1989")
    type_date(pg, "formField-lastYearAttended", "1991")
    pg.locator("input[type=file]").first.set_input_files(str(CV))
    pg.wait_for_timeout(4000)
    type_into(pg, "formField-linkedInAccount", "https://www.linkedin.com/in/jain35")


def q_wrap(pg, text):
    return pg.locator("[data-automation-id^='formField']").filter(has_text=text).first


def answer_select(pg, text, option="Yes"):
    btn = q_wrap(pg, text).locator("button").first
    btn.scroll_into_view_if_needed()
    btn.click(force=True)
    pg.wait_for_timeout(800)
    pg.get_by_text(re.compile(f"^{option}$")).last.click()
    pg.wait_for_timeout(400)


def fill_questions(pg):
    answer_select(pg, "legal age", "Yes")
    q_wrap(pg, "worked at Adobe in the following").get_by_text("I have not worked for Adobe").click()
    answer_select(pg, "background check", "Yes")
    answer_select(pg, "documentation establishing", "Yes")
    # Optional relocation question intentionally left unanswered.


def finish(pg):
    """Accept T&Cs, go to Review, submit only if --live and no errors/captcha."""
    wrap(pg, "formField-acceptTermsAndAgreements").locator("input[type=checkbox]").check(force=True)
    next_step(pg)
    dump(pg, "7_review")
    body = pg.inner_text("body")
    captcha = pg.locator("iframe[src*='captcha']").count() > 0
    errs = pg.locator("[data-automation-id=errorMessage]").count()
    result = {"job": JOB, "live": LIVE, "captcha": captcha, "errors_on_review": errs,
              "submitted": False, "confirmation": None, "url": pg.url}
    if LIVE and not captcha and not errs:
        pg.locator("[data-automation-id='pageFooterNextButton']").click()  # "Submit"
        pg.wait_for_timeout(8000)
        shot(pg, "8_after_submit")
        text = pg.inner_text("body")
        m = re.search(r"(application (has been )?submitted|thank you for applying|Congratulations)", text, re.I)
        result.update(submitted=bool(m), confirmation=m.group(0) if m else None, url=pg.url)
        result["body_excerpt"] = text[:400]
    (ROOT / "data" / "apply_result.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result, indent=2))


def main():
    with sync_playwright() as p:
        b = p.firefox.launch(headless=False)
        pg = b.new_context(viewport={"width": 1280, "height": 1400}).new_page()
        pg.goto(JOB, wait_until="domcontentloaded")
        pg.wait_for_timeout(5000)
        pg.locator("[data-automation-id='adventureButton']").first.click()
        pg.wait_for_timeout(3000)
        m = pg.locator("[data-automation-id='applyManually']")
        if m.count():
            m.first.click()
        pg.wait_for_selector("[data-automation-id='pageFooterNextButton']", timeout=30000)
        pg.wait_for_timeout(3000)
        fill_my_information(pg)
        dump(pg, "1_myinfo_filled")
        next_step(pg)
        dump(pg, "2_after_next")
        fill_my_experience(pg)
        dump(pg, "3_exp_filled")
        next_step(pg)
        dump(pg, "4_questions")
        fill_questions(pg)
        dump(pg, "5_questions_filled")
        next_step(pg)
        dump(pg, "6_after_questions")
        finish(pg)
        input("Inspect browser; press Enter to close...") if "--hold" in sys.argv else None
        b.close()


if __name__ == "__main__":
    main()









