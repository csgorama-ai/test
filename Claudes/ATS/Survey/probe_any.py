"""Generic ATS survey probe. For each job URL: open it, click an Apply-type button (never LinkedIn/Indeed/Google
import), and report captcha, login wall and form fields. NEVER fills or submits anything.

    python probe_any.py <ats_name> <job_url> [<job_url> ...]
Results are appended to results.jsonl (one line per job) and printed.
"""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
ATS, URLS = sys.argv[1], sys.argv[2:]
APPLY = re.compile(r"^\s*(apply( now| here| online| to (this )?(position|job|role)| for (this |the )?(job|position|role|opening))?|i.?m interested|submit application|fill manually|continue to apply|start (your )?application|apply as guest|continue as guest)\s*[»>›→]?\s*$", re.I)
SKIP = re.compile(r"linkedin|indeed|google|facebook|seek|xing|refer", re.I)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def captcha(pg):
    out = []
    for fr in pg.frames:
        if re.search(r"recaptcha|hcaptcha|turnstile|challenges\.cloudflare|captcha-delivery|arkose|funcaptcha|geetest", fr.url, re.I):
            try:
                bb = fr.frame_element().bounding_box()
                sz = f"{int(bb['width'])}x{int(bb['height'])}" if bb else "0x0"
            except Exception:
                sz = "?"
            out.append(re.sub(r"https?://([^/]+).*", r"\1", fr.url) + " " + sz)
        try:
            if fr.locator("input[name*=captcha i], input[id*=captcha i], img[src*=captcha i], img[alt*=captcha i]").count():
                out.append("captcha field")
        except Exception:
            pass
    try:
        if pg.locator("text=/verify you are human|are you a robot|security check|verification required/i >> visible=true").count():
            out.append("human-check text")
    except Exception:
        pass
    return sorted(set(out))


# Invisible captchas only step in at Submit (Workable: clean form, Turnstile at Submit). Detect their scripts.
INVISIBLE_JS = r"""() => {
  const s = [...document.scripts].map(x => x.src || "").join(" ") + " " + [...document.querySelectorAll("iframe")].map(f => f.src || "").join(" ");
  const out = [];
  if (/recaptcha\/(api|enterprise)\.js|google\.com\/recaptcha|gstatic\.com\/recaptcha/i.test(s) || window.grecaptcha) out.push("reCAPTCHA");
  if (/challenges\.cloudflare\.com\/turnstile/i.test(s) || window.turnstile) out.push("Turnstile");
  if (/hcaptcha\.com/i.test(s) || window.hcaptcha) out.push("hCaptcha");
  if (/captcha-delivery|datadome/i.test(s)) out.push("DataDome");
  if (/arkoselabs|funcaptcha/i.test(s)) out.push("Arkose");
  return out; }"""


def invisible(pg):
    found = set()
    for fr in pg.frames:
        try:
            found.update(fr.evaluate(INVISIBLE_JS))
        except Exception:
            pass
    return sorted(found)


def employer(url):
    """company key for the employer percentage: subdomain (breezy/teamtailor/zoho), else host + first path part"""
    m = re.match(r"https?://([^/]+)(/[^/?#]*)?", url or "")
    if not m:
        return ""
    host, first = m.group(1).lower(), (m.group(2) or "").lower()
    if re.search(r"\.(breezy\.hr|teamtailor\.com|zohorecruit\.\w+|personio\.\w+)$", host):
        return host.split(".")[0]
    if "careers-page.com" in host:          # Manatal: careers-page.com/<company>/job/... or <company>.careers-page.com
        sub = host.split(".")[0]
        return "manatal:" + (first.strip("/") if sub in ("www", "careers-page") else sub)
    if re.search(r"ultipro\.com|adp\.com|avature\.net|myworkdayjobs", host):
        return host + first
    return host


FIELDS = r"""() => [...document.querySelectorAll('input,select,textarea')]
  .filter(e => !['hidden','submit','button','reset'].includes(e.type) && (e.type === 'file' || e.getBoundingClientRect().width > 0))
  .map(e => ({t: e.type || e.tagName.toLowerCase(), n: (e.name || e.id || e.getAttribute('aria-label') || e.placeholder || '').slice(0, 40)}))"""


def all_fields(pg):
    f = []
    for fr in pg.frames:
        try:
            f += fr.evaluate(FIELDS)
        except Exception:
            pass
    return f


def dismiss(pg):
    for name in ("Accept all", "Accept All", "Accept", "Reject all", "Reject All", "Decline", "Allow all", "I agree", "Got it", "OK"):
        try:
            bt = pg.locator("button:visible, a:visible").filter(has_text=re.compile(rf"^\s*{name}\s*$", re.I))
            if bt.count():
                bt.first.click(timeout=3000); pg.wait_for_timeout(600); return
        except Exception:
            pass


def click_apply(pg):
    for fr in [pg.main_frame] + [f for f in pg.frames if f != pg.main_frame]:
        try:
            loc = fr.locator("a:visible, button:visible, input[type=button]:visible, input[type=submit]:visible, [role=button]:visible")
            n = loc.count()
            for i in range(min(n, 200)):
                el = loc.nth(i)
                txt = (el.inner_text(timeout=1000) or el.get_attribute("value") or "").strip()
                if txt and APPLY.match(txt) and not SKIP.search(txt):
                    el.scroll_into_view_if_needed(timeout=3000)
                    el.click(timeout=8000)
                    return txt
        except Exception:
            continue
    return None


rows = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    ctx = b.new_context(viewport={"width": 1280, "height": 1000})
    pg = ctx.new_page()
    pg.set_default_timeout(15000)
    for i, url in enumerate(URLS, 1):
        r = {"ats": ATS, "n": i, "url": url, "employer": employer(url), "at": time.strftime("%Y-%m-%d %H:%M")}
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=45000)
            pg.wait_for_timeout(5000)
            for _ in range(10):   # slow apps (ADP) still show a spinner after 5 s
                try:
                    if pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"apply", re.I)).count() or len(all_fields(pg)) >= 3:
                        break
                except Exception:
                    pass
                pg.wait_for_timeout(2000)
            dismiss(pg)
            r["job_captcha"] = captcha(pg)
            steps = []
            cur = pg
            for _ in range(2):  # job page -> apply page (-> 'fill manually' style chooser)
                before = len(ctx.pages)
                clicked = click_apply(cur)
                if not clicked:
                    break
                steps.append(clicked)
                cur.wait_for_timeout(5500)
                if len(ctx.pages) > before:
                    cur = ctx.pages[-1]; cur.wait_for_timeout(3000)
                dismiss(cur)
                if len([f for f in all_fields(cur) if f["t"] not in ("checkbox", "radio")]) >= 3:
                    break
            r["clicked"] = steps
            r["apply_url"] = cur.url[:140]
            r["captcha"] = captcha(cur)
            r["invisible_captcha"] = sorted(set(invisible(pg) + invisible(cur)))
            fields = all_fields(cur)
            r["n_fields"] = len(fields)
            r["resume_field"] = any(f["t"] == "file" for f in fields)
            r["password_field"] = any(f["t"] == "password" for f in fields)
            body = ""
            try:
                body = cur.inner_text("body")[:3000]
            except Exception:
                pass
            r["login_wall"] = r["password_field"] or bool(re.search(r"\b(sign in|log ?in|create (an )?account)\b", body, re.I) and len(fields) < 6)
            if r["captcha"] or r["job_captcha"]:
                r["result"] = "CAPTCHA"
            elif not steps and r["n_fields"] >= 3 and r["resume_field"]:
                r["result"] = "guest form ok"  # form is inline on the job page (e.g. Teamtailor)
            elif not steps:
                r["result"] = "no apply button"
            elif r["login_wall"]:
                r["result"] = "login/account"
            elif r["n_fields"] >= 3:
                r["result"] = "guest form ok"
            else:
                r["result"] = "unclear"
            if r["result"] == "guest form ok" and r["invisible_captcha"]:
                r["result"] = "guest form + invisible captcha"   # may still block at Submit
            cur.screenshot(path=str(OUT / "shots" / f"{ATS}_{i:02d}.png"), full_page=False) if (OUT / "shots").exists() or (OUT / "shots").mkdir() is None else None
            for extra in ctx.pages[1:]:
                extra.close()
        except Exception as e:
            r["result"] = "error: " + str(e).splitlines()[0][:90]
        rows.append(r)
        log(f"[{ATS} {i}] {r['result']:15s} captcha={r.get('captcha') or r.get('job_captcha')} invisible={r.get('invisible_captcha')} fields={r.get('n_fields')} resume={r.get('resume_field')} "
            f"clicked={r.get('clicked')} | {r.get('apply_url', url)[:80]}")
    b.close()
with open(OUT / "results.jsonl", "a", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
summary = {}
for r in rows:
    k = r["result"].split(":")[0]
    summary[k] = summary.get(k, 0) + 1
log(f"SUMMARY {ATS}: {summary}")
