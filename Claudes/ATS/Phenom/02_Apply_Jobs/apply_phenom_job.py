"""Apply to Phenom jobs through the guest apply form (careers.<company>.com/<cc>/en/apply?jobSeqNo=...; no account).

    python3 Phenom/02_Apply_Jobs/apply_phenom_job.py --job APPLY_URL            # dry run: fills every step, stops before the final Submit
    python3 Phenom/02_Apply_Jobs/apply_phenom_job.py --links-file Phenom/data/links_pulled.txt --max 10 --live --hard-stop-minutes 45

Same rules as the other ATS projects: a visible captcha (or a challenge from an invisible one) is never solved;
answers from config/answers.json, then DeepSeek, then the option that keeps the application in consideration
(shared/guest_answers.py); jobs already applied to (data/apply_results.jsonl) are never sent twice;
marketing / WhatsApp / talent-community opt-ins are never ticked. Human pace: shared/human.py.
The form can be one page (Godrej) or several steps (Next / Continue); every step is filled the same way.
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
ATS = ROOT.parent
sys.path.insert(0, str(ATS))
from shared import guest_answers as G  # noqa: E402
from shared.human import pause, think, type_text, check_block, site_blocked, SiteBlocked  # noqa: E402

A = G.A
RESULTS = ROOT / "data" / "apply_results.jsonl"
PULLED = ROOT / "data" / "pulled_jobs.jsonl"
RUN_DIR = ROOT / "logs" / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
RUN_DIR.mkdir(parents=True, exist_ok=True)
SHOT = 0
NOSHOT_FILE = ROOT / "data" / "noshot_hosts.json"     # sites where a screenshot crashed Chrome
NOSHOT = set(json.loads(NOSHOT_FILE.read_text())) if NOSHOT_FILE.exists() else set()
DEBUG = bool(__import__('os').environ.get('PHENOM_DEBUG'))
NEXT_RE = re.compile(r"^\s*(next|continue|save (and|&) continue|save & next|proceed)\b", re.I)
FINAL_RE = re.compile(r"^\s*(apply( now)?|submit( application)?|send application|complete application)\s*$", re.I)
OPTIN_RE = re.compile(r"opt.?in|updates|alerts|marketing|newsletter|whatsapp|sms|text message|talent (community|network)|"
                      r"job (alerts|recommendations)|promotional", re.I)
CONSENT_RE = re.compile(r"privacy|terms|i (have read|agree|acknowledge|confirm|certify|consent)|declar|accurate|true and complete|"
                        r"i have had the opportunity to .{0,40}(read|review)|acknowledg|^\W*signature\W*$", re.I)


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(RUN_DIR / "run.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def shot(pg: Page, name: str):
    global SHOT
    SHOT += 1
    if __import__('os').environ.get('PHENOM_NOSHOT') or host_of(pg.url) in NOSHOT:
        return
    try:   # very tall pages crashed Chrome on a full-page shot (Thermo Fisher): viewport only there
        tall = pg.evaluate("() => document.body.scrollHeight") > 4000
        pg.screenshot(path=str(RUN_DIR / f"{SHOT:02d}_{name}.png"), full_page=not tall, timeout=15000)
    except Exception:
        pass


def host_of(url: str) -> str:
    return re.sub(r"https?://([^/]+).*", r"\1", url)


def dismiss_cookies(pg: Page):
    for t in ("Reject All", "Decline", "Accept All", "Accept all cookies", "Accept", "Allow", "I agree", "Got it"):
        b = pg.locator("button:visible").filter(has_text=re.compile(rf"^\s*{re.escape(t)}\s*$", re.I))
        if b.count():
            try:
                b.first.click(timeout=3000); pg.wait_for_timeout(800); return
            except Exception:
                pass


def captcha_challenge(pg: Page) -> list[str]:
    """Visible captcha only. The invisible reCAPTCHA badge (size=invisible) is not a challenge;
    its challenge frame (bframe) counts once it is shown."""
    out = []
    for fr in pg.frames:
        u = fr.url
        if not re.search(r"recaptcha|hcaptcha|turnstile|challenges\.cloudflare|captcha-delivery|arkose", u, re.I):
            continue
        if "size=invisible" in u:
            continue
        try:
            bb = fr.frame_element().bounding_box()
        except Exception:
            bb = None
        if bb and bb["width"] > 40 and bb["height"] > 40:
            out.append(re.sub(r"https?://([^/]+)/([^?]*).*", r"\1/\2", u)[:60])
    try:
        if pg.locator("input[name*=captcha i]:visible").count():
            out.append("captcha field")
    except Exception:
        pass
    return out


FIELDS = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
                     return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const root = document.querySelector('main') || document.body;
  const out = [];
  root.querySelectorAll('input, select, textarea').forEach((e, i) => {
    if (['hidden', 'submit', 'button', 'search', 'image', 'reset'].includes(e.type)) return;
    if (e.closest('header, nav, footer')) return;
    if (e.type !== 'file' && e.type !== 'radio' && e.type !== 'checkbox' && !vis(e)) return;
    if ((e.type === 'radio' || e.type === 'checkbox') && !vis(e) && !(e.labels && e.labels[0] && vis(e.labels[0]))
        && !(e.parentElement && vis(e.parentElement))) return;
    e.setAttribute('data-ph', String(i));
    let lab = '';
    const by = e.getAttribute('aria-labelledby');
    if (by) lab = by.split(/\s+/).map(id => (document.getElementById(id) || {}).innerText || '').join(' ');
    if (!lab && e.labels && e.labels[0]) lab = e.labels[0].innerText;
    if (!lab) lab = e.getAttribute('aria-label') || e.placeholder || '';
    let q = '';                                   // question text of a radio / checkbox group
    if (e.type === 'radio' || e.type === 'checkbox') {
      const fs = e.closest('fieldset, [role=radiogroup], [role=group]');
      const lg = fs && fs.querySelector('legend, [class*=label], [class*=question]');
      q = lg ? lg.innerText : '';
      if (!q) {                                   // climb until a line that is not one of the option labels
        const opts = new Set([...document.querySelectorAll(`input[name="${e.name}"]`)].map(x =>
          ((x.labels && x.labels[0] && x.labels[0].innerText) || x.value || '').trim().toLowerCase()));
        let b = e.parentElement;
        for (let k = 0; k < 7 && b && !q; k++, b = b.parentElement) {
          const line = (b.innerText || '').split('\n').map(s => s.trim()).find(s => s.length > 8 && !opts.has(s.toLowerCase()));
          if (line) q = line;
        } }
    }
    const wrap = e.closest('[class*=field], [class*=form-group], [class*=question], div');
    const near = wrap ? (wrap.innerText || '').slice(0, 300) : '';
    let grp = e.name;
    if (!grp && e.type === 'radio') { const c = e.closest('fieldset, [role=radiogroup], [role=group]') || e.parentElement.parentElement;
      if (!c.id) c.id = 'phgrp' + i; grp = '#' + c.id; }
    out.push({i, tag: e.tagName, type: e.type, id: e.id, name: grp,
              label: (lab || '').replace(/\s+/g, ' ').trim().slice(0, 300), q: (q || '').replace(/\s+/g, ' ').trim().slice(0, 300),
              req: e.required || e.getAttribute('aria-required') === 'true' || /\*/.test((lab || '') + ' ' + (q || '')),
              value: e.type === 'checkbox' || e.type === 'radio' ? (e.checked ? 'checked' : '') : (e.value || ''),
              options: e.tagName === 'SELECT' ? [...e.options].map(o => o.text.trim()) : [],
              near: near.replace(/\s+/g, ' ')});
  });
  return out;
}"""


def el(pg: Page, f: dict):
    return pg.locator(f"[data-ph='{f['i']}']").first


def tick(pg: Page, f: dict, on: bool = True) -> bool:
    """Check / uncheck a radio or checkbox: Playwright first, then its label, then a DOM click."""
    loc = el(pg, f)
    think()
    for how in ("pw", "label", "js"):
        try:
            if how == "pw":
                (loc.check if on else loc.uncheck)(force=True, timeout=5000)
            elif how == "label" and f["id"]:
                pg.locator(f"label[for='{f['id']}']").first.click(timeout=4000)
            elif how == "js":
                loc.evaluate("e => e.click()")
            pg.wait_for_timeout(300)
            if loc.is_checked() == on:
                return True
        except Exception:
            continue
    return False


def clean(label: str) -> str:
    return re.sub(r"\s*\*\s*", " ", label or "").strip()


def suggestion_index(val: str, texts: list[str]) -> int | None:
    """Exact text first, then a whole-word match (Indian -> India, never 'British Indian Ocean Territory')."""
    v = val.strip().lower()
    for k, s in enumerate(texts):
        if s.strip().lower() == v:
            return k
    stems = [v] + ([v[:-1]] if v.endswith("n") else [])        # nationality -> country (Indian -> India)
    for stem in stems:
        rx = re.compile(rf"(^|[\s(,]){re.escape(stem)}($|[\s),])", re.I)
        hits = [k for k, s in enumerate(texts) if rx.search(s) and not re.search(r"british|ocean|territor", s, re.I)]
        if hits:
            return min(hits, key=lambda k: len(texts[k]))
    return None


def set_text(pg: Page, f: dict, val: str) -> bool:
    if not val:
        return False
    loc = el(pg, f)
    try:
        if (loc.input_value() or "").strip():
            return True
        loc.scroll_into_view_if_needed(timeout=4000)
        think()
        if len(val) <= 120:
            type_text(loc, val)                     # key by key (human pace)
        else:
            loc.fill(val, timeout=8000)
        if len(val) <= 60:                          # type-ahead fields (citizenship, location): pick the suggestion
            pg.wait_for_timeout(1800)
            sug = pg.locator("[role=option]:visible, [role=listbox] li:visible, ul[class*=suggest] li:visible, "
                             "[class*=autocomplete] li:visible, [class*=typeahead] li:visible")
            if sug.count():
                texts = [sug.nth(k).inner_text().strip() for k in range(min(sug.count(), 15))]
                k = suggestion_index(val, texts)
                if k is None:
                    log(f"    no matching suggestion for {val!r} among {texts[:4]}")
                else:
                    think(); sug.nth(k).click(timeout=5000)
                    log(f"    suggestion picked: {texts[k][:50]!r}")
        return True
    except Exception as e:
        log(f"  could not fill {clean(f['label'])[:40]!r}: {str(e).splitlines()[0][:80]}")
        return False


def set_select(pg: Page, f: dict, pattern: str | None = None, label: str | None = None) -> str | None:
    opts = [o for o in f["options"] if o and not re.match(r"^(please select|select|choose|-+|--.*)$", o, re.I)]
    pick = label if label in opts else None
    if not pick and pattern:
        alts = pattern.split("|") if "(" not in pattern else [pattern]   # degree_regex: first alternative wins
        for alt in alts:
            pick = next((o for o in opts if re.search(alt, o, re.I)), None)
            if pick:
                break
    if not pick:
        return None
    try:
        think()
        el(pg, f).select_option(label=pick, timeout=8000)
        return pick
    except Exception as e:
        log(f"  could not select {pick!r}: {str(e).splitlines()[0][:80]}")
        return None


# Personal fields Phenom uses on every site (ids / labels) -> value or select pattern
PERSONAL = [
    (r"signature|^sign(ed)? (name|here)|^(your )?full (legal )?name|^legal name|^name$", "text",
     lambda: f"{A['first_name']} {A['last_name']}"),
    (r"^first ?name|given name", "text", lambda: A["first_name"]),
    (r"^last ?name|surname|family name", "text", lambda: A["last_name"]),
    (r"^(confirm )?e-?mail", "text", lambda: A["email"]),
    (r"extension|\bext\b", "skip", None),
    (r"phone.*(code|country)|country ?code|dial", "select", lambda: r"^india\b|\(\+91\)|\+91"),
    (r"phone|mobile", "text", lambda: G.DIGITS),
    (r"^country( of residence)?$|^country\b", "select", lambda: r"^india$"),
    (r"^(state|province|region|county)", "select", lambda: A["state_regex"]),
    (r"^(city|town|municipality)", "text", lambda: A["city"]),
    (r"address( line)? ?1|street|^address$", "text", lambda: A["address_line1"]),
    (r"address( line)? ?2", "text", lambda: A["address_line2"]),
    (r"zip|postal|pin ?code", "text", lambda: A["postal_code"]),
    (r"linkedin", "text", lambda: A["linkedin_url"]),
    (r"preferred name|chosen name|name you prefer", "skip", None),
    (r"^degree|education level|highest (level of )?(education|qualification)|qualification", "select-empty",
     lambda: A["education"]["degree_regex"]),
    (r"school|university|institution|college", "text", lambda: A["education"]["school"]),
    (r"field of study|major|discipline|specialization", "text", lambda: A["education"]["field"]),
    (r"\bgpa\b|grade|overall result|percentage", "text", lambda: A["education"]["gpa"]),
    (r"role description|job description|^description|responsibilit", "text", lambda: role_description()),
    (r"pronoun", "skip", None),
]


_DESC_USED = {"n": 0}


def role_description() -> str:
    """Work-history description: the latest role's text for the first entry, a neutral line for older ones."""
    _DESC_USED["n"] += 1
    return A["latest_job"]["description"] if _DESC_USED["n"] == 1 else \
        "Programme and delivery leadership role; details in the attached CV."


def fill_step(pg: Page, jobline: str) -> int:
    """Fill every visible field of the current step. Returns the number of fields changed."""
    changed = 0
    fields = pg.evaluate(FIELDS)
    groups: dict[str, list[dict]] = {}
    for f in fields:
        if f["type"] in ("radio", "checkbox") and f["name"]:
            groups.setdefault(f["name"], []).append(f)
    # 1. resume upload (Phenom parses it and may pre-fill the rest)
    for f in fields:
        if f["type"] == "file" and re.search(r"resume|cv|upload", f["label"] + f["near"], re.I) and not f.get("value"):
            if pg.get_by_text(re.compile(re.escape(G.CV.name), re.I)).count():
                break
            el(pg, f).set_input_files(str(G.CV)); log(f"  CV attached: {G.CV.name}")
            pg.wait_for_timeout(9000); changed += 1
            fields = pg.evaluate(FIELDS)
            break
    done_groups = set()
    if DEBUG:
        (RUN_DIR / f"fields_{SHOT:02d}.json").write_text(json.dumps(fields, indent=1), encoding="utf-8")
    for f in fields:
        if DEBUG:
            log(f"    . {f['tag']} {f['type']} id={f['id'][:40]!r} name={f['name'][:30]!r} label={clean(f['label'])[:40]!r} val={f['value'][:20]!r}")
        lab = clean(f["label"] or f["id"])
        key = (f["id"] + " " + lab).strip()
        if f["type"] == "file":
            continue
        if f["type"] in ("radio", "checkbox") and f["name"] and len(groups.get(f["name"], [])) > 1:
            if f["name"] in done_groups:
                continue
            done_groups.add(f["name"])
            grp = groups[f["name"]]
            if any(g["value"] for g in grp):
                continue
            q = clean(grp[0]["q"]) or lab
            opts = [clean(g["label"]) for g in grp]
            ans, src = G.answer_choice(q, opts, jobline, any(g["req"] for g in grp), f["type"])
            if ans and ans in opts:
                g = grp[opts.index(ans)]
                if tick(pg, g):
                    log(f"  Q {q[:65]!r} -> {ans!r} ({src})"); changed += 1
                else:
                    log(f"  could not select {ans!r} for {q[:50]!r}")
            continue
        if f["type"] == "checkbox":
            txt = (f["label"] + " " + f["near"])[:300]
            if f["value"] and OPTIN_RE.search(f["label"] or ""):
                tick(pg, f, on=False)
                log(f"  unticked pre-ticked opt-in: {clean(f['label'])[:60]!r}"); changed += 1
                continue
            if f["value"] or OPTIN_RE.search(f["label"] or "") or not (CONSENT_RE.search(txt) or CONSENT_RE.search(f["label"] or "")):
                continue
            if not tick(pg, f):
                log(f"  could not tick {clean(f['label'])[:50]!r}"); continue
            log(f"  ticked: {clean(f['label'])[:70]!r}"); changed += 1
            continue
        rule = next((r for r in PERSONAL if re.search(r[0], lab, re.I) or re.search(r[0], f["id"], re.I)), None)
        if f["tag"] == "TEXTAREA" and re.search(r"description|responsibilit", lab + f["id"], re.I) and f["value"]:
            v = el(pg, f).input_value()
            fixed = re.sub(r"[ \t]+", " ", re.sub(r"[^\x20-\x7E]", " ", v.replace("\u2014", "-").replace("\u2013", "-")
                                                     .replace("\u2019", "'").replace("\u2022", "-")
                                                     .replace("<", "under ").replace(">", "over ").replace("&", "and"))).strip()
            if len(fixed) > 950:                  # long parsed text is refused ("Enter a valid string")
                cut = fixed[:950]
                fixed = cut[: cut.rfind(". ") + 1] if cut.rfind(". ") > 300 else cut.rstrip()
            if fixed != v:                        # resume-parsed text: Workday-backed forms reject some characters
                el(pg, f).fill(fixed)
                el(pg, f).evaluate("e => { e.dispatchEvent(new Event('input', {bubbles: true}));"
                                   " e.dispatchEvent(new Event('change', {bubbles: true})); e.blur(); }")
                log(f"  {lab[:30]!r} cleaned ({len(v)} -> {len(fixed)} chars)"); changed += 1
            continue
        if rule and rule[1] == "select-empty" and f["tag"] == "SELECT":
            cur = el(pg, f).evaluate("e => e.options[e.selectedIndex] ? e.options[e.selectedIndex].text : ''").strip()
            if not cur or re.match(r"^(please )?select|^choose|^-+$", cur, re.I):
                pat = rule[2]()
                k = re.search(r"education\w*\[(\d+)\]", f["id"], re.I)
                if k and int(k.group(1)) > 0 and re.search(r"degree", lab, re.I):
                    pat = "Bachelor|Graduate|Other"     # older rows from the parsed CV: first degree
                pick = set_select(pg, f, pat)
                if pick:
                    log(f"  {lab[:40]!r} -> {pick!r}"); changed += 1
                    continue
            else:
                continue
            rule = None                          # e.g. "minimum qualifications? Yes/No": answer it normally
        if rule and rule[1] == "select" and f["tag"] == "SELECT":
            cur = el(pg, f).evaluate("e => e.options[e.selectedIndex] ? e.options[e.selectedIndex].text : ''").strip()
            if not re.search(rule[2](), cur, re.I):
                pick = set_select(pg, f, rule[2]())
                if pick:
                    log(f"  {lab[:40]!r} -> {pick!r}" + (f" (was {cur!r})" if cur and not re.match(r"^(please )?select|^-+$", cur, re.I) else ""))
                    changed += 1; pg.wait_for_timeout(2500)
            continue
        if (re.search(r"phone|mobile", lab, re.I) and not re.search(r"extension|\bext\b|code|type", lab, re.I)
                and f["tag"] != "SELECT" and f["value"] and re.sub(r"\D", "", f["value"]) != G.DIGITS):
            try:
                el(pg, f).fill("")
                type_text(el(pg, f), G.DIGITS); log(f"  {lab[:40]!r} corrected to 10 digits"); changed += 1
            except Exception as e:
                log(f"  could not correct phone: {str(e).splitlines()[0][:80]}")
            continue
        if f["value"] and not (f["tag"] == "SELECT" and re.match(r"^(please select|select.*|-+)?$", f["value"], re.I)):
            continue
        if f["tag"] == "SELECT":
            cur = el(pg, f).evaluate("e => e.options[e.selectedIndex] ? e.options[e.selectedIndex].text : ''")
            if cur and not re.match(r"^(please select|select.*|choose.*|-+)$", cur.strip(), re.I):
                continue
        if rule and rule[1] == "text" and f["tag"] == "SELECT" and re.search(r"school|university|field of study|major|discipline", lab, re.I):
            cur = el(pg, f).evaluate("e => e.options[e.selectedIndex] ? e.options[e.selectedIndex].text : ''").strip()
            if not cur or re.match(r"^(please )?select|^choose|^-+$", cur, re.I):
                key = "school_search" if re.search(r"school|university", lab, re.I) else "field_search"
                pick = set_select(pg, f, "|".join(re.escape(s) for s in A["education"][key]))
                if pick:
                    log(f"  {lab[:40]!r} -> {pick!r}"); changed += 1
            continue
        if rule and rule[1] == "skip":
            continue
        if rule and rule[1] == "text" and f["tag"] != "SELECT":
            if set_text(pg, f, rule[2]()):
                log(f"  {lab[:40]!r} filled"); changed += 1
            continue
        if not f["req"] and not G.rule_for(lab):
            continue                             # optional voluntary question without a rule: leave empty
        if f["tag"] == "SELECT":
            ans, src = G.answer_choice(lab, f["options"], jobline, f["req"])
            if ans and set_select(pg, f, label=ans):
                log(f"  Q {lab[:65]!r} -> {ans!r} ({src})"); changed += 1
        elif f["type"] not in ("radio", "checkbox"):
            ans, src = G.answer_text(lab, jobline, f["req"])
            if ans and set_text(pg, f, ans[:1500]):
                log(f"  Q {lab[:65]!r} -> {ans[:55]!r} ({src})"); changed += 1
    return changed


def missing_required(pg: Page) -> list[str]:
    out = []
    for f in pg.evaluate(FIELDS):
        if not f["req"] or f["type"] == "file":
            continue
        if f["type"] in ("radio", "checkbox"):
            sel = f"{f['name']} input:checked" if f["name"].startswith("#") else f"[name='{f['name']}']:checked"
            if f["type"] == "radio" and not pg.locator(sel).count():
                out.append(clean(f["q"] or f["label"])[:50])
            if f["type"] == "checkbox" and not f["value"] and CONSENT_RE.search(f["label"]) and not OPTIN_RE.search(f["label"]):
                out.append(clean(f["label"])[:50])
            continue
        v = f["value"]
        if f["tag"] == "SELECT":
            v = el(pg, f).evaluate("e => e.options[e.selectedIndex] ? e.options[e.selectedIndex].text : ''")
            if re.match(r"^(please select|select.*|choose.*|-+)?$", (v or "").strip(), re.I):
                v = ""
        if not str(v or "").strip():
            out.append(clean(f["label"] or f["id"])[:50])
    if DEBUG:
        log("    errors at:", pg.evaluate("""() => [...document.querySelectorAll('[class*=error], [role=alert]')]
          .filter(e => e.getBoundingClientRect().height > 0).map(e => { let b = e;
            for (let k = 0; k < 6 && b; k++, b = b.parentElement) { const f = b.querySelector('input, textarea, select');
              if (f) return (f.id || f.name) + ' = ' + String(f.value).slice(0, 80); } return e.innerText.slice(0, 40); })"""))
    errs = pg.locator("[class*=error]:visible, [role=alert]:visible")
    for k in range(min(errs.count(), 5)):
        t = errs.nth(k).inner_text().strip()
        if t and len(t) < 120:
            out.append("error: " + t)
    return list(dict.fromkeys(out))


def settle(pg: Page, max_s: int = 40):
    """Wait until no loading spinner / overlay is visible."""
    spin = pg.locator("[class*=spinner]:visible, [class*=loader]:visible, [class*=loading]:visible, [aria-busy=true]:visible")
    for _ in range(max_s):
        try:
            if not spin.count():
                break
        except Exception:
            break
        pg.wait_for_timeout(1000)
    pg.wait_for_timeout(1500)


def buttons(pg: Page, rx: re.Pattern):
    return pg.locator("main button:visible, main a[role=button]:visible, form button:visible, "
                      "button[type=submit]:visible").filter(has_text=rx)


def apply_one(pg: Page, job: str, live: bool, title: str = "", company: str = "", location: str = "") -> dict:
    host = host_of(job)
    res = {"job": job, "live": live, "company": company or host,
           "job_seq": (re.search(r"jobSeqNo=([A-Za-z0-9]+)", job) or [None, ""])[1]}
    if site_blocked(host):
        res["status"] = "skipped"; res["error"] = f"site blocked {site_blocked(host):.0f} more min"; return res
    pg.goto(job, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(8000)
    check_block(pg.locator("body").inner_text()[:3000] if "apply" not in pg.url else "", host, log)
    dismiss_cookies(pg)
    if "/apply" not in pg.url:                  # a job page URL: click its Apply button
        b = pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"^\s*apply( now)?\s*$", re.I))
        if not b.count():
            res["status"] = "skipped"; res["error"] = "no Apply button"; shot(pg, "no_apply"); return res
        b.first.click(); pg.wait_for_timeout(8000)
    if host_of(pg.url) != host:
        res["status"] = "skipped"; res["error"] = f"apply leaves the site: {pg.url[:90]}"; return res
    h = pg.locator("main h1:visible, main h2:visible, h1:visible")
    res["title"] = title or (h.first.inner_text().strip().split("\n")[0][:100] if h.count() else "")
    log(f"=== {res['company']} | {res['title']} | {job[:100]}")
    body = pg.locator("body").inner_text()
    if re.search(r"already applied|you have applied", body, re.I):
        res["status"] = "already_applied"; return res
    if re.search(r"(sign in|log ?in|create (an )?account) to (apply|continue)", body, re.I) and not pg.locator("#firstName, input[type=file]").count():
        res["status"] = "skipped"; res["error"] = "login required"; shot(pg, "login"); return res
    res["location"] = location
    india = G.set_job_location(location)          # outside India the answers.json "abroad" answers apply
    log(f"  job location: {location or '(unknown - treated as India)'}{'' if india else ' -> abroad answers'}")
    jobline = f"{res['title']} | {res['company']}" + (f" | {location}" if location else "")
    _DESC_USED["n"] = 0
    for step in range(1, 9):
        settle(pg)
        cap = captcha_challenge(pg)
        if cap:
            res["status"] = "captcha"; res["captcha"] = cap; log("  captcha, skipped:", cap); shot(pg, "captcha"); return res
        for _ in range(2):                        # a second pass picks up fields revealed by the first
            if not fill_step(pg, jobline):
                break
            pg.wait_for_timeout(1500)
        nxt, fin = buttons(pg, NEXT_RE), buttons(pg, FINAL_RE)
        shot(pg, f"step{step}")
        missing = missing_required(pg)
        if missing:
            if DEBUG:
                (RUN_DIR / f"blocked_step{step}.html").write_text(pg.evaluate("() => (document.querySelector('main') || document.body).outerHTML"), encoding="utf-8")
            res["missing"] = missing; res["status"] = "needs_review"
            log(f"  step {step}: NOT continuing - missing:", missing); return res
        if nxt.count() and not fin.count():
            log(f"  step {step} done -> {nxt.last.inner_text().strip()!r}")
            before = (pg.url, [f["id"] or f["label"] for f in pg.evaluate(FIELDS)])
            think(); nxt.last.click(); pg.wait_for_timeout(2000); settle(pg); pause("between_steps", log)
            for _ in range(3):                    # Next may still be working: wait for the step to change
                if (pg.url, [f["id"] or f["label"] for f in pg.evaluate(FIELDS)]) != before:
                    break
                settle(pg); pg.wait_for_timeout(4000)
            continue
        if not fin.count():
            res["status"] = "needs_review"; res["error"] = f"no Next / Submit button at step {step}"; return res
        if not live:
            res["status"] = "dry_run_ok"; log(f"  dry run complete at step {step}; {fin.last.inner_text().strip()!r} NOT clicked")
            return res
        log("  submitting")
        think(); fin.last.click()
        for _ in range(30):
            pg.wait_for_timeout(1500)
            if captcha_challenge(pg):
                res["status"] = "captcha_at_submit"; break
            txt = pg.locator("body").inner_text()
            check_block(txt[:3000] if not G.CONFIRM_RE.search(txt) else "", host, log)
            if G.CONFIRM_RE.search(txt) or re.search(r"thank|success|applied|confirmation", pg.url, re.I):
                res["status"] = "applied"
                res["confirmation"] = (re.search(r".{0,60}(thank|submitted|received|successfully).{0,100}", txt, re.I | re.S)
                                       or [""])[0].replace("\n", " ")[:200]
                break
            bad = missing_required(pg)
            if bad and _ > 4:
                res["status"] = "needs_review"; res["missing"] = bad; break
        else:
            res["status"] = "unconfirmed"
        shot(pg, "after_submit")
        log(f"  result: {res['status']} {res.get('confirmation', '')}")
        return res
    res["status"] = "needs_review"; res["error"] = "more than 8 steps"
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", action="append", default=[], help="Phenom apply URL (or job page URL)")
    ap.add_argument("--links-file", help="file of apply URLs, e.g. Phenom/data/links_pulled.txt (01_Pull_Jobs)")
    ap.add_argument("--hard-stop-minutes", type=float, default=0)
    ap.add_argument("--max", type=int, default=10)
    ap.add_argument("--live", action="store_true")
    a = ap.parse_args()
    done = set()
    if RESULTS.exists():
        for l in RESULTS.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            if r.get("status") in ("applied", "already_applied"):
                done.add(r.get("job_seq") or r["job"])
    info = {}
    if PULLED.exists():
        for l in PULLED.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            info[r["job_seq"]] = r
    jobs = list(a.job)
    if a.links_file:
        jobs += [l.strip() for l in Path(a.links_file).read_text().splitlines() if l.strip()]
    seq = lambda u: (re.search(r"jobSeqNo=([A-Za-z0-9]+)", u) or [None, u])[1]
    jobs = [j for j in dict.fromkeys(jobs) if seq(j) not in done]
    log(f"{len(jobs)} candidate job(s), max {a.max}, live={a.live}, logs={RUN_DIR}")
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
        ctx = b.new_context(viewport={"width": 1280, "height": 1000})
        pg = ctx.new_page()
        pg.set_default_timeout(15000)
        t0 = time.time()
        for n, job in enumerate(jobs):
            if sum(r["status"] in ("applied", "dry_run_ok") for r in out) >= a.max:
                break
            if a.hard_stop_minutes and time.time() - t0 > a.hard_stop_minutes * 60:
                log(f"hard stop ({a.hard_stop_minutes:g} min) reached"); break
            if n:
                pause("between_jobs" if out and out[-1]["status"] in ("applied", "dry_run_ok") else "between_pages", log)
            meta = info.get(seq(job), {})
            try:
                r = apply_one(pg, job, a.live, meta.get("title", ""), meta.get("company", ""), meta.get("location", ""))
            except SiteBlocked as e:
                r = {"job": job, "live": a.live, "status": "blocked", "error": str(e)[:200]}
            except Exception as e:
                r = {"job": job, "live": a.live, "status": "failed", "error": str(e).splitlines()[0][:200]}
                log("  ERROR:", r["error"])
                if "has been closed" in str(e):          # Chrome crashed (seen on a screenshot): reopen, no shots there
                    NOSHOT.add(host_of(job)); NOSHOT_FILE.write_text(json.dumps(sorted(NOSHOT)))
                    try:
                        b.close()
                    except Exception:
                        pass
                    b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
                    ctx = b.new_context(viewport={"width": 1280, "height": 1000})
                    pg = ctx.new_page(); pg.set_default_timeout(15000)
                    log("  browser restarted; screenshots off for", host_of(job))
                else:
                    shot(pg, "error")
            r["finished"] = dt.datetime.now().isoformat(timespec="seconds")
            out.append(r)
            with open(RESULTS, "a", encoding="utf-8") as f:   # saved per job: a hard stop never loses results
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            for extra in ctx.pages[1:]:
                extra.close()
        b.close()
    log("SUMMARY:", [(r.get("company", ""), (r.get("title") or "")[:40], r["status"]) for r in out])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
