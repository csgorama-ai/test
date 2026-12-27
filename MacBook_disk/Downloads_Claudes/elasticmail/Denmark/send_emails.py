#!/usr/bin/env python3
"""
Send India GCC outreach to Denmark employers (international-style campaign).

Same flow as employers_international / US-UK / Gulf: Elastic Email verify-then-send,
shared do_not_email blocklist, GCC template with {{company_name}} / {{hq_country}}.

Source: /Users/sandeepjain/Downloads/Claudes/elasticmail/europe_company_scrape/Denmark/data/companies_denmark.db (companies + emails).
"""

import sys
if sys.platform == "win32":
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        h_stdin = kernel32.GetStdHandle(-10)
        if h_stdin and h_stdin != -1:
            mode = ctypes.c_ulong()
            if kernel32.GetConsoleMode(h_stdin, ctypes.byref(mode)):
                new_mode = (mode.value & ~0x0040) | 0x0080
                kernel32.SetConsoleMode(h_stdin, new_mode)
    except Exception:
        pass

import argparse
import json
import os
import random
import re
import smtplib
import sqlite3
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import requests

from console_refresh import RollingConsole
from cycle_logger import CycleLogWriter, start_cycle_log, DEFAULT_MAX_LINES
from email_quality import classify_email
from elastic_verify import (
    DEFAULT_VERIFY_CHUNK,
    VerifyQuotaError,
    is_sendable_verify_result,
    verify_emails_bulk,
)

import sys as _sys
_ELASTICMAIL_ROOT = Path(__file__).resolve().parents[1]
if str(_ELASTICMAIL_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_ELASTICMAIL_ROOT))
from do_not_email import load_do_not_email_set, import_emails_from_file, DEFAULT_IMPORT_FILE, is_company_blocked, is_non_company
from sync_elastic_bounces import run_bounce_sync

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = PROJECT_DIR / "mail_config.json"
ELASTIC_API_URL = "https://api.elasticemail.com/v4/emails/transactional"
TRACKING_DB = PROJECT_DIR / "denmark_gcc_sent.db"
JOBS_ROOT_DEFAULT = Path("/Users/sandeepjain/Downloads/Claudes/Jobs")

CONSOLE_MAX_LINES = 100
CYCLE_LOG_KEEP = 10
CYCLE_LOG_MAX_LINES = DEFAULT_MAX_LINES
# 0 / None = send all pending across every discovered country DB.
DEFAULT_CYCLE_LIMIT = 0
# Cap how many addresses we send per company in one campaign pool.
DEFAULT_MAX_EMAILS_PER_COMPANY = 5

DEFAULT_RATE_LIMITS = {
    "between_emails_seconds": [2, 3],
    "milestones": [{"every": 100, "pause_seconds": [15, 25]}],
}

# Folder names always excluded (US/UK handled elsewhere).
DEFAULT_EXCLUDE_FOLDERS = (
    "GovData_US_H1B",
    "GovData_UK_Sponsors",
)

# Regional / local markets excluded from this international pack.
DEFAULT_EXCLUDE_KEYWORDS = (
    "indonesia", "nepal", "pakistan", "bangladesh",
    "sri_lanka", "srilanka", "sri-lanka", "india",
)

# Map GovData folder fragment -> HQ country label for template.
HQ_COUNTRY_MAP = {
    "australia": "Australia",
    "austria": "Austria",
    "belgium": "Belgium",
    "canada": "Canada",
    "czechia": "Czechia",
    "finland": "Finland",
    "france": "France",
    "germany": "Germany",
    "ireland": "Ireland",
    "italy": "Italy",
    "netherlands": "Netherlands",
    "newzealand": "New Zealand",
    "norway": "Norway",
    "poland": "Poland",
    "denmark": "Denmark",
    "portugal": "Portugal",
    "romania": "Romania",
    "singapore": "Singapore",
    "spain": "Spain",
    "sweden": "Sweden",
    "switzerland": "Switzerland",
    "gulf": "Gulf",
    "uae": "UAE",
    "dubai": "UAE",
    "saudi": "Saudi Arabia",
    "poland": "Poland",
    "denmark": "Denmark",
}

GENERIC_ROLE_KEYWORDS = ()  # unused: mailbox type not filtered; Elastic verify is the gate


def load_config(config_path=None):
    path = Path(config_path or os.environ.get("MAIL_CONFIG_FILE") or DEFAULT_CONFIG)
    if not path.exists():
        raise FileNotFoundError(
            f"mail_config.json not found: {path}. "
            "Copy mail_config.example.json to mail_config.json and add your keys."
        )
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f), path


def resolve_tracking_db(cfg):
    raw = ((cfg.get("tracking") or {}).get("path") or "").strip()
    return Path(raw) if raw else TRACKING_DB


def hq_country_from_label(label: str) -> str:
    low = re.sub(r"[^a-z]", "", (label or "").lower())
    for key, value in HQ_COUNTRY_MAP.items():
        if key in low:
            return value
    return label or "your country"


def discover_govdata_sources(cfg):
    """
    Auto-discover Jobs/GovData_*/data/*.db excluding US, UK, and regional markets.
    Explicit database.sources in config (if any) are used instead of discovery.
    """
    db_cfg = cfg.get("database") or {}
    explicit = db_cfg.get("sources") or []
    if explicit and not db_cfg.get("auto_discover", True):
        return explicit

    if explicit and db_cfg.get("auto_discover") is False:
        return explicit

    # Prefer auto-discovery; merge explicit only if auto_discover false.
    if explicit and db_cfg.get("use_explicit_only"):
        return explicit

    root = Path((db_cfg.get("govdata_root") or str(JOBS_ROOT_DEFAULT)).strip())
    exclude_folders = {
        x.strip() for x in (db_cfg.get("exclude_folders") or DEFAULT_EXCLUDE_FOLDERS) if x
    }
    exclude_keywords = tuple(
        (x or "").strip().lower()
        for x in (db_cfg.get("exclude_name_keywords") or DEFAULT_EXCLUDE_KEYWORDS)
        if (x or "").strip()
    )

    sources = []
    if not root.exists():
        print(f"[Warn] GovData root not found: {root}")
        return sources

    for folder in sorted(root.glob("GovData_*")):
        if not folder.is_dir():
            continue
        name = folder.name
        if name in exclude_folders:
            continue
        low = name.lower()
        if any(k in low for k in exclude_keywords):
            continue
        data_dir = folder / "data"
        if not data_dir.is_dir():
            continue
        dbs = sorted(data_dir.glob("*.db"))
        if not dbs:
            continue
        # Prefer the main *employers*.db / *sponsors*.db if multiple.
        preferred = [p for p in dbs if "employer" in p.name.lower() or "sponsor" in p.name.lower()]
        db_path = preferred[0] if preferred else dbs[0]
        country = name.replace("GovData_", "").replace("_Sponsors", "").replace("_WorkPermits", "")
        country = country.replace("_LMIA", "").replace("_IND", "").replace("_DETE", "").replace("_MOM", "")
        country = country.replace("_", " ").strip()
        sources.append({
            "label": country,
            "path": str(db_path),
            "hq_country": hq_country_from_label(country),
        })

    # Optional extra explicit sources appended
    if explicit and db_cfg.get("auto_discover", True):
        seen = {s["path"] for s in sources}
        for src in explicit:
            path = (src.get("path") or "").strip()
            if path and path not in seen:
                sources.append(src)

    return sources


def init_tracking_db(conn):
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS email_sent (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE,
            company_name TEXT,
            from_profile TEXT,
            subject TEXT,
            status TEXT,
            error_message TEXT,
            sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            message_id TEXT,
            entity_key TEXT,
            source_db TEXT,
            hq_country TEXT
        )
    """)
    cols = {r[1] for r in cursor.execute("PRAGMA table_info(email_sent)")}
    for col, ddl in (
        ("entity_key", "ALTER TABLE email_sent ADD COLUMN entity_key TEXT"),
        ("source_db", "ALTER TABLE email_sent ADD COLUMN source_db TEXT"),
        ("hq_country", "ALTER TABLE email_sent ADD COLUMN hq_country TEXT"),
    ):
        if col not in cols:
            cursor.execute(ddl)
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_intl_email_sent_entity ON email_sent(entity_key)"
    )
    conn.commit()


def clean_email(raw_email):
    """Normalize and drop only hard-invalid/blocked addresses.

    Role/generic mailboxes (info@, sales@, etc.) are kept — Elastic Email
    verification decides whether they are sendable.
    """
    if is_company_blocked(raw_email):
        return ""
    quality = classify_email(raw_email)
    if quality["status"] in {"invalid", "blocked"}:
        return ""
    return quality["email"] or ""


def _table_exists(conn, table):
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone())


def _load_already_sent_from_source(conn):
    """Also respect per-country email_sent tables (e.g. Netherlands prior sends)."""
    sent = set()
    if not _table_exists(conn, "email_sent"):
        return sent
    try:
        for row in conn.execute(
            "SELECT LOWER(TRIM(email)) FROM email_sent "
            "WHERE status IN ('sent', 'invalid') AND email IS NOT NULL"
        ):
            if row[0]:
                sent.add(row[0])
    except sqlite3.Error:
        pass
    return sent



def company_key_from_entity_key(entity_key: str):
    """Map tracking entity_key → same company_key used while loading candidates.

    Examples:
      Czechia:crm:12:345  → crm:12
      Czechia:ce:9        → ce:9
    """
    if not entity_key:
        return None
    parts = str(entity_key).split(":")
    if len(parts) < 3:
        return None
    kind = parts[1]
    if kind == "crm" and len(parts) >= 3:
        return f"crm:{parts[2]}"
    if kind == "ce" and len(parts) >= 3:
        return f"ce:{parts[2]}"
    if kind == "ce-name":
        return f"ce-name:{':'.join(parts[2:]).strip().lower()}"
    return None


def _load_sent_counts_per_company(track_conn) -> dict:
    """How many emails already sent per company (status=sent only)."""
    counts: dict[str, int] = {}
    try:
        rows = track_conn.execute(
            "SELECT entity_key, company_name FROM email_sent "
            "WHERE status = 'sent' AND email IS NOT NULL"
        )
    except sqlite3.Error:
        return counts
    for ek, name in rows:
        key = company_key_from_entity_key(ek)
        if not key:
            key = f"name:{(name or '').strip().lower()}" if (name or "").strip() else None
        if not key:
            continue
        counts[key] = counts.get(key, 0) + 1
    return counts


# 2-letter TLDs used generically (same set as Jobs/multi_search.py _GENERIC_CC)
_GENERIC_CC = {"eu", "io", "co", "ai", "me", "tv", "cc"}


def _is_local_contact(email, website, local_tlds, allow_generic=False):
    """True if email or company website is on one of the country's own TLDs.

    allow_generic (startup-list sources): also accept generic domains (.com, .io,
    .ai ...) as long as neither the email nor the website is another country's ccTLD.
    """
    if not local_tlds:
        return True
    tlds = tuple(t.lower() for t in local_tlds)
    email_domain = (email or "").rpartition("@")[2].lower()
    host = (website or "").lower().split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0]
    if email_domain.endswith(tlds) or (bool(host) and host.endswith(tlds)):
        return True
    if not allow_generic:
        return False
    for d in (email_domain, host):
        last = d.rsplit(".", 1)[-1] if d else ""
        if len(last) == 2 and last not in _GENERIC_CC:
            return False
    return True


# Scraped "emails" that are really file names (logo@2x.webp)
_FILE_EXT_TLDS = {"png", "jpg", "jpeg", "gif", "webp", "svg", "avif", "bmp", "ico", "css", "js", "pdf"}


_ANCHOR_NAMES = {"visit website", "website", "learn more", "read more", "click here", "here", "more", "link", "visit"}


def _display_company_name(name, website=""):
    """Readable company name for the subject.

    'https://www.browserstack.com/' -> 'browserstack.com'; link text such as
    'Visit Website' or 'the sale of Acme' (lower-case phrase) -> website domain;
    'Rothoblaas – materials for timber' -> 'Rothoblaas'.
    """
    n = (name or "").replace("(opens in a new window)", "").replace("\u2197", "").strip()
    if n.lower().startswith(("http://", "https://", "www.")):
        n = n.split("://", 1)[-1]
        n = n[4:] if n.lower().startswith("www.") else n
        n = n.split("/", 1)[0]
    n = re.split(r"\s[\u2013\u2014|-]\s", n)[0].strip()
    host = (website or "").lower().split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0]
    host = host[4:] if host.startswith("www.") else host
    if host and (not n or n.lower() in _ANCHOR_NAMES or (n[:1].islower() and " " in n)):
        n = host
    return n or "your organization"


def _load_candidates_from_db(
    conn,
    label,
    hq_country,
    run_limit,
    already_sent,
    seen,
    max_emails_per_company=DEFAULT_MAX_EMAILS_PER_COMPANY,
    prior_company_counts=None,
    local_tlds=None,
    startup_lists_only=False,
):
    """Load send candidates; at most max_emails_per_company per company (default 5).

    prior_company_counts: already-sent totals from tracking DB so a mid-campaign
    restart still respects the per-company cap.
    """
    out = []
    per_company = dict(prior_company_counts or {})

    def add_row(email_raw, company_name, website, entity_suffix, company_key=None):
        if len(out) >= run_limit:
            return False
        email = clean_email(email_raw)
        if email and email.rsplit(".", 1)[-1] in _FILE_EXT_TLDS:
            email = ""
        if not email or email in already_sent or email in seen:
            return True
        if is_non_company(email, company_name, website):
            return True
        if not _is_local_contact(email, website, local_tlds, allow_generic=startup_lists_only):
            return True
        if company_key is not None and max_emails_per_company > 0:
            if per_company.get(company_key, 0) >= max_emails_per_company:
                return True
        entity_key = f"{label}:{entity_suffix}"
        seen.add(email)
        out.append({
            "email": email,
            "company_name": _display_company_name(company_name, website),
            "website": website or "",
            "entity_key": entity_key,
            "source_db": label,
            "hq_country": hq_country,
        })
        if company_key is not None:
            per_company[company_key] = per_company.get(company_key, 0) + 1
        return len(out) < run_limit

    # 0) CRM companies + emails (Gulf / Naukri-style DBs)
    # startup_lists_only: only companies found on startup list pages (run_startup_lists.py)
    startup_filter = "AND c.source_query LIKE '%| list: %'" if startup_lists_only else ""
    # startup-list companies always go first (when older data is included manually)
    startup_order = ""
    if _table_exists(conn, "companies") and "source_query" in {
        r[1] for r in conn.execute("PRAGMA table_info(companies)")
    }:
        startup_order = "(c.source_query LIKE '%| list: %') DESC, "
    if _table_exists(conn, "companies") and _table_exists(conn, "emails"):
        try:
            rows = conn.execute(
                f"""
                SELECT c.id AS company_id, c.name AS company_name, c.website AS website,
                       e.id AS email_row_id, e.email AS email
                FROM companies c
                JOIN emails e ON e.company_id = c.id
                WHERE e.email IS NOT NULL AND TRIM(e.email) != ''
                  AND lower(trim(e.email)) != 'none_found'
                  {startup_filter}
                ORDER BY {startup_order}c.id ASC, e.id ASC
                """
            )
            for r in rows:
                suffix = f"crm:{r['company_id']}:{r['email_row_id']}"
                company_key = f"crm:{r['company_id']}"
                if not add_row(
                    r["email"], r["company_name"], r["website"], suffix, company_key
                ):
                    return out
        except sqlite3.Error:
            pass
    if startup_lists_only:
        return out

    # 1) company_emails (preferred enriched contacts)
    if _table_exists(conn, "company_emails"):
        try:
            rows = conn.execute(
                """
                SELECT id, company_id, company_name, website, email
                FROM company_emails
                WHERE email IS NOT NULL AND TRIM(email) != ''
                ORDER BY id ASC
                """
            )
            for r in rows:
                if r["company_id"] is not None:
                    company_key = f"ce:{r['company_id']}"
                else:
                    company_key = f"ce-name:{(r['company_name'] or '').strip().lower()}"
                if not add_row(
                    r["email"],
                    r["company_name"],
                    r["website"],
                    f"ce:{r['id']}",
                    company_key,
                ):
                    return out
        except sqlite3.Error:
            pass

    # 2) Any *sponsors / *employers table with an email column
    tables = [
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
    ]
    for table in tables:
        if table in {"company_emails", "email_sent", "sqlite_sequence"}:
            continue
        if not any(x in table.lower() for x in ("sponsor", "employer", "compan")):
            continue
        cols = {c[1].lower(): c[1] for c in conn.execute(f'PRAGMA table_info("{table}")')}
        if "email" not in cols:
            continue
        email_col = cols["email"]
        company_col = (
            cols.get("company_name")
            or cols.get("employer_name")
            or cols.get("organisation_name")
            or cols.get("name")
        )
        website_col = cols.get("website")
        id_col = cols.get("id")
        if not company_col:
            continue
        select_id = id_col or "NULL"
        select_web = website_col or "''"
        sql = (
            f'SELECT {select_id} AS rid, {email_col} AS email, '
            f'{company_col} AS company_name, {select_web} AS website '
            f'FROM "{table}" '
            f"WHERE {email_col} IS NOT NULL AND TRIM({email_col}) != ''"
        )
        try:
            rows = conn.execute(sql)
        except sqlite3.Error:
            continue
        for r in rows:
            suffix = f"{table}:{r['rid']}" if r["rid"] is not None else f"{table}:{r['email']}"
            company_key = f"{table}:{(r['company_name'] or '').strip().lower()}"
            if not add_row(
                r["email"], r["company_name"], r["website"], suffix, company_key
            ):
                return out
    return out


def get_international_candidates(
    sources, tracking_db, run_limit=None, blocked_emails=None,
    max_emails_per_company=DEFAULT_MAX_EMAILS_PER_COMPANY,
):
    """
    Load unsent candidates from every source DB.
    run_limit=None or <=0 means no cap (all databases fully included).
    """
    blocked = blocked_emails if blocked_emails is not None else set()
    track = sqlite3.connect(str(tracking_db))
    init_tracking_db(track)
    already_sent = {
        r[0]
        for r in track.execute(
            "SELECT LOWER(TRIM(email)) FROM email_sent "
            "WHERE status IN ('sent', 'invalid') AND email IS NOT NULL"
        )
    }
    prior_company_counts = _load_sent_counts_per_company(track)
    track.close()
    if max_emails_per_company > 0 and prior_company_counts:
        at_cap = sum(
            1 for n in prior_company_counts.values() if n >= max_emails_per_company
        )
        print(
            f"[Per company] Prior sent applied: {len(prior_company_counts)} companies, "
            f"{at_cap} already at/over cap of {max_emails_per_company}"
        )

    candidates = []
    seen = set()
    unlimited = run_limit is None or int(run_limit) <= 0
    target = None if unlimited else max(1, int(run_limit))
    skipped_do_not = 0

    for src in sources:
        if target is not None and len(candidates) >= target:
            break
        path = Path((src.get("path") or "").strip())
        label = (src.get("label") or path.stem).strip()
        hq_country = (src.get("hq_country") or hq_country_from_label(label)).strip()
        if not path.exists():
            print(f"[Warn] Missing DB: {path}")
            continue
        remaining = 10**9 if target is None else (target - len(candidates))
        conn = sqlite3.connect(str(path))
        conn.row_factory = sqlite3.Row
        try:
            already_sent |= _load_already_sent_from_source(conn)
            blocked_union = already_sent | blocked
            batch = _load_candidates_from_db(
                conn, label, hq_country, remaining, blocked_union, seen,
                max_emails_per_company=max_emails_per_company,
                prior_company_counts=prior_company_counts,
                local_tlds=src.get("local_tlds"),
                startup_lists_only=bool(src.get("startup_lists_only")),
            )
            candidates.extend(batch)
            print(f"[Source] {label} ({hq_country}): +{len(batch)}  [{path.name}]")
        finally:
            conn.close()

    if blocked:
        print(f"[Do-not-email] Active shared blocklist size: {len(blocked)}")
    return candidates


def record_sent_status(tracking_db, email, company_name, from_profile, subject, status,
                       error_message=None, message_id=None, entity_key=None,
                       source_db=None, hq_country=None):
    conn = sqlite3.connect(str(tracking_db))
    init_tracking_db(conn)
    conn.execute("""
        INSERT OR REPLACE INTO email_sent
            (email, company_name, from_profile, subject, status, error_message,
             message_id, entity_key, source_db, hq_country)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (email, company_name, from_profile, subject, status, error_message,
          message_id, entity_key, source_db, hq_country))
    conn.commit()
    conn.close()


def load_template(cfg, project_dir):
    campaign = cfg.get("campaign") or {}
    rel = (campaign.get("template_html") or "templates/email_draft.html").strip()
    path = Path(rel)
    if not path.is_absolute():
        path = project_dir / path
    if not path.exists():
        raise FileNotFoundError(f"Email template not found: {path}")
    return path.read_text(encoding="utf-8")


def load_rate_limits(cfg):
    raw = cfg.get("rate_limits") or {}
    between = raw.get("between_emails_seconds") or DEFAULT_RATE_LIMITS["between_emails_seconds"]
    if isinstance(between, (int, float)):
        between = [int(between), int(between)]
    lo, hi = int(between[0]), int(between[-1])
    if lo > hi:
        lo, hi = hi, lo
    milestones = []
    for item in (raw.get("milestones") or DEFAULT_RATE_LIMITS["milestones"]):
        every = int(item.get("every") or 0)
        if every <= 0:
            continue
        pause = item.get("pause_seconds") or [0, 0]
        if isinstance(pause, (int, float)):
            pause = [int(pause), int(pause)]
        p_lo, p_hi = int(pause[0]), int(pause[-1])
        if p_lo > p_hi:
            p_lo, p_hi = p_hi, p_lo
        milestones.append({"every": every, "pause_seconds": [p_lo, p_hi]})
    milestones.sort(key=lambda m: m["every"])
    return {
        "between_emails_seconds": [max(0, lo), max(0, hi)],
        "milestones": milestones,
    }


def pick_seconds(bounds):
    lo, hi = int(bounds[0]), int(bounds[-1])
    if lo > hi:
        lo, hi = hi, lo
    if hi <= 0:
        return 0
    return random.randint(max(0, lo), hi)


def milestone_pause_after(count_done, milestones):
    if count_done <= 0 or not milestones:
        return None
    matched = [m for m in milestones if count_done % m["every"] == 0]
    if not matched:
        return None
    best = max(matched, key=lambda m: m["every"])
    return best["every"], best["pause_seconds"]


def apply_placeholders(text, company_name="", hq_country=""):
    name = (company_name or "").strip() or "your organization"
    hq = (hq_country or "").strip() or "your country"
    return (
        text.replace("{{company_name}}", name)
        .replace("{Company Name}", name)
        .replace("{Company}", name)
        .replace("{company}", name)
        .replace("{{hq_country}}", hq)
        .replace("{HQ country}", hq)
    )


def send_via_api(api_key, sender_email, sender_name, to_email, subject, html_body,
                 bcc_email=None, reply_to=None):
    headers = {
        "X-ElasticEmail-ApiKey": api_key,
        "Content-Type": "application/json",
    }
    recipients = {"To": [to_email]}
    if bcc_email:
        recipients["BCC"] = [bcc_email]
    content = {
        "Body": [{"ContentType": "HTML", "Content": html_body, "Charset": "utf-8"}],
        "From": f"{sender_name} <{sender_email}>",
        "Subject": subject,
    }
    if reply_to:
        content["ReplyTo"] = reply_to
    resp = requests.post(
        ELASTIC_API_URL,
        headers=headers,
        json={"Recipients": recipients, "Content": content},
        timeout=60,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")
    try:
        data = resp.json()
    except Exception:
        return resp.text or "ok"
    if isinstance(data, dict):
        return (
            data.get("TransactionID")
            or data.get("MessageID")
            or data.get("messageId")
            or str(data)
        )
    return str(data)


def send_via_smtp(smtp_cfg, sender_email, sender_name, to_email, subject, html_body,
                  bcc_email=None, reply_to=None):
    host = smtp_cfg.get("host") or "smtp.elasticemail.com"
    port = int(smtp_cfg.get("port") or 2525)
    login = (smtp_cfg.get("login") or "").strip()
    password = (smtp_cfg.get("password") or "").strip()
    use_tls = bool(smtp_cfg.get("use_tls", True))
    if not login or not password or password.startswith("YOUR_"):
        raise ValueError("Set smtp.login and smtp.password in mail_config.json")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{sender_name} <{sender_email}>"
    msg["To"] = to_email
    if reply_to:
        msg["Reply-To"] = reply_to
    if bcc_email:
        msg["Bcc"] = bcc_email
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    recipients = [to_email]
    if bcc_email:
        recipients.append(bcc_email)

    with smtplib.SMTP(host, port, timeout=60) as server:
        if use_tls:
            server.starttls()
        server.login(login, password)
        server.sendmail(sender_email, recipients, msg.as_string())
    return f"smtp:{to_email}"


def validate_credentials(cfg):
    ee = cfg.get("elasticemail") or {}
    api_key = (os.environ.get("ELASTIC_EMAIL_API_KEY") or ee.get("api_key") or "").strip()
    sender = ee.get("sender") or {}
    sender_email = (sender.get("email") or "").strip()
    sender_name = (sender.get("name") or "Sandeep Jain").strip()
    reply_to = (sender.get("reply_to") or "").strip() or None
    send_method = (cfg.get("send_method") or "api").strip().lower()
    smtp_cfg = cfg.get("smtp") or {}

    if not sender_email or sender_email.endswith("yourverifieddomain.com"):
        raise ValueError("Set elasticemail.sender.email in mail_config.json")
    if send_method == "api":
        if not api_key or api_key.startswith("YOUR_"):
            raise ValueError("Set elasticemail.api_key in mail_config.json")
    elif send_method == "smtp":
        password = (smtp_cfg.get("password") or "").strip()
        login = (smtp_cfg.get("login") or "").strip()
        if not login or not password or password.startswith("YOUR_"):
            raise ValueError("Set smtp.login and smtp.password in mail_config.json")
    else:
        raise ValueError("send_method must be 'api' or 'smtp'")

    return {
        "api_key": api_key,
        "sender_email": sender_email,
        "sender_name": sender_name,
        "reply_to": reply_to,
        "send_method": send_method,
        "smtp": smtp_cfg,
    }


def send_one(transport, to_email, subject, html_body, bcc_email=None):
    if transport["send_method"] == "smtp":
        return send_via_smtp(
            transport["smtp"], transport["sender_email"], transport["sender_name"],
            to_email, subject, html_body, bcc_email=bcc_email,
            reply_to=transport.get("reply_to"),
        )
    return send_via_api(
        transport["api_key"], transport["sender_email"], transport["sender_name"],
        to_email, subject, html_body, bcc_email=bcc_email,
        reply_to=transport.get("reply_to"),
    )


def list_sources(cfg):
    sources = discover_govdata_sources(cfg)
    print("=" * 70)
    print(f"Denmark / international GCC sources ({len(sources)})")
    print("=" * 70)
    for src in sources:
        path = Path(src["path"])
        exists = "OK" if path.exists() else "MISSING"
        print(f"  [{exists}] {src.get('label')} | HQ={src.get('hq_country')} | {path}")
    return sources


def send_international_emails(cfg, dry_run=False, limit=None, test_to=None, no_prompt=False,
                              no_verify=False):
    transport = validate_credentials(cfg)
    tracking_db = resolve_tracking_db(cfg)
    tracking_db.parent.mkdir(parents=True, exist_ok=True)

    campaign = cfg.get("campaign") or {}
    # Elastic results sent besides Valid, e.g. ["Risky"] (accept-all domains, info@/sales@)
    also_send = {str(r).strip() for r in campaign.get("also_send_verify_results") or [] if str(r).strip()}
    subject_template = (campaign.get("subject") or "").strip()
    if not subject_template:
        raise ValueError("Set campaign.subject in mail_config.json")
    monitor_email = (campaign.get("monitor_email") or "").strip() or None
    raw_limit = limit if limit is not None else campaign.get("cycle_limit", DEFAULT_CYCLE_LIMIT)
    try:
        cycle_limit = int(raw_limit)
    except (TypeError, ValueError):
        cycle_limit = 0
    # 0 or negative => send all pending
    unlimited = cycle_limit <= 0
    campaign_label = (campaign.get("label") or "Denmark Employers (GCC)").strip()
    template_html = load_template(cfg, PROJECT_DIR)

    sources = discover_govdata_sources(cfg)
    if not sources:
        raise ValueError("No Denmark / international sources configured.")

    run_bounce_sync()
    try:
        import_stats = import_emails_from_file(DEFAULT_IMPORT_FILE)
        print(
            f"[Do-not-email] Shared table ready: {import_stats['total_in_table']} addresses "
            f"(+{import_stats['inserted']} new from gcc_mailer_emails.txt)"
        )
    except Exception as e:
        print(f"[Do-not-email] Warning: could not refresh import: {e}")
    blocked_emails = load_do_not_email_set()

    try:
        max_emails_per_company = int(
            campaign.get("max_emails_per_company", DEFAULT_MAX_EMAILS_PER_COMPANY)
        )
    except (TypeError, ValueError):
        max_emails_per_company = DEFAULT_MAX_EMAILS_PER_COMPANY
    if max_emails_per_company < 0:
        max_emails_per_company = DEFAULT_MAX_EMAILS_PER_COMPANY

    verify_chunk = int(campaign.get("verify_chunk") or DEFAULT_VERIFY_CHUNK)
    # For unlimited runs, use a large send cap; still verify in chunks of 1000.
    send_cap = 10**9 if unlimited else max(1, cycle_limit)
    pool_limit = None if unlimited else max(cycle_limit * 3, cycle_limit + verify_chunk)

    candidates = get_international_candidates(
        sources,
        tracking_db,
        pool_limit,
        blocked_emails=blocked_emails,
        max_emails_per_company=max_emails_per_company,
    )
    rate_limits = load_rate_limits(cfg)

    print("=" * 70)
    print(f"=== {campaign_label} ===")
    print("=" * 70)
    print(f"[Subject]      : {subject_template}")
    print(f"[Send Method] : {transport['send_method']}")
    print(f"[Sender]      : {transport['sender_name']} <{transport['sender_email']}>")
    print(f"[Tracking DB] : {tracking_db}")
    print(f"[Countries]   : {len(sources)} (auto-discovered; US/UK/regional excluded)")
    if no_verify:
        print("[Mode]        : NO VERIFICATION - send all pre-filtered candidates")
    else:
        print(f"[Mode]        : verify {verify_chunk} then send Valid only")
    if unlimited:
        print("[Scope]       : FULL — all pending across country DBs")
    else:
        print(f"[Scope]       : send up to {cycle_limit}")
    print(f"[Do-not-email]: {len(blocked_emails)} blocked")
    print(f"[Per company] : max {max_emails_per_company} email(s)")
    if also_send:
        print(f"[Verify rule] : also send {', '.join(sorted(also_send))} (besides Valid)")
    print(f"[Candidates]  : {len(candidates)} pooled")
    print("=" * 70)

    if test_to:
        if not candidates:
            print("[Status] No unsent candidates available.")
            return
        sample = candidates[0]
        subject = apply_placeholders(
            subject_template, sample["company_name"], sample["hq_country"]
        )
        body = apply_placeholders(
            template_html, sample["company_name"], sample["hq_country"]
        )
        print(
            f"\n[TEST SEND] {sample['company_name']} ({sample['source_db']}/"
            f"{sample['hq_country']}) -> {test_to}"
        )
        try:
            msg_id = send_one(transport, test_to.strip(), subject, body)
            print(f"  [OK] id={msg_id}")
        except Exception as e:
            print(f"  [X] Failed: {e}")
        return

    if dry_run:
        subject = apply_placeholders(subject_template, "Test Company", "Germany")
        body = apply_placeholders(template_html, "Test Company", "Germany")
        test_email = "sandeepjain200019@gmail.com"
        try:
            msg_id = send_one(transport, test_email, subject, body, bcc_email=monitor_email)
            print(f"[DRY RUN] Sent to {test_email}. id={msg_id}")
        except Exception as e:
            print(f"[DRY RUN] Failed: {e}")
        return

    if not candidates:
        print("[Status] No unsent international employer emails remaining.")
        return

    if transport["send_method"] != "api":
        raise ValueError("Email verification requires send_method 'api'.")

    if not no_prompt:
        print(
            f"\nPress ENTER to verify-then-send "
            f"{'ALL pending' if unlimited else f'up to {cycle_limit}'} "
            f"(chunks of {verify_chunk})..."
        )
        print("Or type 'c' and press Enter to cancel...")
        try:
            if input().strip().lower() == "c":
                print("Cancelled by user.")
                return
        except (EOFError, KeyboardInterrupt):
            pass
    else:
        print(f"\n[{time.strftime('%H:%M:%S')}] Starting verify-then-send international (no prompt)...")

    sent_in_cycle = 0
    failed_in_cycle = 0
    invalid_in_cycle = 0
    send_attempts = 0
    log_path = start_cycle_log(keep=CYCLE_LOG_KEEP)
    cycle_log = CycleLogWriter(log_path, max_lines=CYCLE_LOG_MAX_LINES)

    def rolling_banner():
        return (
            f"{time.strftime('%Y-%m-%d %H:%M:%S')} === Denmark GCC verify+send | "
            f"sent {sent_in_cycle} | failed {failed_in_cycle} | invalid {invalid_in_cycle} ==="
        )

    console = RollingConsole(
        max_lines=CONSOLE_MAX_LINES,
        banner_fn=rolling_banner,
        file_writer=cycle_log,
    )
    try:
        console.writeln(
            f"[Cycle] Verify {verify_chunk} -> send Valid. "
            f"BCC on first send only: {monitor_email or '(none)'}"
        )
        offset = 0
        chunk_num = 0
        while sent_in_cycle < send_cap:
            if offset >= len(candidates):
                more = get_international_candidates(
                    sources,
                    tracking_db,
                    max(verify_chunk * 3, verify_chunk),
                    blocked_emails=blocked_emails,
                    max_emails_per_company=max_emails_per_company,
                )
                if not more:
                    console.writeln("[Status] No more candidates available.")
                    break
                candidates = more
                offset = 0

            chunk = candidates[offset:offset + verify_chunk]
            offset += len(chunk)
            if not chunk:
                break
            chunk_num += 1
            console.writeln(
                f"[{time.strftime('%H:%M:%S')}] [Verify chunk {chunk_num}] "
                f"{len(chunk)} emails..."
            )
            if no_verify:
                verify_map = {c["email"].lower(): "Valid" for c in chunk}
            else:
                try:
                    verify_map = verify_emails_bulk(
                        transport["api_key"],
                        [c["email"] for c in chunk],
                        log_fn=console.writeln,
                    )
                except VerifyQuotaError as e:
                    console.writeln(
                        f"[Stop] Elastic verification blocked ({e}). Nothing marked; "
                        f"upgrade the plan or re-run with --no-verify."
                    )
                    break

            to_send = []
            for candidate in chunk:
                email = candidate["email"]
                result = verify_map.get(email.lower(), "Unknown")
                if is_sendable_verify_result(result) or (result or "").split(" ", 1)[0] in also_send:
                    to_send.append(candidate)
                else:
                    company_name = candidate["company_name"]
                    entity_key = candidate.get("entity_key") or ""
                    source_db = candidate.get("source_db") or ""
                    hq_country = candidate.get("hq_country") or ""
                    console.writeln(
                        f"  SKIP {company_name} | {email} | verify={result}"
                    )
                    record_sent_status(
                        tracking_db, email, company_name, transport["sender_email"],
                        "(not sent - failed verification)", "invalid",
                        f"verify:{result}", None,
                        entity_key=entity_key, source_db=source_db, hq_country=hq_country,
                    )
                    invalid_in_cycle += 1

            console.writeln(
                f"[{time.strftime('%H:%M:%S')}] [Send chunk {chunk_num}] "
                f"{len(to_send)} Valid of {len(chunk)}"
            )
            for candidate in to_send:
                if sent_in_cycle >= send_cap:
                    break
                email = candidate["email"]
                company_name = candidate["company_name"]
                hq_country = candidate.get("hq_country") or ""
                source_db = candidate.get("source_db") or ""
                entity_key = candidate.get("entity_key") or ""
                subject = apply_placeholders(subject_template, company_name, hq_country)
                body = apply_placeholders(template_html, company_name, hq_country)
                send_attempts += 1
                should_bcc = bool(monitor_email and send_attempts == 1)
                bcc_tag = f" + BCC {monitor_email}" if should_bcc else ""
                console.writeln(
                    f"[{time.strftime('%H:%M:%S')}] "
                    f"[{sent_in_cycle + 1}] "
                    f"{company_name} ({source_db}/{hq_country}) -> {email}{bcc_tag}"
                )
                try:
                    msg_id = send_one(
                        transport, email, subject, body,
                        bcc_email=monitor_email if should_bcc else None,
                    )
                    console.writeln(f"  OK  {company_name} | {email} | id={msg_id}")
                    record_sent_status(
                        tracking_db, email, company_name, transport["sender_email"],
                        subject, "sent", None, str(msg_id),
                        entity_key=entity_key, source_db=source_db, hq_country=hq_country,
                    )
                    sent_in_cycle += 1
                except Exception as e:
                    console.writeln(f"  FAIL {company_name} | {email} | {e}")
                    record_sent_status(
                        tracking_db, email, company_name, transport["sender_email"],
                        subject, "failed", str(e), None,
                        entity_key=entity_key, source_db=source_db, hq_country=hq_country,
                    )
                    failed_in_cycle += 1

                milestone = milestone_pause_after(sent_in_cycle, rate_limits["milestones"])
                if milestone and sent_in_cycle < send_cap:
                    every, pause_bounds = milestone
                    pause_s = pick_seconds(pause_bounds)
                    if pause_s > 0:
                        console.writeln(
                            f"[{time.strftime('%H:%M:%S')}] [Rate limit] "
                            f"Reached {sent_in_cycle} (every {every}) - pausing {pause_s}s..."
                        )
                        time.sleep(pause_s)
                elif sent_in_cycle < send_cap:
                    gap = pick_seconds(rate_limits["between_emails_seconds"])
                    if gap > 0:
                        time.sleep(gap)

        console.writeln(
            f"[Finished] Sent {sent_in_cycle}, failed {failed_in_cycle}, "
            f"invalid/skipped {invalid_in_cycle}."
        )
    finally:
        cycle_log.close()

    print(
        f"\n[Finished] {campaign_label}: sent {sent_in_cycle}, failed {failed_in_cycle}, "
        f"invalid {invalid_in_cycle}."
    )
    print(f"[Log] {log_path}")
    if unlimited:
        print("[Done] Full Denmark GCC verify+send cycle finished.")
    else:
        print("[Next] Re-run without --limit (or set cycle_limit: 0) to finish remaining.")


def main():
    parser = argparse.ArgumentParser(
        description="Send GCC outreach to Denmark employers (international-style Elastic Email)"
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--test-to", default=None)
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Cap how many to send this run. Omit or 0 = all pending",
    )
    parser.add_argument("--config", default=None)
    parser.add_argument("--no-prompt", action="store_true")
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip Elastic verification (use while verify is blocked by plan limits)",
    )
    parser.add_argument(
        "--list-sources",
        action="store_true",
        help="List configured source DBs and exit",
    )
    parser.add_argument(
        "--include-old-data",
        action="store_true",
        help="MANUAL ONLY: also send to the older keyword-scrape companies "
             "(default: startup-list companies only; they still go first)",
    )
    args = parser.parse_args()

    cfg, cfg_path = load_config(args.config)
    print(f"[Config] Loaded {cfg_path}")
    if args.include_old_data:
        for src in (cfg.get("database") or {}).get("sources") or []:
            src["startup_lists_only"] = False
        print("[Sources] --include-old-data: OLDER keyword-scrape companies INCLUDED "
              "(startup-list companies first)")
    else:
        print("[Sources] Startup-list companies only (older data needs --include-old-data)")
    if args.list_sources:
        list_sources(cfg)
        return
    send_international_emails(
        cfg,
        dry_run=args.dry_run,
        limit=args.limit,
        test_to=args.test_to,
        no_prompt=args.no_prompt,
        no_verify=args.no_verify,
    )
    run_bounce_sync()  # capture bounces from this run


if __name__ == "__main__":
    main()
