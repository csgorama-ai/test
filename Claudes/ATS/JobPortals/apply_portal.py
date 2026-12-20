"""Apply to jobs on one job portal like the LinkedIn / Naukri scripts: search -> job page -> Easy Apply -> answer
the questions -> submit. Very low volume (user 2026-12-10): config/portals.json "daily_minutes" per portal per day.
    python3 apply_portal.py <key>                 # dry run: fills every step, stops before the final Submit
    python3 apply_portal.py <key> --live          # submits
    python3 apply_portal.py <key> --live --minutes 5 --max 3
Rules (same as the ATS projects):
* Signed out -> the portal is skipped (sign in with signin_portal.py / the FIRST_TIME_LOGIN launcher; never forced).
* A visible captcha / bot check / block page stops the portal at once (never solved; block = 45 min pause).
* Answers: ATS/config/answers.json with its "abroad" answers (these portals are outside India: needs sponsorship,
  not authorised locally, salary in USD), then DeepSeek (shared/llm_answer.py), then the option that keeps the
  application in consideration (user decision 2026-12-08).
* Only jobs whose title matches ATS/config/search_terms.json apply_title_keywords; postings that legally exclude
  non-citizens (abroad_skip_patterns) are skipped. Jobs already applied (data/apply_results.jsonl) never twice.
* "Apply" that leaves the portal for a company site -> recorded as external (data/external_links.txt) for the
  ATS scripts (Workday, Breezy, ADP ...), not filled here.
* Human speed: 60-150 s between applications, 6-15 s between pages, 3-7 s per form step, key-by-key typing.
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import random
import re
import time
from playwright.sync_api import sync_playwright
import portal_common as P
import shared.guest_answers as G

ST = G.ST
_title_ok = G.title_ok
PORTAL_EXCLUDE = [w.lower() for w in P.CFG.get("title_exclude", [])]


def _title_ok_portal(title: str) -> bool:
    t = f" {(title or '').lower()} "
    return _title_ok(title) and not any(w in t for w in PORTAL_EXCLUDE)


G.title_ok = _title_ok_portal
SKIP_ABROAD = [re.compile(x, re.I) for x in ST.get("abroad_skip_patterns", [])]
USAGE = P.ROOT / "data" / "daily_usage.json"
EXTERNAL = P.ROOT / "data" / "external_links.txt"
CV = (P.ATS / P.A["cv_path"]).resolve()

APPLY_RE = re.compile(r"^\s*(easy apply|quick apply|apply now|apply|1-click apply|apply with profile)\b", re.I)
ALREADY_RE = re.compile(r"\b(already applied|applied on|you applied|application (sent|submitted)|you have applied)\b", re.I)
SUCCESS_RE = re.compile(r"application (has been |was )?(sent|submitted|received|successful)|successfully applied|"
                        r"you (have )?applied|thank you for (applying|your application)|applied successfully", re.I)
NEXT_RE = re.compile(r"^\s*(next|continue|review|review application|save (and|&) continue|proceed)"
                     r"\s*(step)?\s*[→>]?\s*$", re.I)       # exact: never 'Next slide' (carousels)
SUBMIT_RE = re.compile(r"^\s*(submit|send|apply|finish|complete|continue to apply|confirm (and|&) apply|submit (and|&) apply)"
                       r"( (my )?application| now)?\s*$", re.I)   # never clicked in a dry run


# ---------------------------------------------------------------- answers (abroad variants: portals are outside India)
def _rule_abroad(q: str):
    for r in G.RULES:
        if re.search(r["match"], q, re.I):
            return {**r, **r["abroad"]} if r.get("abroad") else r
    return None


G.rule_for = _rule_abroad                       # guest_answers.text_answer / choice_answer use the abroad answers
_text_answer = G.text_answer


def _text_answer_abroad(q: str):
    r = _rule_abroad(q)
    if r and r.get("type") == "number" and re.search(r"ctc|salary|compensation|pay", r["match"], re.I):
        ans = str(r.get("answer", ""))
        return ans if ans.isdigit() else _text_answer(q)       # USD figure from the abroad answer, no INR / LPA text
    return _text_answer(q)


G.text_answer = _text_answer_abroad


# ---------------------------------------------------------------- daily time budget
def minutes_used_today(key: str) -> float:
    d = json.loads(USAGE.read_text(encoding="utf-8")) if USAGE.exists() else {}
    return float(d.get(dt.date.today().isoformat(), {}).get(key, 0))


def add_minutes(key: str, mins: float):
    d = json.loads(USAGE.read_text(encoding="utf-8")) if USAGE.exists() else {}
    day = d.setdefault(dt.date.today().isoformat(), {})
    day[key] = round(day.get(key, 0) + mins, 1)
    USAGE.parent.mkdir(exist_ok=True)
    USAGE.write_text(json.dumps({k: d[k] for k in sorted(d)[-14:]}, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- page helpers
def body_text(pg, n=6000) -> str:
    try:
        return pg.locator("body").inner_text(timeout=6000)[:n]
    except Exception:
        return ""


def signed_in(pg) -> bool:
    """Signed out when the page shows a visible 'Log in' / 'Sign in' control (header link or button)."""
    for loc in pg.locator("a:visible, button:visible").all()[:200]:
        try:
            t = " ".join((loc.inner_text(timeout=800) or "").split())
        except Exception:
            continue
        if re.fullmatch(r"(log ?in|sign ?in|login|login ?/ ?register|sign in ?/ ?register|anmelden)", t, re.I):
            return False
    return True


def click_text(pg, rx: re.Pattern, scope=None):
    """Click the first visible enabled button / link whose text matches rx. Returns the text or ''."""
    root = scope or pg
    cands = []
    for sel in ("button:visible", "input[type=submit]:visible", "[role=button]:visible", "a:visible"):   # buttons first
        cands += root.locator(sel).all()[:400]
    for loc in cands:
        try:
            t = (loc.inner_text(timeout=1500) or loc.get_attribute("value") or loc.get_attribute("aria-label") or "").strip()
            t = " ".join(t.split())
            if t and len(t) < 60 and rx.search(t) and loc.is_enabled():
                P.think()
                loc.scroll_into_view_if_needed(timeout=4000)
                loc.click(timeout=8000)
                return t
        except Exception:
            continue
    return ""


QUESTIONS_JS = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const label = e => {
    if (e.id) { const l = document.querySelector(`label[for="${CSS.escape(e.id)}"]`); if (l && l.innerText.trim()) return l.innerText; }
    if (e.getAttribute('aria-label')) return e.getAttribute('aria-label');
    const lb = e.getAttribute('aria-labelledby'); if (lb) { const l = document.getElementById(lb); if (l) return l.innerText; }
    const c = e.closest('label'); if (c && c.innerText.trim()) return c.innerText;
    let b = e.parentElement;
    for (let i = 0; i < 5 && b; i++, b = b.parentElement) {
      const t = (b.innerText || '').trim(); if (t.length > 3 && t.length < 400) return t;
    }
    return e.placeholder || e.name || '';
  };
  const out = []; const seen = new Set(); let n = 0;
  for (const e of document.querySelectorAll('input, select, textarea')) {
    if (['hidden', 'submit', 'button', 'search', 'image', 'reset'].includes(e.type)) continue;
    if (e.type !== 'file' && e.type !== 'radio' && e.type !== 'checkbox' && !vis(e)) continue;
    const req = e.required || e.getAttribute('aria-required') === 'true';
    if (e.type === 'radio') {
      if (seen.has('r:' + e.name)) continue; seen.add('r:' + e.name);
      const group = [...document.querySelectorAll(`input[type=radio][name="${CSS.escape(e.name)}"]`)];
      if (!group.some(vis) && !group.some(g => g.closest('label') && vis(g.closest('label')))) continue;
      let blk = e.parentElement; while (blk && group.some(g => !blk.contains(g))) blk = blk.parentElement;
      const opts = group.map(g => ((g.labels && g.labels[0] && g.labels[0].innerText) || (g.closest('label') && g.closest('label').innerText) || g.value || '').trim());
      const lines = ((blk && blk.innerText) || '').split('\n').map(s => s.trim()).filter(s => s && !opts.includes(s));
      group.forEach((g, i) => g.setAttribute('data-pa', `${n}:${i}`));
      out.push({k: n++, kind: 'radio', label: lines[0] || e.name, options: opts, req: req || group.some(g => g.required), done: group.some(g => g.checked)});
      continue;
    }
    e.setAttribute('data-pa', String(n));
    const q = {k: n++, kind: e.tagName === 'SELECT' ? 'select' : (e.type === 'checkbox' ? 'checkbox' : (e.type === 'file' ? 'file' : (e.tagName === 'TEXTAREA' ? 'textarea' : 'text'))),
               type: e.type, label: label(e).replace(/\s+/g, ' ').trim().slice(0, 300), req, options: []};
    if (q.kind === 'select') { q.options = [...e.options].map(o => o.text.trim()); q.done = e.selectedIndex > 0 && !/select|choose/i.test(e.options[e.selectedIndex].text); }
    else if (q.kind === 'checkbox') q.done = e.checked;
    else if (q.kind === 'file') q.done = e.files && e.files.length > 0;
    else q.done = (e.value || '').trim().length > 0;
    q.value = (e.value || '').trim().slice(0, 80);
    out.push(q);
  }
  return out;
}"""


def fill_step(run, pg, job: str) -> list[str]:
    """Answer every visible, still-empty question on the current step. Returns notes."""
    notes = []
    full_name = f"{P.A['first_name']} {P.A['last_name']}"
    for q in pg.evaluate(QUESTIONS_JS):
        lab = q["label"]
        val0 = q.get("value", "")
        if q["kind"] == "text" and q.get("type") == "tel" and len(re.sub(r"\D", "", val0)) <= 4:
            q["done"] = False                        # only a country code (e.g. '+60'): the number is missing
        if q["kind"] == "text" and re.fullmatch(r"\s*(full )?name\s*\*?\s*", lab, re.I) \
                and not (P.A["first_name"].lower() in val0.lower() and P.A["last_name"].lower() in val0.lower() and " " in val0.strip()):
            q["done"] = False                        # account user name ('jainsandeep729') instead of the real name
        if q["done"]:
            continue
        try:
            if q["kind"] == "file":
                if re.search(r"cover", lab, re.I):
                    continue
                pg.locator(f"[data-pa='{q['k']}']").set_input_files(str(CV))
                notes.append("CV uploaded"); run.log("  CV uploaded")
                pg.wait_for_timeout(random.uniform(3000, 5000))
            elif q["kind"] in ("text", "textarea"):
                if q.get("type") in ("email",) or re.search(r"\be-?mail\b", lab, re.I):
                    val, src = P.credentials(run.p)[0], "profile"
                elif q.get("type") == "tel" or re.search(r"\b(phone|mobile)\b", lab, re.I):
                    val, src = "+91" + re.sub(r"\D", "", P.A["phone"])[-10:], "profile"   # +91 switches the country picker
                    # 2026-12-14 (Hiredly): react-phone-number-input keeps its own country (+60): pick India in its
                    # country <select>, then type the 10-digit number only
                    cs = pg.locator(f"[data-pa='{q['k']}']").locator("xpath=ancestor::*[contains(@class,'PhoneInput')][1]") \
                        .locator("select.PhoneInputCountrySelect")
                    if cs.count():
                        P.think(); cs.first.select_option(value="IN", timeout=6000); pg.wait_for_timeout(800)
                        val = re.sub(r"\D", "", P.A["phone"])[-10:]
                        run.log("  phone country -> India")
                elif re.fullmatch(r"\s*(full )?name\s*\*?\s*", lab, re.I):
                    val, src = full_name, "profile"
                else:
                    val, src = G.answer_text(lab, job, q["req"])
                if not val:
                    continue
                if q.get("type") == "number":
                    val = re.sub(r"[^\d.]", "", str(val)) or "0"
                loc = pg.locator(f"[data-pa='{q['k']}']")
                limit = int(loc.get_attribute("maxlength") or 0) if (loc.get_attribute("maxlength") or "").isdigit() else 0
                if limit and len(str(val)) > limit:           # end at the last full sentence that fits
                    cut = str(val)[:limit]
                    val = cut[:cut.rfind(". ") + 1] if cut.rfind(". ") > limit // 3 else cut.rsplit(" ", 1)[0]
                P.think(); loc.click(timeout=5000); loc.fill("")
                if loc.input_value().strip():            # controlled inputs keep a prefix: select all + delete
                    loc.press("Meta+a"); loc.press("Backspace")
                loc.press_sequentially(str(val)[:1500], delay=random.uniform(60, 140) if len(str(val)) < 200 else 15)
                # 2026-12-14 (Hiredly Nationality): type-ahead boxes need a suggestion clicked, typing alone is lost
                if (loc.get_attribute("role") or "") == "combobox" or loc.get_attribute("aria-autocomplete"):
                    pg.wait_for_timeout(1500)
                    opt = pg.locator("[role=option]:visible").filter(has_text=re.compile(rf"^\s*{re.escape(str(val))}\s*$", re.I))
                    if not opt.count():
                        opt = pg.locator("[role=option]:visible").filter(has_text=re.compile(re.escape(str(val)[:5]), re.I))
                    if opt.count():
                        P.think(); opt.first.click(timeout=5000); src += ", list"
                    else:
                        loc.press("ArrowDown"); loc.press("Enter"); src += ", keyboard"
                    pg.wait_for_timeout(800)
                notes.append(f"{lab[:50]} = {str(val)[:40]} ({src})"); run.log(f"  {lab[:70]} -> {str(val)[:60]} [{src}]")
            elif q["kind"] == "select":
                val, src = G.answer_choice(lab, q["options"], job, q["req"], "select")
                if val:
                    P.think(); pg.locator(f"[data-pa='{q['k']}']").select_option(label=val, timeout=6000)
                    notes.append(f"{lab[:50]} = {val[:40]} ({src})"); run.log(f"  {lab[:70]} -> {val[:60]} [{src}]")
            elif q["kind"] == "radio":
                val, src = G.answer_choice(lab, q["options"], job, True, "radio")
                if val and val in q["options"]:
                    i = q["options"].index(val)
                    box = pg.locator(f"[data-pa='{q['k']}:{i}']")
                    P.think()
                    try:
                        box.check(force=True, timeout=5000)
                    except Exception:
                        box.locator("xpath=ancestor::label[1]").click(timeout=5000)
                    notes.append(f"{lab[:50]} = {val[:40]} ({src})"); run.log(f"  {lab[:70]} -> {val[:60]} [{src}]")
            elif q["kind"] == "checkbox":
                if q["req"] or re.search(r"agree|consent|terms|privacy|confirm|acknowledge", lab, re.I):
                    if not re.search(r"newsletter|marketing|promotion|subscribe|offers", lab, re.I):
                        P.think(); pg.locator(f"[data-pa='{q['k']}']").check(force=True, timeout=5000)
                        notes.append(f"ticked: {lab[:50]}"); run.log(f"  ticked: {lab[:70]}")
        except Exception as e:
            run.log(f"  could not answer '{lab[:50]}': {str(e).splitlines()[0][:80]}")
    return notes


def title_of(pg) -> str:
    for sel in ("h1:visible", "h2:visible"):
        loc = pg.locator(sel)
        if loc.count():
            try:
                return " ".join(loc.first.inner_text(timeout=3000).split())[:150]
            except Exception:
                pass
    return (pg.title() or "")[:150]


def apply_job(run, ctx, pg, job: str, live: bool) -> dict:
    """One job: open, check, Easy Apply, fill up to 8 steps. Returns the result dict (status ...)."""
    why = P.goto(run, pg, job, "job page")
    if why:
        return {"status": "stopped", "why": why}
    title = title_of(pg)
    r = {"job": job, "title": title, "live": live}
    if not G.title_ok(title):
        return {**r, "status": "skipped", "why": "title not in apply_title_keywords"}
    text = body_text(pg, 20000)
    hit = next((p.pattern for p in SKIP_ABROAD if p.search(text)), None)
    if hit:
        return {**r, "status": "skipped", "why": f"posting excludes non-citizens ({hit[:40]})"}
    if ALREADY_RE.search(text[:4000]):
        return {**r, "status": "already_applied"}
    if not live and run.p.get("one_click_apply"):
        # one click on Apply sends the application (NaukriGulf Easy Apply, 2026-12-10): dry run stops here
        btn = "easy apply" if re.search(r"\beasy apply\b", text[:6000], re.I) else "apply"
        return {**r, "status": "dry_run_ok", "why": f"one-click portal: would click '{btn}'"}
    pages_before = len(ctx.pages)
    clicked = click_text(pg, APPLY_RE)
    if not clicked:
        return {**r, "status": "skipped", "why": "no apply button"}
    run.log(f"  clicked '{clicked}'")
    pg.wait_for_timeout(random.uniform(4000, 7000))
    _bt = body_text(pg, 6000)
    _res = re.search(r"for ([A-Z][\w .-]{2,30}) residents only|only accepting applications from candidates who live in ([A-Z][\w .-]{2,30})", _bt)
    if re.search(r"verify (your )?mobile number|confirm your mobile number in order to proceed", _bt, re.I):
        # 2026-12-14 (Bayt): one-time SMS verification of the mobile number; the code goes to Sandeep's phone, so a
        # script cannot do it -> stop this portal for the run (every Easy Apply asks the same) and say why
        run.shot(pg, "verify_mobile")
        return {**r, "status": "stopped", "why": "portal asks to verify the mobile number by SMS code (one-time, by Sandeep)"}
    if _res and not re.search(r"india", _res.group(0), re.I):
        # 2026-12-14 (Bayt): "For Jordan residents only" pop-up: not open to Sandeep -> skipped, not "failed"
        run.shot(pg, "residents_only")
        return {**r, "status": "skipped", "why": f"residents only ({(_res.group(1) or _res.group(2) or '').strip()[:30]})"}
    if re.search(r"do not meet one or more requirements|before you apply", _bt, re.I):
        # 2026-12-14 user: the board's "you do not meet one or more requirements" box comes up again and again ->
        # click "I understand and want to apply anyway" and continue (was: skipped, rule of 2026-12-11)
        run.shot(pg, "screened_out")
        anyway = click_text(pg, re.compile(r"I understand.{0,30}apply anyway|apply anyway", re.I))
        if not anyway:
            return {**r, "status": "skipped", "why": "board: employer requirements not met (no 'apply anyway' link)"}
        run.log(f"  requirements box: clicked '{anyway}'")
        r["note"] = "applied anyway (board: requirements not met)"
        pg.wait_for_timeout(random.uniform(4000, 7000))
    if re.search(r"company site", clicked, re.I) and len(ctx.pages) == pages_before:
        href = pg.url
        with open(EXTERNAL, "a", encoding="utf-8") as f:
            f.write(f"{run.key}\t{href}\t{title}\n")
        return {**r, "status": "external", "external_url": href[:300]}
    if len(ctx.pages) > pages_before:                   # apply opened a new tab
        pg = ctx.pages[-1]
        pg.wait_for_load_state("domcontentloaded", timeout=30000)
        pg.wait_for_timeout(3000)
    home = P.site_of(run.p).split(".")[-2]
    if home not in pg.url:
        EXTERNAL.parent.mkdir(exist_ok=True)
        with open(EXTERNAL, "a", encoding="utf-8") as f:
            f.write(f"{run.key}\t{pg.url}\t{title}\n")
        run.shot(pg, "external")
        return {**r, "status": "external", "external_url": pg.url[:300]}
    if re.search(r"/(login|signin|register)", pg.url, re.I):
        return {**r, "status": "stopped", "why": "signed out (apply asked to sign in)"}
    answers = []
    for step in range(8):
        why = P.bot_check(pg)
        if why:
            run.shot(pg, "captcha")
            return {**r, "status": "stopped", "why": why}
        if SUCCESS_RE.search(body_text(pg, 5000)):
            run.shot(pg, "submitted")
            # the portal confirmed the application: it is real even in a dry run (one-click apply)
            return {**r, "status": "applied", "live": True, "answers": answers,
                    **({} if live else {"note": "one-click apply submitted during a dry run"})}
        answers += fill_step(run, pg, f"{title} | {run.p['name']}")
        run.shot(pg, f"step{step + 1}")
        P.pause("between_steps", run.log)
        nxt = click_text(pg, NEXT_RE)
        if nxt:
            run.log(f"  step {step + 1}: '{nxt}'")
            pg.wait_for_timeout(random.uniform(3000, 5000))
            continue
        # no Next: the last step. Dry run stops here.
        sub_btn = None
        for loc in pg.locator("button:visible, input[type=submit]:visible, [role=button]:visible").all()[:80]:
            try:
                t = " ".join((loc.inner_text(timeout=1500) or loc.get_attribute("value") or "").split())
                if SUBMIT_RE.search(t) and loc.is_enabled():
                    sub_btn = (loc, t)
                    break
            except Exception:
                pass
        if not sub_btn:
            if SUCCESS_RE.search(body_text(pg, 5000)):       # one-click apply: already done
                return {**r, "status": "applied", "live": True, "answers": answers}
            return {**r, "status": "failed", "why": "no next / submit button", "answers": answers}
        if not live:
            run.log(f"  DRY RUN: stopping before '{sub_btn[1]}'")
            return {**r, "status": "dry_run_ok", "answers": answers}
        P.think(); sub_btn[0].click(timeout=8000)
        run.log(f"  clicked '{sub_btn[1]}'")
        pg.wait_for_timeout(random.uniform(6000, 9000))
        run.shot(pg, "after_submit")
        if SUCCESS_RE.search(body_text(pg, 6000)):
            return {**r, "status": "applied", "answers": answers}
    return {**r, "status": "failed", "why": "no confirmation after the last step", "answers": answers}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("key")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--minutes", type=float, default=0, help="time budget for this run (default: what is left today)")
    ap.add_argument("--max", type=int, default=50)
    a = ap.parse_args()
    run = P.Run(a.key)
    p = run.p
    if p.get("excluded"):
        run.log("portal excluded permanently (portals.json) - never attempted")
        return 0
    left = float(P.CFG.get("daily_minutes", 12)) - minutes_used_today(a.key)
    budget = min(a.minutes, left) if a.minutes else left
    if budget < 1:
        run.log(f"daily time used up ({minutes_used_today(a.key):.0f} min today) - nothing to do")
        return 0
    if P.site_blocked(P.site_of(p)):
        run.log("portal paused (block cool-down) - skipped")
        return 3
    t0 = time.time()
    deadline = t0 + budget * 60
    done = P.applied_before(a.key)
    results = []
    run.log(f"{p['name']}: budget {budget:.0f} min, live={a.live}, {len(done)} applied before")
    with sync_playwright() as pw:
        ctx, pg = P.open_portal(pw, a.key)
        try:
            why = P.goto(run, pg, p["home"], "home")
            if why:
                run.log("STOP:", why)
                return 2
            if not signed_in(pg) and p.get("signin_each_run"):
                from signin_portal import signin
                run.log("signing in for this run:", signin(pw, a.key, ctx, pg))
                P.goto(run, pg, p["home"], "home")
            if not signed_in(pg):
                run.log("signed out - run signin_portal.py / the FIRST_TIME_LOGIN launcher first")
                run.shot(pg, "signed_out")
                return 4
            pat = re.compile(p["job_link"])
            stop = False
            kws = list(P.CFG["keywords"])
            random.shuffle(kws)
            for kw in kws:
                if stop or time.time() > deadline:
                    break
                if p.get("search_box"):     # the site ignores the URL query: type into its own search box
                    why = P.goto(run, pg, p["home"], "search page")
                    if not why:
                        box = pg.locator(p["search_box"]).first
                        P.think(); box.click(); box.fill("")
                        box.press_sequentially(kw, delay=random.uniform(60, 140)); P.think(); box.press("Enter")
                        pg.wait_for_timeout(random.uniform(5000, 7000))
                else:
                    why = P.goto(run, pg, P.search_url(p, kw), f"search '{kw}'")
                if why:
                    run.log("STOP:", why)
                    break
                links = pg.eval_on_selector_all("a[href]", "es => es.map(e => [e.href, (e.innerText || '').trim()])")
                jobs, off = [], 0
                for h, txt in links:
                    if not pat.search(h):
                        continue
                    h = h.split("?")[0].rstrip("/")
                    if h in done or h in jobs:
                        continue
                    slug_words = re.sub(r"[-_/]+", " ", h.rsplit("/", 1)[-1])
                    if G.title_ok(txt.split("\n")[0]) or G.title_ok(slug_words):   # title check before opening the page
                        jobs.append(h)
                    else:
                        off += 1
                run.log(f"  '{kw}': {len(jobs)} new job link(s) with a matching title ({off} other titles not opened)")
                for job in jobs:
                    if time.time() > deadline or sum(x["status"] in ("applied", "dry_run_ok") for x in results) >= a.max:
                        stop = True
                        break
                    if results and results[-1]["status"] in ("applied", "dry_run_ok"):
                        P.pause("between_jobs", run.log)           # 60-150 s between applications
                    try:
                        res = apply_job(run, ctx, pg, job, a.live)
                    except Exception as e:
                        res = {"job": job, "status": "failed", "why": str(e).splitlines()[0][:160]}
                    for extra in ctx.pages[1:]:
                        extra.close()
                    pg = ctx.pages[0]
                    run.log(f"--> {res['status']}: {res.get('title', '')[:60]} {res.get('why', '')}")
                    run.record(res)
                    results.append(res)
                    done.add(job.split("?")[0].rstrip("/"))
                    if res["status"] == "stopped":
                        stop = True
                        break
        finally:
            add_minutes(a.key, (time.time() - t0) / 60)
            try:
                ctx.close()
            except Exception:
                pass
    applied = [x for x in results if x["status"] == "applied"]
    counts = {}
    for x in results:
        counts[x["status"]] = counts.get(x["status"], 0) + 1
    summary = f"{p['name']}: {len(applied)} applied in {(time.time() - t0) / 60:.0f} min. " + \
              ", ".join(f"{k} {v}" for k, v in counts.items())
    run.log("SUMMARY:", summary)
    # 2026-12-18 user: no per-portal Telegram with job titles; scheduled_portals.sh sends one count at the end
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
