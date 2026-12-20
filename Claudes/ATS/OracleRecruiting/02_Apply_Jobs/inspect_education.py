"""Open each Education entry (pencil button) on step 2 and list its fields. Deletes a leftover 'PMP / PMI' entry.
Never submits."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apply_oracle_job as J  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

JOB = "https://eeho.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_45001/job/348190"

FORM = r"""(root) => [...root.querySelectorAll('label')]
  .filter(l => l.getBoundingClientRect().width > 0)
  .map(l => { const c = l.htmlFor && document.getElementById(l.htmlFor);
              const req = /required/.test(l.className) || !!l.querySelector('[class*=required]') || (c && c.getAttribute('aria-required') === 'true');
              return (req ? 'REQ ' : '    ') + (l.innerText||'').replace(/\*/g,'').trim().replace(/\s+/g,' ').slice(0,45).padEnd(46)
                     + ' name=' + ((c && c.name) || '-') + ' role=' + ((c && c.getAttribute('role')) || (c && c.type) || '-')
                     + ' value=' + (c && 'value' in c ? JSON.stringify(c.value) : '-'); })"""


def tile(pg, text_re):
    """The bordered profile-item tile whose text contains text_re (smallest matching element with buttons)."""
    return pg.locator("div, li").filter(has_text=re.compile(text_re)).filter(
        has=pg.locator("button")).filter(has_text=re.compile(r"Fields to fix|\d{2}/\d{4}|\w")).last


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

            # button inventory of the Education block tiles
            info = pg.evaluate(r"""() => {
              const h = [...document.querySelectorAll('h2,h3')].find(e => /^\s*Education/.test(e.innerText));
              const blk = h && h.closest('section, .apply-flow-block, [class*=block]');
              if (!blk) return 'no education block';
              return [...blk.querySelectorAll('button')].map(b => (b.getAttribute('aria-label') || b.title || b.innerText || '').trim().slice(0,70) + ' | class=' + (b.className||'').slice(0,60));
            }""")
            J.log("education block buttons:")
            for x in (info if isinstance(info, list) else [info]):
                print("     ", x, flush=True)

            for name, rx in (("IIM", r"Indian Institute of Management"), ("IIT", r"Indian Institute of Technology")):
                edit = pg.locator("button:visible, button").filter(
                    has=pg.locator("xpath=.")).locator(f"xpath=//button[contains(@aria-label,'Edit') and contains(@aria-label,'{ 'Management' if name=='IIM' else 'Technology' }')]")
                if not edit.count():
                    t = pg.get_by_text(re.compile(rx)).first
                    t.hover(); pg.wait_for_timeout(600)
                    edit = pg.locator("button[aria-label*='Edit' i]:visible, button[title*='Edit' i]:visible")
                J.log(f"{name}: edit buttons found = {edit.count()}")
                if not edit.count():
                    continue
                edit.first.click()
                pg.wait_for_timeout(3000)
                form = pg.locator("[role=dialog]:visible, .profile-item-form:visible, form:visible").last
                root = form if form.count() else pg.locator("body")
                J.log(f"=== {name} entry form")
                for line in root.evaluate(FORM):
                    print("   ", line, flush=True)
                J.shot(pg, f"edu_{name}_form")
                btns = [x.strip() for x in root.locator("button:visible").all_inner_texts() if x.strip()]
                J.log(f"{name} form buttons: {btns[:12]}")
                cancel = pg.locator("button:visible").filter(has_text=re.compile(r"^\s*cancel\s*$", re.I))
                if cancel.count():
                    cancel.last.click(); pg.wait_for_timeout(1500)

            J.log("PMP/PMI tiles present:", pg.get_by_text(re.compile(r"^\s*PMP\s*$")).count())
            J.shot(pg, "edu_after")
        except Exception as e:
            J.log("ERROR:", str(e).splitlines()[0][:300])
            J.shot(pg, "edu_error")
        finally:
            pg.wait_for_timeout(1500)
            b.close()


if __name__ == "__main__":
    main()
