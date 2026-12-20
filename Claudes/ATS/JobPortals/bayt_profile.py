"""Complete the Bayt profile once (Experience step of the Easy Apply wizard / CV) from ATS/config/applicant.json,
so Easy Apply no longer asks for it. Bayt dropdowns are hidden <select> elements behind a styled box: their
value is set and a change event fired. Nothing is submitted for a job.
    python3 bayt_profile.py            # look: open the wizard from one job, list its fields (no changes)
    python3 bayt_profile.py --save     # fill the Experience step with the real latest job and save it
    python3 bayt_profile.py --cv-education   # 2026-12-13: add Education on the CV page itself (mycvs), then verify
2026-12-13: Bayt mailed "Employers want to see your education": the wizard save (--save) did not stay on the CV
(CV 37% complete, no education). --cv-education uses the CV page's own Education "Add" form instead.
"""
from __future__ import annotations
import re
import sys
from playwright.sync_api import sync_playwright
import portal_common as P
from apply_portal import click_text

J = P.A["latest_job"]
MON = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
       "November", "December"]
SELECTS_JS = """() => [...document.querySelectorAll('select')].map(s => ({id: s.id, name: s.name,
  n: s.options.length, first: [...s.options].slice(0, 6).map(o => o.text.trim()), value: s.value}))"""


def set_select(pg, name_part: str, want: str) -> str:
    """Pick the option whose text starts with / contains `want` in the select whose name contains name_part."""
    return pg.evaluate("""([np, want]) => {
      const s = [...document.querySelectorAll('select')].find(x => (x.name + ' ' + x.id).toLowerCase().includes(np));
      if (!s) return 'no select ' + np;
      const w = want.toLowerCase();
      const o = [...s.options].find(o => o.text.trim().toLowerCase() === w)
             || [...s.options].find(o => o.text.trim().toLowerCase().startsWith(w))
             || [...s.options].find(o => o.text.trim().toLowerCase().includes(w));
      if (!o) return 'no option ' + want;
      s.value = o.value; s.dispatchEvent(new Event('change', {bubbles: true}));
      const vis = s.parentElement && s.parentElement.querySelector('input[data-input]');
      if (vis) vis.value = o.text.trim();
      return 'ok ' + o.text.trim();
    }""", [name_part.lower(), want])


def ui_pick(pg, run, name: str, want: str) -> bool:
    """Bayt's searchable dropdown: click its visible box, type, click the matching option (fires its own events)."""
    box = pg.locator(f"select[name='{name}']").locator("xpath=..").locator("input[data-input], input.input").first
    if not box.count():
        return False
    P.think()
    box.evaluate("e => e.scrollIntoView({block: 'center'})")    # the fixed top menu covers fields near the top
    pg.wait_for_timeout(600)
    try:
        box.click(timeout=6000)
    except Exception:
        box.click(force=True, timeout=6000)
    pg.wait_for_timeout(1200)
    try:
        pg.keyboard.type(want, delay=90)
    except Exception:
        pass
    pg.wait_for_timeout(2500)
    if name.startswith("EducationForm"):
        pg.screenshot(path=str(run.dir / f"popover_{name.split('[')[-1].rstrip(']')}.png"))
        run.log("  popover options:", pg.evaluate("""() => [...document.querySelectorAll('li, [role=option]')].filter(e => {
            const r = e.getBoundingClientRect(); return r.width > 0 && /india/i.test(e.innerText || ''); })
            .map(e => (e.tagName + '.' + String(e.className).slice(0, 40) + ' ' + (e.innerText || '').trim().slice(0, 30)))"""))
    opt = pg.locator("li.is-active:visible, [role=option]:visible, li:visible").filter(
        has_text=re.compile(rf"^\s*{re.escape(want)}\s*$", re.I))           # exact text (not 'India - Pune')
    if not opt.count():
        opt = pg.locator("[role=option]:visible, li:visible").filter(has_text=re.compile(rf"^\s*{re.escape(want)}\b", re.I))
    if opt.count():
        P.think()
        try:
            opt.first.click(timeout=6000)
        except Exception:
            opt.first.click(force=True, timeout=6000)
        pg.wait_for_timeout(1500)
        val = pg.locator(f"select[name='{name}']").first.evaluate("e => e.value")
        if val:
            run.log(f"  {name}: picked {want} (widget)")
            return True
        run.log(f"  {name}: option click did not set it - trying the keyboard")
        P.think(); box.evaluate("e => e.scrollIntoView({block: 'center'})"); box.click(force=True)
        pg.wait_for_timeout(1000); pg.keyboard.type(want, delay=90); pg.wait_for_timeout(2000)
        pg.keyboard.press("ArrowDown"); pg.keyboard.press("Enter"); pg.wait_for_timeout(1500)
        val = pg.locator(f"select[name='{name}']").first.evaluate("e => e.value")
        run.log(f"  {name}: keyboard -> value {val!r}")
        return bool(val)
    pg.keyboard.press("Escape")
    run.log(f"  {name}: no '{want}' option in the widget")
    return False


def education(pg, run) -> int:
    """Education step: Master's degree chip (PGDM = MBA-equivalent), institution, country, major, graduation."""
    E = P.A.get("education", {})
    chip = pg.locator(":not(option)").filter(has_text=re.compile(r"^\s*Master.s degree\s*$", re.I))
    if pg.locator("select[name='EducationForm[degree]']").count():   # CV page (2026-12-13): a dropdown, not chips
        if not ui_pick(pg, run, "EducationForm[degree]", "Master's degree"):
            run.log("  degree:", set_select(pg, "educationform[degree]", "Master"))
    elif chip.count():
        P.think(); chip.first.click(); run.log("  education level: Master's degree")
    for ph, v in (("E.g., Harvard University", E.get("school", "")), ("E.g., Accounting", E.get("field", ""))):
        loc = pg.locator(f"input[placeholder='{ph}']").first
        if loc.count() and not loc.input_value():
            P.think(); loc.press_sequentially(v, delay=80); run.log(f"  {ph[:20]} -> {v}")
    ui_pick(pg, run, "EducationForm[educationCountry]", "India")
    # graduation month is not in applicant.json: May of the final year (end of the 1989-91 programme)
    run.log("  month:", set_select(pg, "completionmonth", "May"), "| year:", set_select(pg, "completionyear", E.get("to_year", "")))
    run.snapshot(pg, "education_filled")
    P.pause("between_steps", run.log)
    btn = pg.get_by_role("button", name=re.compile(r"^\s*Save\s*$")).last
    P.think(); btn.evaluate("e => e.scrollIntoView({block: 'center'})"); btn.click(timeout=8000)
    pg.wait_for_timeout(7000)
    errs = pg.locator("text=/is required|invalid/i").all_inner_texts()
    run.log("  education saved; errors:", errs[:5])
    run.snapshot(pg, "after_education")
    pg.screenshot(path=str(run.dir / "after_education_full.png"), full_page=True)
    return 0


CV_URL = "https://www.bayt.com/en/mycvs/?cv_id=103194788"
def section_add(pg, run, title: str) -> bool:
    """Click the '+ Add' of the CV card whose heading is `title` (each CV section is a card with its own Add)."""
    ok = pg.evaluate("""(title) => {
      const hs = [...document.querySelectorAll('h1,h2,h3,h4,div,span')].filter(e => e.children.length === 0
                  && (e.innerText || '').trim().toLowerCase() === title.toLowerCase() && e.getClientRects().length);
      for (const h of hs) {
        let card = h;
        for (let k = 0; k < 6 && card; k++) {
          card = card.parentElement;
          const add = card && [...card.querySelectorAll('a,button,span')].find(b => /^\\s*\\+?\\s*Add\\s*$/i.test(b.innerText || '')
                                                                                && b.getClientRects().length);
          if (add) { add.scrollIntoView({block: 'center'}); add.setAttribute('data-sj-add', '1'); return true; }
        }
      }
      return false; }""", title)
    if not ok:
        run.log(f"  no Add button found for '{title}'"); return False
    P.think()
    pg.locator("[data-sj-add='1']").first.click(timeout=8000)
    pg.wait_for_timeout(4000)
    run.log(f"  clicked Add on '{title}'")
    return True
def cv_education(pg, run) -> int:
    why = P.goto(run, pg, CV_URL, "my CV")
    if why:
        run.log("STOP:", why); return 2
    pg.wait_for_timeout(6000)
    if re.search(r"Indian Institute of Management", pg.locator("body").inner_text(), re.I):
        run.log("education already on the CV - nothing to do"); return 0
    if not section_add(pg, run, "Education"):
        pg.screenshot(path=str(run.dir / "no_education_add.png"), full_page=True); return 3
    try:
        pg.wait_for_selector("select[name^='EducationForm'], input[placeholder='E.g., Harvard University']", state="attached", timeout=15000)
    except Exception:
        run.log("  education form did not open"); pg.screenshot(path=str(run.dir / "no_form.png"), full_page=True); return 3
    run.log("  form fields:", [s["name"] for s in pg.evaluate(SELECTS_JS)])
    education(pg, run)
    P.pause("between_pages", run.log)
    P.goto(run, pg, CV_URL, "my CV (verify)")
    pg.wait_for_timeout(6000)
    body = pg.locator("body").inner_text()
    ok = bool(re.search(r"Indian Institute of Management", body, re.I))
    pct = (re.search(r"(\d{1,3})%", body) or [None, "?"])[1]
    run.log(f"VERIFY after reload: education on CV = {ok}; CV {pct}% complete")
    pg.screenshot(path=str(run.dir / "cv_after.png"), full_page=True)
    return 0 if ok else 4
def main() -> int:
    save = "--save" in sys.argv
    if "--cv-education" in sys.argv:
        run = P.Run("bayt")
        with sync_playwright() as pw:
            ctx, pg = P.open_portal(pw, "bayt")
            try:
                return cv_education(pg, run)
            finally:
                ctx.close()
    run = P.Run("bayt")
    with sync_playwright() as pw:
        ctx, pg = P.open_portal(pw, "bayt")
        try:
            from signin_portal import signin
            run.log("sign in:", signin(pw, "bayt", ctx, pg))     # Bayt's sign-in ends when the browser closes
            why = P.goto(run, pg, "https://www.bayt.com/en/uae/jobs/head-of-special-projects-5504621", "job page")
            if why:
                run.log("STOP:", why); return 2
            for attempt in range(2):
                run.log("easy apply:", click_text(pg, re.compile(r"^\s*Easy Apply\s*$", re.I)))
                try:
                    pg.wait_for_selector("select[name^='experienceForm'], select[name^='EducationForm']", state="attached", timeout=20000)
                    break
                except Exception:
                    run.log("  wizard not open yet")
            pg.wait_for_timeout(2000)
            run.snapshot(pg, "wizard")
            sels = pg.evaluate(SELECTS_JS)
            for s in sels:
                run.log(f"  select {s['name'] or s['id']}: {s['n']} options {s['first']}")
            if not save:
                return 0
            if pg.locator("select[name^='EducationForm']").count():
                return education(pg, run)
            put = lambda sel, v: (pg.locator(sel).first.fill(v), run.log(f"  {sel} = {v}"))
            for sel, v in (("input[name='experienceForm[jobTitle]'], input[name*='itle' i]:visible", J["title"]),
                           ("input[placeholder='Enter company name']", J["company"]),
                           ("textarea[placeholder^='Provide a description']", J.get("description", ""))):
                loc = pg.locator(sel).first
                if loc.count():
                    P.think(); loc.fill(""); loc.press_sequentially(v, delay=80); run.log(f"  {sel[:30]} = {v}")
            for np, v in (("companyind", "Information Technology"), ("[country]", "India"),
                          ("startmonth", MON[int(J["from"][:2]) - 1]), ("startyear", J["from"][2:]),
                          ("endmonth", MON[int(J["to"][:2]) - 1]), ("endyear", J["to"][2:])):
                if np == "companyind" and set_select(pg, np, "Information Technology").startswith("no option"):
                    v = "IT"
                run.log(f"  {np}: {set_select(pg, np, v)}")
            ui_pick(pg, run, "experienceForm[country]", "India")
            pg.wait_for_timeout(2500)
            if ui_pick(pg, run, "experienceForm[city]", "Pune"):
                r = "ok (widget)"
            for _ in range(0 if 'r' in dir() else 6):        # fallback: plain select
                pg.wait_for_timeout(1500)
                r = set_select(pg, "[city]", "Pune")
                if r.startswith("ok"):
                    break
            run.log(f"  city: {r}")
            wt = pg.get_by_text(re.compile(r"^\s*Onsite\s*$"))
            if wt.count():
                P.think(); wt.first.click(); run.log("  work type: Onsite")
            run.snapshot(pg, "wizard_filled")
            P.pause("between_steps", run.log)
            btn = pg.get_by_role("button", name=re.compile(r"^\s*Save\s*$")).last
            P.think(); btn.scroll_into_view_if_needed(); btn.click(timeout=8000); run.log("  clicked the form's Save")
            pg.wait_for_timeout(7000)
            run.snapshot(pg, "after_save")
            errs = pg.locator("text=/is required|invalid/i").all_inner_texts()
            run.log("  errors:", errs[:5])
            pg.screenshot(path=str(run.dir / "after_save_full.png"), full_page=True)
            if not errs:                 # same session: Education -> personal details -> Finish
                from bayt_profile_steps import run_steps
                run_steps(pg, run, True)
        finally:
            run.log("dir:", run.dir)
            ctx.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
