"""Bayt profile wizard, the steps after Experience (cv-review page): Education, then the personal step.
Fills from ATS/config/applicant.json; dropdowns through Bayt's own widget (bayt_profile.ui_pick).
    python3 bayt_profile_steps.py           # look: list the fields of the current step
    python3 bayt_profile_steps.py --save    # fill and save the current step, then move on (up to 3 steps)
"""
from __future__ import annotations
import re
import sys
from playwright.sync_api import sync_playwright
import portal_common as P
from bayt_profile import ui_pick, set_select, SELECTS_JS

E = P.A.get("education", {})
URL = "https://www.bayt.com/en/cv-review/?id=103194788"   # the CV saved on 2026-12-11 (bare URL adds a new blank one)


def fields(pg) -> list[dict]:
    return pg.evaluate("""() => [...document.querySelectorAll('input, select, textarea')].filter(e =>
        e.type !== 'hidden' && (e.tagName === 'SELECT' || e.getClientRects().length)).map(e => ({tag: e.tagName,
        type: e.type, name: e.name, ph: e.placeholder || '', value: e.value || '',
        n: e.tagName === 'SELECT' ? e.options.length : 0}))""")


def run_steps(pg, run, save: bool = True):
    for step in range(3):
        nxt = pg.get_by_role("button", name=re.compile(r"^\s*(Education|Personal details|Finish)\b", re.I))
        heading = (pg.locator("h2:visible, h3:visible").first.inner_text(timeout=3000)
                   if pg.locator("h2:visible, h3:visible").count() else "")
        run.log(f"step {step + 1}: heading {heading!r}; next buttons {nxt.all_inner_texts()[:3]}")
        edu = pg.get_by_role("button", name=re.compile(r"^\s*Education\b", re.I))
        if step == 0 and edu.count():
            P.think(); edu.first.click(); pg.wait_for_timeout(5000)
        fs = fields(pg)
        run.snapshot(pg, f"step{step + 1}")
        for f in fs:
            run.log(f"  {f['tag']} {f['type']} {f['name'] or f['ph'][:30]} = {f['value'][:30]!r} ({f['n']})")
        if not save:
            return
        names = {f["name"]: f for f in fs if f["name"]}
        txt = {r"school|institut|universit": E.get("school", ""), r"major|field|special|study": E.get("field", ""),
               r"grade|gpa": E.get("gpa", "")}
        for nm, f in names.items():
            if f["tag"] in ("INPUT", "TEXTAREA") and f["type"] in ("text", "textarea", "") and not f["value"]:
                v = next((v for rx, v in txt.items() if re.search(rx, nm, re.I)), None)
                if v:
                    loc = pg.locator(f"[name='{nm}']").first
                    P.think(); loc.fill(""); loc.press_sequentially(v, delay=80); run.log(f"  {nm} = {v}")
        for nm, want in ((r"degree", "Master"), (r"country", "India"), (r"completionYear|gradYear", E.get("to_year", "")),
                         (r"completionMonth|gradMonth", "May"), (r"nationality", "India"), (r"gender", "Male"),
                         (r"residen", "India")):
            sel = next((n for n, f in names.items() if f["tag"] == "SELECT" and re.search(nm, n, re.I)
                        and not f["value"]), None)
            if sel and want:
                if not ui_pick(pg, run, sel, want):
                    run.log(f"  {sel}: {set_select(pg, sel.split('[')[-1].rstrip(']'), want)}")
        if any(re.search(r"city", n, re.I) for n in names):
            ui_pick(pg, run, next(n for n in names if re.search(r"city", n, re.I)), "Pune")
        P.pause("between_steps", run.log)
        btn = pg.get_by_role("button", name=re.compile(r"^\s*(Save|Finish|Personal details|Next)\b", re.I)).last
        if not btn.count():
            break
        P.think(); btn.scroll_into_view_if_needed(); label = btn.inner_text(); btn.click(timeout=8000)
        pg.wait_for_timeout(7000)
        errs = pg.locator("text=/is required|invalid/i").all_inner_texts()
        run.log(f"  clicked {label!r}; errors {errs[:5]}; url {pg.url[:70]}")
        if errs or re.search(r"finish", label, re.I):
            break
    pg.screenshot(path=str(run.dir / "final.png"), full_page=True)


def main() -> int:
    save = "--save" in sys.argv
    run = P.Run("bayt")
    with sync_playwright() as pw:
        ctx, pg = P.open_portal(pw, "bayt")
        try:
            why = P.goto(run, pg, URL, "cv review")
            if why:
                run.log("STOP:", why); return 2
            for step in range(3):
                nxt = pg.get_by_role("button", name=re.compile(r"^\s*(Education|Personal details|Finish)\b", re.I))
                heading = (pg.locator("h2:visible, h3:visible").first.inner_text(timeout=3000)
                           if pg.locator("h2:visible, h3:visible").count() else "")
                run.log(f"step {step + 1}: heading {heading!r}; next buttons {nxt.all_inner_texts()[:3]}")
                edu = pg.get_by_role("button", name=re.compile(r"^\s*Education\b", re.I))
                if step == 0 and edu.count():
                    P.think(); edu.first.click(); pg.wait_for_timeout(5000)
                fs = fields(pg)
                run.snapshot(pg, f"step{step + 1}")
                for f in fs:
                    run.log(f"  {f['tag']} {f['type']} {f['name'] or f['ph'][:30]} = {f['value'][:30]!r} ({f['n']})")
                if not save:
                    return 0
                names = {f["name"]: f for f in fs if f["name"]}
                txt = {r"school|institut|universit": E.get("school", ""), r"major|field|special|study": E.get("field", ""),
                       r"grade|gpa": E.get("gpa", "")}
                for nm, f in names.items():
                    if f["tag"] in ("INPUT", "TEXTAREA") and f["type"] in ("text", "textarea", "") and not f["value"]:
                        v = next((v for rx, v in txt.items() if re.search(rx, nm, re.I)), None)
                        if v:
                            loc = pg.locator(f"[name='{nm}']").first
                            P.think(); loc.fill(""); loc.press_sequentially(v, delay=80); run.log(f"  {nm} = {v}")
                for nm, want in ((r"degree", "Master"), (r"country", "India"), (r"completionYear|gradYear", E.get("to_year", "")),
                                 (r"completionMonth|gradMonth", "May"), (r"nationality", "India"), (r"gender", "Male"),
                                 (r"residen", "India")):
                    sel = next((n for n, f in names.items() if f["tag"] == "SELECT" and re.search(nm, n, re.I)
                                and not f["value"]), None)
                    if sel and want:
                        if not ui_pick(pg, run, sel, want):
                            run.log(f"  {sel}: {set_select(pg, sel.split('[')[-1].rstrip(']'), want)}")
                if any(re.search(r"city", n, re.I) for n in names):
                    ui_pick(pg, run, next(n for n in names if re.search(r"city", n, re.I)), "Pune")
                P.pause("between_steps", run.log)
                btn = pg.get_by_role("button", name=re.compile(r"^\s*(Save|Finish|Personal details|Next)\b", re.I)).last
                if not btn.count():
                    break
                P.think(); btn.scroll_into_view_if_needed(); label = btn.inner_text(); btn.click(timeout=8000)
                pg.wait_for_timeout(7000)
                errs = pg.locator("text=/is required|invalid/i").all_inner_texts()
                run.log(f"  clicked {label!r}; errors {errs[:5]}; url {pg.url[:70]}")
                if errs or re.search(r"finish", label, re.I):
                    break
            pg.screenshot(path=str(run.dir / "final.png"), full_page=True)
        finally:
            run.log("dir:", run.dir)
            ctx.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
