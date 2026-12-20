"""Shared helpers for the Workday ATS project: paths, DB, password rules, credentials, URL parsing, IMAP."""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import secrets
import sqlite3
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent      # ATS\  (config, CV, data, shared: common to every ATS)
WORKDAY = ROOT / "Workday"                          # ATS\Workday\  (Workday scripts, logs, archive, saved pages)
DATA = ROOT / "data"
CONFIG = ROOT / "config"
ARCHIVE = WORKDAY / "archive"
LOGS = WORKDAY / "logs"
DB_PATH = DATA / "ats_workday.db"
CREDS_PATH = DATA / "ats_credentials.json"
EMAIL_CONFIG = ROOT / "email_config729.json"
HTML_GLOB = "Workday-Search*.html"
DOWNLOAD_DIR = WORKDAY / "downloaded"        # Brave's download folder (SingleFile saves here)


def saved_pages() -> list:
    """Saved search-result pages waiting for import: project root and the 'downloaded' folder."""
    files = list(ROOT.glob(HTML_GLOB)) + list(WORKDAY.glob(HTML_GLOB)) + (list(DOWNLOAD_DIR.glob(HTML_GLOB)) if DOWNLOAD_DIR.is_dir() else [])
    return sorted(files, key=lambda f: f.stat().st_mtime)

import sys as _sys
for _s in (_sys.stdout, _sys.stderr):      # file names saved by browsers can hold non-cp1252 characters
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

for _d in (DATA, LOGS, ARCHIVE):
    _d.mkdir(parents=True, exist_ok=True)


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def load_json(name: str):
    return json.loads((CONFIG / name).read_text(encoding="utf8"))


# --------------------------------------------------------------------------- DB
SCHEMA = """
CREATE TABLE IF NOT EXISTS queries_done (query TEXT PRIMARY KEY, generated_at TEXT);
CREATE TABLE IF NOT EXISTS processed_html_files (name TEXT PRIMARY KEY, imported_at TEXT, urls_found INTEGER);
CREATE TABLE IF NOT EXISTS workday_sites (
  api_url TEXT PRIMARY KEY, base_url TEXT, host TEXT, tenant TEXT, site TEXT,
  apply_mode TEXT DEFAULT 'unknown',          -- unknown | guest | account | captcha | blocked
  first_seen TEXT, expanded_at TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS workday_jobs (
  job_url TEXT PRIMARY KEY, api_url TEXT, title TEXT, location TEXT, source TEXT,
  status TEXT DEFAULT 'pending',              -- pending | applied | needs_review | skipped | failed
  status_at TEXT, notes TEXT);
"""


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def set_job_status(con, job_url, status, note=""):
    con.execute("UPDATE workday_jobs SET status=?, status_at=?, notes=? WHERE job_url=?",
                (status, now(), note[:500], job_url))
    con.commit()


def set_site_mode(con, api_url, mode, note=""):
    con.execute("UPDATE workday_sites SET apply_mode=?, notes=? WHERE api_url=?", (mode, note[:500], api_url))
    con.commit()


# ------------------------------------------------------------------ URL parsing
_WD_JOBS = re.compile(
    r"https?://([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com/((?:[a-z]{2}-[A-Za-z]{2}/)?)([A-Za-z0-9_\-]+)(/job/[^\s\"'<>&?#]+)?",
    re.I)
_WD_SITE = re.compile(
    r"https?://(wd\d+)\.myworkdaysite\.com/((?:[a-z]{2}-[A-Za-z]{2}/)?)recruiting/([A-Za-z0-9_\-]+)/([A-Za-z0-9_\-]+)(/job/[^\s\"'<>&?#]+)?",
    re.I)
_LOCALE = re.compile(r"^[a-z]{2}-[A-Za-z]{2}$")


def _title_from_path(job_path: str | None) -> str:
    if not job_path:
        return ""
    slug = job_path.rstrip("/").split("/")[-1]
    slug = re.sub(r"/apply.*$", "", slug)
    slug = slug.rsplit("_", 1)[0] if "_" in slug else slug
    return urllib.parse.unquote(slug).replace("-", " ").strip()


def _clean_job_path(job_path: str | None) -> str | None:
    if not job_path:
        return None
    job_path = re.split(r"/apply", job_path)[0].rstrip("/")
    return job_path or None


_HOST_BC = re.compile(r"https?://(?:([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com|(wd\d+)\.myworkdaysite\.com)\s*$", re.I)


def parse_breadcrumbs(raw_html: str) -> list[dict]:
    """Google hides result links behind /goto?url=... but shows the destination as a breadcrumb:
    <cite>https://jci.wd5.myworkdayjobs.com › JCI › job › Progra...</cite>.
    That is enough to identify a Workday site (host + site name); jobs are then listed through the API."""
    out = {}
    for m in re.finditer(r"<cite[^>]*>(.*?)</cite>", raw_html, re.S | re.I):
        s = re.sub(r"<[^>]+>", " ", html.unescape(m.group(1)))
        if "myworkday" not in s.lower():
            continue
        parts = [re.sub(r"\s+", " ", p).strip() for p in s.split("›")]
        hm = _HOST_BC.match(parts[0])
        if not hm:
            continue
        # drop empty / truncated ("Progra...") segments and locales
        segs = [p for p in parts[1:] if p and not p.endswith(("...", "…")) and not _LOCALE.match(p)]
        if hm.group(3):                                    # myworkdaysite: host > recruiting > tenant > site
            if len(segs) < 3 or segs[0].lower() != "recruiting":
                continue
            server, tenant, site = hm.group(3).lower(), segs[1], segs[2]
            host = f"{server}.myworkdaysite.com"
            base = f"https://{host}/en-US/recruiting/{tenant}/{site}"
        else:
            tenant, server = hm.group(1).lower(), hm.group(2).lower()
            # first segment must be the site name; if the breadcrumb starts with job/details the site is unknown
            if not segs or segs[0].lower() in ("job", "jobs", "details", "apply"):
                continue
            site = segs[0].replace(" ", "")
            host = f"{tenant}.{server}.myworkdayjobs.com"
            base = f"https://{host}/en-US/{site}"
        api = f"https://{host}/wday/cxs/{tenant.lower()}/{site}/jobs"
        out[api] = {"host": host, "tenant": tenant.lower(), "site": site, "base_url": base, "api_url": api,
                    "job_url": None, "title": ""}
    return list(out.values())


def parse_workday_urls(text: str) -> list[dict]:
    """Find Workday site/job URLs in arbitrary text (e.g. a saved Google result page)."""
    crumbs = parse_breadcrumbs(text)
    text = urllib.parse.unquote(html.unescape(text))
    found: dict[str, dict] = {r["api_url"]: r for r in crumbs}
    for m in _WD_JOBS.finditer(text):
        tenant, server, locale, site, job_path = m.groups()
        if _LOCALE.match(site):          # locale-only URL such as /en-US/ with no site
            continue
        host = f"{tenant}.{server}.myworkdayjobs.com".lower()
        base = f"https://{host}/en-US/{site}"            # always English (a zh-TW link broke a whole form)
        api = f"https://{host}/wday/cxs/{tenant.lower()}/{site}/jobs"
        jp = _clean_job_path(job_path)
        rec = {"host": host, "tenant": tenant.lower(), "site": site, "base_url": base, "api_url": api,
               "job_url": base + jp if jp else None, "title": _title_from_path(jp)}
        found[(rec["job_url"] or api)] = rec
    for m in _WD_SITE.finditer(text):
        server, locale, tenant, site, job_path = m.groups()
        host = f"{server}.myworkdaysite.com".lower()
        base = f"https://{host}/{locale or 'en-US/'}recruiting/{tenant}/{site}"
        api = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
        jp = _clean_job_path(job_path)
        rec = {"host": host, "tenant": tenant.lower(), "site": site, "base_url": base, "api_url": api,
               "job_url": base + jp if jp else None, "title": _title_from_path(jp)}
        found[(rec["job_url"] or api)] = rec
    return list(found.values())


# --------------------------------------------------------------- password rules
SPECIALS = "@#$!"
MIN_LEN = 12


def validate_password(pw: str) -> list[str]:
    """Return a list of violated rules (empty list = acceptable for strict Workday-style tenants)."""
    p = []
    if len(pw) < MIN_LEN:
        p.append(f"shorter than {MIN_LEN}")
    if not re.search(r"[A-Z]", pw):
        p.append("no uppercase")
    if not re.search(r"[a-z]", pw):
        p.append("no lowercase")
    if not re.search(r"\d", pw):
        p.append("no digit")
    if not re.search(r"[^A-Za-z0-9]", pw):
        p.append("no special character")
    if any(a.lower() == b.lower() for a, b in zip(pw, pw[1:])):
        p.append("adjacent repeated character (e.g. 11 / aa)")
    for a, b, c in zip(pw, pw[1:], pw[2:]):
        if a.isalnum() and b.isalnum() and c.isalnum() and a.isdigit() == b.isdigit() == c.isdigit():
            d1, d2 = ord(b.lower()) - ord(a.lower()), ord(c.lower()) - ord(b.lower())
            if d1 == d2 and abs(d1) == 1:
                p.append(f"sequential run '{a}{b}{c}'")
                break
    low = pw.lower()
    for L in range(2, len(low) // 2 + 1):
        seen = set()
        for i in range(len(low) - L + 1):
            s = low[i:i + L]
            if s in seen:
                p.append(f"repeated sequence '{s}'")
                break
            seen.add(s)
        else:
            continue
        break
    return p


def generate_password(prefix: str = "San") -> str:
    """Memorable-but-not-random pattern: Prefix + 3 spread digits + 2 specials + 5 shuffled vowels.
    Example shape: San246@#aeiou  (every candidate is checked by validate_password)."""
    rng = secrets.SystemRandom()
    while True:
        digits = "".join(str(d) for d in rng.sample(range(10), 3))
        specials = "".join(rng.sample(SPECIALS, 2))
        vowels = "".join(rng.sample("aeiou", 5))
        pw = f"{prefix.capitalize()[:3]}{digits}{specials}{vowels}"
        if not validate_password(pw):
            return pw


# -------------------------------------------------------------------- credentials
def _read_creds() -> dict:
    if CREDS_PATH.exists():
        return json.loads(CREDS_PATH.read_text(encoding="utf8"))
    return {}


def _write_creds(d: dict):
    CREDS_PATH.write_text(json.dumps(d, indent=2), encoding="utf8")


def get_identity(email: str, first_name: str = "San", override_password: str | None = None) -> dict:
    """One user id + one password reused on every ATS site. Created once, then persisted."""
    d = _read_creds()
    if override_password:
        bad = validate_password(override_password)
        if bad:
            raise ValueError("Password rejected: " + "; ".join(bad))
        d["password"] = override_password
    if "password" not in d:
        d["password"] = generate_password(first_name)
        d["created"] = now()
    d["user_id"] = email
    d.setdefault("sites", [])
    d["rules"] = (f"min {MIN_LEN} chars; upper+lower+digit+special; no adjacent repeats; "
                  "no sequential runs (123/abc); no repeated sequences")
    _write_creds(d)
    return {"user_id": d["user_id"], "password": d["password"]}


def site_password(host: str) -> str | None:
    """Per-site password when a site needed a longer one than the shared password (e.g. Red Hat: 14+)."""
    d = _read_creds()
    return (d.get("site_passwords") or {}).get(host.lower())


def set_site_password(host: str, password: str):
    d = _read_creds()
    d.setdefault("site_passwords", {})[host.lower()] = password
    _write_creds(d)


def extend_password(pw: str, min_len: int) -> str:
    """Shared password padded to min_len, still passing the strict rules (no repeats / sequences)."""
    pad, i = "Kq#Zt9Wv@Hm", 0
    out = pw
    while len(out) < min_len and i < len(pad):
        cand = out + pad[i]
        out = cand if not validate_password(cand) or len(cand) < MIN_LEN else out
        i += 1
    return out if len(out) >= min_len else pw + pad[: min_len - len(pw)]


def site_status(host: str, site: str) -> str | None:
    """Registration status saved for this employer site, or None if we never registered there."""
    for s in _read_creds().get("sites", []):
        if s["host"] == host and s["site"].lower() == site.lower():
            return s["status"]
    return None


def record_site(host: str, tenant: str, site: str, status: str, note: str = "", auth_method: str = "email_password"):
    """Save registration / sign-in details for one ATS site (same user id + password for all).
    auth_method: 'email_password' (preferred: works from any browser/PC) or 'social_only' when the site
    offers only Google/Apple/LinkedIn sign-in (we do not use those; the site is skipped)."""
    d = _read_creds()
    entry = {"host": host, "tenant": tenant, "site": site, "auth_method": auth_method,
             "user_id": d.get("user_id"), "password": d.get("password") if auth_method == "email_password" else None,
             "login_url": f"https://{host}/en-US/{site}/login" if "myworkdayjobs" in host else None,
             "status": status, "note": note, "updated": now()}
    d["sites"] = [s for s in d.get("sites", []) if not (s["host"] == host and s["site"] == site)] + [entry]
    _write_creds(d)


# ------------------------------------------------------------------ ntfy notifications
def notify(title: str, message: str, tags: str = "", priority: str = "default") -> bool:
    """Push a notification via ntfy (settings.json: ntfy_server, ntfy_topic). Never raises: a failed
    notification must not stop an application run. Returns True when sent."""
    import urllib.request
    try:
        s = load_json("settings.json")
    except Exception:
        return False
    topic = (s.get("ntfy_topic") or "").strip()
    if not topic:
        print("   (ntfy: no ntfy_topic in config\\settings.json - notification skipped)")
        return False
    url = f"{(s.get('ntfy_server') or 'https://ntfy.sh').rstrip('/')}/{topic}"
    # HTTP headers must be latin-1; keep the title ASCII and put everything else in the UTF-8 body
    title = (s.get("ntfy_title_prefix") or "") + title   # e.g. "[MacBook] " to tell the PCs apart
    headers = {"Title": title.encode("ascii", "replace").decode(), "Priority": priority}
    if tags:
        headers["Tags"] = tags
    if s.get("ntfy_token"):
        headers["Authorization"] = f"Bearer {s['ntfy_token']}"
    def _post(t=None, b=None):
        h = dict(headers)
        if t:
            h["Title"] = ((s.get("ntfy_title_prefix") or "") + t).encode("ascii", "replace").decode()
        req = urllib.request.Request(url, data=(b or message).encode("utf-8"), headers=h, method="POST")
        with urllib.request.urlopen(req, timeout=15) as r:
            return 200 <= r.status < 300
    try:   # shared gate (user 2026-12-11): conclusions only, one ntfy per 30 min across all scripts, rest -> email
        import sys as _s
        if "/Volumes/Seagate/Claudes/shared" not in _s.path:
            _s.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import gate_send
        return gate_send(title, message, _post)
    except ImportError:
        pass
    try:
        return _post()
    except Exception as e:
        print(f"   (ntfy send failed: {type(e).__name__}: {e})")
        # ntfy.sh refuses messages once its free per-IP allowance is used up (HTTP 429):
        # fall back to an email to yourself so start / progress / finish / crash are never lost
        important = priority != "low" or re.search(r"progress|started|finished", title, re.I)
        if s.get("notify_email_fallback", True) and important:
            return email_self(f"[ATS] {title}", message)
        return False


def email_self(subject: str, body: str) -> bool:
    """Send a short notification email from the Gmail account to itself (app password, SMTP over SSL)."""
    import smtplib
    from email.message import EmailMessage
    try:
        addr, pw = email_credentials()
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = addr, addr, subject
        msg.set_content(body)
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as smtp:
            smtp.login(addr, pw)
            smtp.send_message(msg)
        print("   (notification sent by email instead)")
        return True
    except Exception as e:
        print(f"   (email fallback failed too: {type(e).__name__}: {e})")
        return False


# --------------------------------------------------------------- stuck employers
STUCK_PATH = DATA / "stuck_employers.json"


def _read_stuck() -> dict:
    if STUCK_PATH.exists():
        return json.loads(STUCK_PATH.read_text(encoding="utf8"))
    return {"_note": "Employers where an application was abandoned (stuck / needs review / failed). "
                     "An employer is parked (skipped) after park_after incidents; unpark with "
                     "apply_workday_jobs.py --unpark <tenant>.", "employers": {}}


def record_stuck(con, site_row, job_url: str, title: str, kind: str, reason: str, step: str,
                 screenshots: str, park_after: int = 2) -> bool:
    """Log an abandoned application against its employer. Returns True if the employer is now parked."""
    d = _read_stuck()
    key = f"{site_row['host']}/{site_row['site']}"
    e = d["employers"].setdefault(key, {"tenant": site_row["tenant"], "host": site_row["host"],
                                        "site": site_row["site"], "first_seen": now(), "count": 0,
                                        "parked": False, "incidents": []})
    e["count"] += 1
    e["last_seen"], e["last_reason"], e["last_step"] = now(), reason[:300], step
    e["incidents"] = (e["incidents"] + [{"at": now(), "kind": kind, "step": step, "job": job_url,
                                          "title": title, "reason": reason[:300], "screenshots": screenshots}])[-10:]
    if e["count"] >= park_after and not e["parked"]:
        e["parked"] = True
        set_site_mode(con, site_row["api_url"], "parked", f"parked after {e['count']} stuck applications: {reason[:200]}")
    STUCK_PATH.write_text(json.dumps(d, indent=2), encoding="utf8")
    return e["parked"]


def unpark(con, tenant: str) -> int:
    d = _read_stuck()
    n = 0
    for key, e in d["employers"].items():
        if e["tenant"] == tenant.lower() and e["parked"]:
            e["parked"], e["count"] = False, 0
            con.execute("UPDATE workday_sites SET apply_mode='unknown' WHERE host=? AND site=?", (e["host"], e["site"]))
            n += 1
    con.commit()
    STUCK_PATH.write_text(json.dumps(d, indent=2), encoding="utf8")
    return n


# ------------------------------------------------------------------------ email
def email_credentials() -> tuple[str, str]:
    cfg = json.loads(EMAIL_CONFIG.read_text(encoding="utf8"))
    addr, pw = next(iter(cfg["profiles"].items()))
    return addr, pw


def _body_text(msg) -> str:
    out = []
    for part in msg.walk():
        if part.get_content_type() in ("text/plain", "text/html"):
            try:
                out.append(part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "ignore"))
            except Exception:
                pass
    return html.unescape("\n".join(out))


def find_verification_link(since_ts: float, timeout: int = 240, poll: int = 20, host: str | None = None,
                           link_pattern: str = r"(verify|activate|confirm)") -> str | None:
    """Poll Gmail (IMAP, app password) for a Workday verification/activation link received after since_ts.
    host: only accept links for this tenant (e.g. intel.wd1.myworkdayjobs.com). Senders vary
    (tenant@myworkday.com, tenant@otp.workday.com), so the link host is the reliable filter."""
    import email as em
    import imaplib
    from email.utils import parsedate_to_datetime
    addr, pw = email_credentials()
    end = time.time() + timeout
    m = None                      # human pace: ONE Gmail login per wait, inbox re-checked every `poll` s
    while time.time() < end:
        try:
            if m is None:
                m = imaplib.IMAP4_SSL("imap.gmail.com")
                m.login(addr, pw)
            m.select("INBOX")
            _, data = m.search(None, "ALL")
            for i in data[0].split()[-20:][::-1]:
                _, raw = m.fetch(i, "(RFC822)")
                msg = em.message_from_bytes(raw[0][1])
                try:
                    if parsedate_to_datetime(msg["Date"]).timestamp() < since_ts - 60:
                        continue
                except Exception:
                    continue
                body = _body_text(msg)
                if "workday" not in (msg["From"] or "").lower() and "workday" not in body.lower():
                    continue
                for link in re.findall(r"https://[^\s\"<>]+", body):
                    if host and host.lower() not in link.lower():
                        continue
                    if re.search(link_pattern, link, re.I):
                        m.logout()
                        return link.rstrip(").,")
        except Exception as e:  # network/auth hiccup: reconnect on the next check
            print("  imap:", type(e).__name__)
            try:
                m.logout()
            except Exception:
                pass
            m = None
        time.sleep(poll)
    if m is not None:
        try:
            m.logout()
        except Exception:
            pass
    return None
