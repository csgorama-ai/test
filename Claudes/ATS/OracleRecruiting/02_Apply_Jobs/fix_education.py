"""Fix the Education entries of the Oracle draft profile (Degree is the missing field), delete the PMP entry.
Never submits."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apply_oracle_job as J  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

JOB = sys.argv[1] if len(sys.argv) > 1 else "https://eeho.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_45001/job/348190"

# school text on the tile -> (typed search, option regex) for the Degree dropdown
# school on the tile -> searches to type, option preferences (best first), major to use if empty
DEGREES = [
    (r"Indian Institute of Management", ["MBA", "Business", "Diploma", "Post"],
     [r"^MBA\b|Master of Business Admin", r"PGDM|Post ?Graduate Diploma", r"Post ?Graduate"], "Business Administration"),
    (r"Indian Institute of Technology", ["Technology", "BT", "Engineering"],
     [r"Bachelor of Technology|^BT\b|B\.? ?Tech", r"Bachelor of Engineering|^BE\b"], "Engineering"),
]

# Edit/Delete buttons carry no entry name; label each with the text of the tile that contains it
BUTTONS = r"""() => [...document.querySelectorAll('button')].map((b, i) => {
    const label = (b.getAttribute('aria-label') || b.title || '').trim();
    let n = b, ctx = '';
    for (let k = 0; k < 6 && n; k++) { n = n.parentElement; ctx = ((n && n.innerText) || '').trim(); if (ctx.length > 12) break; }
    return {i, label: label + ' :: ' + ctx.replace(/\s+/g, ' ').slice(0, 120)};
  }).filter(x => /^(edit|delete)\b/i.test(x.label))"""


def click_button_index(pg, i):
    # hover-only buttons: click through the DOM
    pg.evaluate("i => document.querySelectorAll('button')[i].click()", i)


def set_degree(pg, typed_list, prefs):
    """Collect options from several searches, then pick by preference order (never a loose first match)."""
    inp = pg.locator("input[name=contentItemId]:visible").first
    lb = inp.get_attribute("aria-controls")
    for pref in prefs:
        for typed in typed_list:
            inp.click(); inp.fill(""); inp.type(typed, delay=60)
            opts = pg.locator(f'[id="{lb}"] [role=gridcell]')
            for _ in range(10):
                pg.wait_for_timeout(400)
                if opts.count():
                    break
            texts = [t.strip() for t in opts.all_inner_texts()]
            for idx, t in enumerate(texts):
                if re.search(pref, t, re.I):
                    opts.nth(idx).click()
                    pg.wait_for_timeout(800)
                    J.log(f"  degree: picked {t!r} (search {typed!r})")
                    return t
            J.log(f"  degree search {typed!r}: {texts[:10]}")
    inp.press("Escape")
    return None


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
        pg = b.new_page(viewport={"width": 1280, "height": 1000})
        pg.set_default_timeout(15000)
        try:
            J.authenticate(pg, JOB)
            pg.wait_for_timeout(3000)
            pg.locator("button.apply-flow-pagination__button:has-text('Next'):visible").first.click()
            pg.wait_for_url(re.compile(r"/apply/section/2"), timeout=20000)
            pg.wait_for_timeout(5000)

            btns = pg.evaluate(BUTTONS)
            J.log("edit/delete buttons:", [b_["label"][:60] for b_ in btns][:30])

            for school_rx, typed, pick, major_default in DEGREES:
                btns = pg.evaluate(BUTTONS)
                cand = [x for x in btns if re.search(r"edit", x["label"], re.I) and re.search(school_rx, x["label"], re.I)]
                if not cand:
                    J.log(f"no edit button labelled with {school_rx!r}"); continue
                if "Fields to fix" not in cand[0]["label"]:
                    J.log(f"{school_rx}: already complete, skipping"); continue
                click_button_index(pg, cand[0]["i"])
                pg.wait_for_timeout(2500)
                # list every field of the open entry form (required + current value)
                rows = pg.evaluate(r"""() => [...document.querySelectorAll('label')].filter(l => l.getBoundingClientRect().width > 0)
                    .map(l => { const c = l.htmlFor && document.getElementById(l.htmlFor);
                      const req = /required/.test(l.className) || !!l.querySelector('[class*=required]') || (c && c.getAttribute('aria-required') === 'true');
                      return (req ? 'REQ ' : '    ') + (l.innerText||'').replace(/\*/g,'').trim().replace(/\s+/g,' ').slice(0,45)
                             + ' | name=' + ((c && c.name) || '-') + ' | value=' + (c && 'value' in c ? JSON.stringify(c.value) : '-'); })""")
                J.log("entry form fields:")
                for r_ in rows:
                    if not re.search(r"Upload|Link 1|Cover Letter|Attachment", r_):
                        print("      ", r_, flush=True)
                school = pg.locator("input[name=educationalEstablishment]:visible").first.input_value()
                major = pg.locator("input[name=major]:visible").first.input_value()
                J.log(f"editing: school={school!r} major={major!r}")
                if not re.search(school_rx, school, re.I):
                    J.log("  opened the wrong entry; cancelling")
                    pg.locator("button:visible").filter(has_text=re.compile(r"^\s*cancel\s*$", re.I)).last.click()
                    continue
                # GPA (applicant.json education.gpa) and 'Most recent or current education' (IIM = most recent)
                gpa = pg.locator("input[name=gpa]:visible")
                if gpa.count() and not gpa.first.input_value().strip():
                    gpa.first.fill(J.A["education"].get("gpa", "First Class")); gpa.first.press("Tab")
                    J.log("  GPA set")
                most_recent = "Yes" if "Management" in school_rx else "No"
                grp = pg.locator("ul[role=radiogroup]:visible").filter(has=pg.locator("xpath=..")).last
                rg = pg.locator("ul[role=radiogroup]:visible")
                for gi in range(rg.count()):
                    lbl = rg.nth(gi).get_attribute("aria-label") or ""
                    if re.search(r"most recent|current education", lbl, re.I):
                        btn = rg.nth(gi).locator("button[role=radio]").filter(has_text=re.compile(rf"^\s*{most_recent}\s*$", re.I))
                        if btn.count():
                            btn.first.click(force=True); pg.wait_for_timeout(500)
                            J.log(f"  most recent education: {most_recent}")
                cur_degree = pg.locator("input[name=contentItemId]:visible").first.input_value().strip()
                if cur_degree:
                    J.log(f"  degree already set: {cur_degree!r}")
                    pg.locator("button:visible").filter(has_text=re.compile(r"^\s*save\s*$", re.I)).last.click(force=True)
                    pg.wait_for_timeout(2500)
                    still = pg.locator("input[name=gpa]:visible").count()
                    errs = pg.evaluate(r"""() => [...document.querySelectorAll('[id$=-error], .input-row__validation, [role=alert], .cx-select__error')]
                        .filter(e => e.getBoundingClientRect().width > 0 && (e.innerText||'').trim()).map(e => {
                          const row = e.closest('.input-row'); const l = row && row.querySelector('label');
                          return ((l && l.innerText) || '?').replace(/\s+/g,' ').trim().slice(0,40) + ' -> ' + e.innerText.trim().slice(0,80); })""")
                    J.log(f"  after Save: form still open={bool(still)} errors={errs}")
                    J.shot(pg, f"edu_save_{school_rx.split()[-1]}")
                    if still:
                        pg.locator("button:visible").filter(has_text=re.compile(r"^\s*cancel\s*$", re.I)).last.click(force=True)
                        pg.wait_for_timeout(1500)
                    continue
                got = set_degree(pg, typed, pick)
                mj = pg.locator("input[name=major]:visible").first
                if got and (not major.strip() or major.strip().lower() == "management"):
                    mj.click(); mj.fill(major_default); mj.press("Tab")
                    J.log(f"  major set to {major_default!r}")
                J.shot(pg, f"edu_{school_rx.split()[-1]}")
                if not got:
                    J.log("  degree not set; cancelling")
                    pg.locator("button:visible").filter(has_text=re.compile(r"^\s*cancel\s*$", re.I)).last.click()
                    continue
                pg.locator("button:visible").filter(has_text=re.compile(r"^\s*save\s*$", re.I)).last.click()
                pg.wait_for_timeout(2500)
                J.log("  saved")

            # delete the PMP (certification) entry from Education
            btns = pg.evaluate(BUTTONS)
            dels = [x for x in btns if re.search(r"delete|remove", x["label"], re.I) and re.search(r"\bPMP\b|\bPMI\b", x["label"])]
            J.log("PMP delete buttons:", [d["label"] for d in dels])
            if dels:
                click_button_index(pg, dels[0]["i"])
                pg.wait_for_timeout(1500)
                vis = [t.strip() for t in pg.locator("button:visible").all_inner_texts() if t.strip()]
                J.log("buttons visible after Delete:", vis[:15])
                J.shot(pg, "pmp_delete_prompt")
                confirm = pg.locator("button:visible").filter(has_text=re.compile(r"^\s*(yes|delete|remove|ok|confirm)\s*$", re.I))
                if confirm.count():
                    J.log("confirming:", confirm.last.inner_text().strip())
                    confirm.last.click()
                pg.wait_for_timeout(2500)

            pg.wait_for_timeout(1500)
            J.log("tiles still showing 'Fields to fix':", pg.get_by_text(re.compile(r"Fields to fix")).count())
            J.log("PMP entries left:", len([x for x in pg.evaluate(BUTTONS) if re.search(r"\bPMP\b", x["label"])]))
            J.shot(pg, "edu_fixed")
            # move to step 3 and back so the draft is saved
            pg.locator("button.apply-flow-pagination__button:has-text('Next'):visible").first.click()
            pg.wait_for_url(re.compile(r"/apply/section/3"), timeout=20000)
            pg.wait_for_timeout(2500)
            J.log("reached step 3; draft saved")
        except Exception as e:
            J.log("ERROR:", str(e).splitlines()[0][:300])
            J.shot(pg, "edu_error")
        finally:
            pg.wait_for_timeout(1500)
            b.close()


if __name__ == "__main__":
    main()
