"""One-off cleanup of the Oracle draft profile created by the accidental resume import.

- step 1: inspect the phone country-code dropdown
- step 2: delete Experience entries titled 'Unnamed Job Title'; dump each Education entry's fields
Never clicks Submit.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apply_oracle_job as J  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

JOB = "https://eeho.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_45001/job/348190"

FORM = r"""() => [...document.querySelectorAll('label')]
  .filter(l => l.getBoundingClientRect().width > 0)
  .map(l => { const c = l.htmlFor && document.getElementById(l.htmlFor);
              return ((l.innerText||'').trim().replace(/\s+/g,' ').slice(0,50)) + ' = ' + (c && 'value' in c ? JSON.stringify(c.value) : '-'); })
  .filter(s => !/^ = /.test(s))"""


def tiles(pg, block: str):
    """Profile item tiles inside the Education / Experience block."""
    sec = pg.locator("section, .apply-flow-block, div[class*=block]").filter(
        has=pg.locator(f"h2:text-is('{block}'), h3:text-is('{block}')"))
    return sec.last.locator("[class*=profile-item], [class*=tile], li").filter(has=pg.locator("button"))


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
        pg = b.new_page(viewport={"width": 1280, "height": 1000})
        pg.set_default_timeout(15000)
        try:
            J.authenticate(pg, JOB)
            pg.wait_for_timeout(4000)

            # ---- phone country code options
            tog = pg.locator('[id="country-codes-dropdownphoneNumber-toggle-button"]')
            if tog.count():
                tog.click(); pg.wait_for_timeout(2000)
                lb = pg.locator("#country-codes-dropdownphoneNumber").get_attribute("aria-controls")
                html = pg.locator(f'[id="{lb}"]').inner_html()[:1500] if lb and pg.locator(f'[id="{lb}"]').count() else "(no listbox)"
                J.log("phone code listbox id:", lb)
                J.log("phone code listbox html:", re.sub(r"\s+", " ", html))
                pg.keyboard.press("Escape")

            pg.locator("button.apply-flow-pagination__button:has-text('Next'):visible").first.click()
            pg.wait_for_url(re.compile(r"/apply/section/2"), timeout=20000)
            pg.wait_for_timeout(5000)
            J.shot(pg, "cleanup_before")

            # ---- delete broken experience entries
            deleted = 0
            for _ in range(15):
                item = pg.locator(":is(div,li)").filter(has_text=re.compile(r"^\s*Unnamed Job Title")).filter(
                    has=pg.locator("button")).last
                if not item.count():
                    break
                label = item.inner_text().strip().replace("\n", " | ")[:90]
                btn = item.locator("button").filter(has_not_text=re.compile(r"\w")).last  # the small × button
                btn.click()
                pg.wait_for_timeout(1200)
                confirm = pg.locator("[role=dialog] button:visible, .dialog button:visible, .cx-dialog button:visible").filter(
                    has_text=re.compile(r"^\s*(yes|delete|remove|ok|confirm)\s*$", re.I))
                if confirm.count():
                    confirm.first.click()
                pg.wait_for_timeout(1800)
                deleted += 1
                J.log(f"deleted experience: {label}")
            J.log(f"experience entries deleted: {deleted}")
            J.log("remaining 'Unnamed Job Title':", pg.get_by_text("Unnamed Job Title").count())

            # ---- inspect education entries
            edu = pg.locator(":is(div,li)").filter(has_text=re.compile(r"^\s*Fields to fix")).filter(has=pg.locator("button"))
            n = edu.count()
            J.log("education tiles needing fixes:", n)
            for i in range(min(n, 3)):
                tile = pg.locator(":is(div,li)").filter(has_text=re.compile(r"^\s*Fields to fix")).filter(has=pg.locator("button")).nth(i)
                tile.click(position={"x": 60, "y": 12})
                pg.wait_for_timeout(2500)
                J.log(f"--- education entry {i+1}:")
                for line in pg.evaluate(FORM):
                    if not re.search(r"Upload|Link 1|First Name|Last Name|Full Name|Country code", line):
                        print("      ", line, flush=True)
                J.shot(pg, f"edu_{i+1}")
                cancel = pg.locator("button:visible").filter(has_text=re.compile(r"^\s*cancel\s*$", re.I))
                if cancel.count():
                    cancel.first.click(); pg.wait_for_timeout(1500)
            J.shot(pg, "cleanup_after")
        except Exception as e:
            J.log("ERROR:", str(e).splitlines()[0][:300])
            J.shot(pg, "cleanup_error")
        finally:
            pg.wait_for_timeout(2000)
            b.close()


if __name__ == "__main__":
    main()
