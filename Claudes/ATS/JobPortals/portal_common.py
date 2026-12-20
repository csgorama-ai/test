"""Shared helpers for the job-portal apply scripts (Dice, NaukriGulf, Bayt, JobStreet, Reed, StepStone, SEEK ...).
Portals work like LinkedIn / Naukri: sign in once, search, apply inside the portal (no job pull).
* One saved Chrome profile per portal (JobPortals/profiles/<key>) so the sign-in is reused - at most
  4 sign-ins per portal per hour (shared/human.signin_allowed).
* Human speed (Claudes/AGENTS.md section 3): shared/human.py pacing; block pages stop that portal for 45 min.
* A visible captcha / bot check is never solved: the portal is skipped for this run.
* Email = ATS applicant email; password = the Naukri password (CRM/Configs/naukri_config.json),
  or a per-portal password saved in ATS/data/ats_credentials.json (common.site_password).
"""
from __future__ import annotations
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent            # ATS/JobPortals
ATS = ROOT.parent
CLAUDES = ATS.parent
sys.path.insert(0, str(ATS))
from shared import common as C  # noqa: E402
from shared.human import pause, think, check_block, site_blocked, signin_allowed, SiteBlocked  # noqa: E402

CFG = json.loads((ROOT / "config" / "portals.json").read_text(encoding="utf-8"))
A = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
RESULTS = ROOT / "data" / "apply_results.jsonl"
PROFILES = ROOT / "profiles"

CAPTCHA_RE = re.compile(r"recaptcha|hcaptcha|turnstile|challenges\.cloudflare|captcha-delivery|arkose|perimeterx|"
                        r"px-captcha|datadome", re.I)
BOT_TEXT_RE = re.compile(r"verify you are (a )?human|are you a robot|checking your browser|press (&|and) hold|"
                         r"unusual (activity|traffic)|access denied|request blocked|just a moment", re.I)


def portal(key: str) -> dict:
    """Portal config; helper scripts that are not a portal (e.g. naukri_ext) get a minimal entry."""
    return next((p for p in CFG["portals"] if p["key"] == key),
                {"key": key, "name": key, "home": "https://www.naukri.com/", "enabled": False})


def site_of(p: dict) -> str:
    return re.sub(r"^https?://(www\.)?([^/]+).*", r"\2", p["home"])


def credentials(p: dict) -> tuple[str, str]:
    """(email, password) for this portal. Never logged."""
    import os
    email = os.environ.get("PORTAL_EMAIL") or p.get("email") or CFG.get("email") or A["email"]
    pw = C.site_password(site_of(p))
    if not pw:
        try:
            cfg = json.loads((CLAUDES / "CRM" / "Configs" / "naukri_config.json").read_text(encoding="utf-8-sig"))
            cred = CLAUDES / "CRM" / "Configs" / "naukri_credentials.json"   # 2026-12-20: password kept here
            if cred.exists():
                cfg.setdefault("naukri_credentials", {}).update(json.loads(cred.read_text(encoding="utf-8-sig")))
            pw = (cfg.get("naukri_credentials") or {}).get("password", "")
        except Exception:
            pw = ""
    return email, pw


def strong_password(p: dict) -> str:
    """The Naukri password made to meet a stricter rule (lower + upper + digit, 8+ chars), saved for this portal
    only (ATS/data/ats_credentials.json) so later sign-ins use the same one. Never logged."""
    email, pw = credentials(p)
    if re.search(r"[a-z]", pw) and re.search(r"[A-Z]", pw) and re.search(r"\d", pw) and len(pw) >= 8 \
            and C.site_password(site_of(p)):
        return pw
    if not re.search(r"[A-Z]", pw):
        i = next((k for k, ch in enumerate(pw) if ch.isalpha()), None)
        pw = pw[:i] + pw[i].upper() + pw[i + 1:] if i is not None else pw + "A"
    if not re.search(r"[a-z]", pw):
        pw += "a"
    if not re.search(r"\d", pw):
        pw += "7"
    while len(pw) < 8:
        pw += "9"
    C.set_site_password(site_of(p), pw)
    return pw


class Run:
    """One portal run: log file, screenshots and results in JobPortals/logs/<key>/<timestamp>/."""

    def __init__(self, key: str):
        self.p = portal(key)
        self.key = key
        self.dir = ROOT / "logs" / key / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.n = 0

    def log(self, *a):
        line = time.strftime("%H:%M:%S ") + f"[{self.key}] " + " ".join(str(x) for x in a)
        print(line, flush=True)
        with open(self.dir / "run.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def shot(self, pg, name: str):
        self.n += 1
        try:
            pg.screenshot(path=str(self.dir / f"{self.n:02d}_{name}.png"), full_page=False)
        except Exception:
            pass

    def snapshot(self, pg, name: str) -> dict:
        """Screenshot + a JSON list of the visible controls (inputs, buttons, links) - used to write adapters."""
        self.shot(pg, name)
        info = pg.evaluate(r"""() => {
          const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
          const txt = e => (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 80);
          return {
            title: document.title, url: location.href,
            inputs: [...document.querySelectorAll('input, select, textarea')].filter(vis).slice(0, 40).map(e =>
              ({tag: e.tagName, type: e.type, name: e.name, id: e.id, ph: e.placeholder || '', aria: e.getAttribute('aria-label') || ''})),
            buttons: [...document.querySelectorAll('button, [role=button], input[type=submit]')].filter(vis).slice(0, 60).map(e =>
              ({text: txt(e), id: e.id, cls: (e.className && e.className.baseVal === undefined ? e.className : '').slice(0, 60),
                testid: e.getAttribute('data-testid') || e.getAttribute('data-cy') || ''})),
            links: [...document.querySelectorAll('a[href]')].filter(vis).slice(0, 120).map(e => ({text: txt(e), href: e.href.slice(0, 160)})),
            iframes: [...document.querySelectorAll('iframe')].map(f => (f.src || '').slice(0, 120)),
          };
        }""")
        info["bot_check"] = bot_check(pg)
        (self.dir / f"{self.n:02d}_{name}.json").write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
        return info

    def record(self, r: dict):
        RESULTS.parent.mkdir(exist_ok=True)
        r = {"portal": self.key, "at": dt.datetime.now().isoformat(timespec="seconds"), **r}
        with open(RESULTS, "a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def bot_check(pg) -> str:
    """'' when the page is usable, else what blocks it (captcha frame, bot-check text, block page)."""
    for fr in pg.frames:
        if CAPTCHA_RE.search(fr.url or ""):
            try:
                bb = fr.frame_element().bounding_box()
                if bb and bb["width"] > 40 and bb["height"] > 40:
                    return "captcha: " + re.sub(r"https?://([^/]+).*", r"\1", fr.url)
            except Exception:
                pass
    try:
        body = pg.locator("body").inner_text(timeout=5000)[:3000]
    except Exception:
        body = ""
    m = BOT_TEXT_RE.search(body)
    return f"bot check: {m.group(0)}" if m else ""


def applied_before(key: str) -> set[str]:
    done = set()
    if RESULTS.exists():
        for line in RESULTS.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("portal") == key and r.get("status") == "applied":
                done.add(r.get("job", "").split("?")[0].rstrip("/"))
    return done


def open_portal(pw, key: str):
    """Persistent Chrome context for this portal (own profile = own saved sign-in)."""
    prof = PROFILES / key
    prof.mkdir(parents=True, exist_ok=True)
    args = ["--disable-blink-features=AutomationControlled"]
    hosts = portal(key).get("dns_pin") or []
    if hosts:   # home router DNS fails for some hosts (shared/dns_pin.py): resolve via 1.1.1.1 / 8.8.8.8
        from shared.dns_pin import chrome_dns_args
        args += chrome_dns_args(hosts)
    ctx = pw.chromium.launch_persistent_context(
        str(prof), channel="chrome", headless=False, viewport={"width": 1280, "height": 1000},
        args=args, timeout=60000)
    pg = ctx.pages[0] if ctx.pages else ctx.new_page()
    pg.set_default_timeout(15000)
    return ctx, pg


def goto(run: Run, pg, url: str, label: str) -> str:
    """Human-speed page load (6-15 s before it). Returns '' or the bot-check reason (portal stops)."""
    pause("between_pages", run.log)
    run.log(f"open {label}: {url}")
    try:
        resp = pg.goto(url, wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(3500)
        if resp is not None and resp.status in (403, 429):
            check_block(f"HTTP {resp.status} too many requests" if resp.status == 429 else "", site_of(run.p), run.log)
            if resp.status == 403:
                # some CDNs send 403 with the real page (Reed, 2026-12-10): blocked only if the page is a block page
                n_links = pg.locator("a[href]").count()
                title = (pg.title() or "").lower()
                if n_links < 20 or re.search(r"blocked|access denied|just a moment|attention required", title):
                    return "HTTP 403 (blocked)"
    except SiteBlocked as e:
        return f"blocked: {e}"
    except Exception as e:
        return "page error: " + str(e).splitlines()[0][:100]
    try:
        check_block(pg.locator("body").inner_text(timeout=5000)[:2000], site_of(run.p), run.log)
    except SiteBlocked as e:
        return f"blocked: {e}"
    except Exception:
        pass
    return bot_check(pg)


def slug(q: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", q.lower()).strip("-")


def search_url(p: dict, q: str) -> str:
    from urllib.parse import quote_plus
    return p["search"].format(q=quote_plus(q), slug=slug(q))
