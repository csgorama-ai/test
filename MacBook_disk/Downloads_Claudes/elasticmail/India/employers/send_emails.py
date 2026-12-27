#!/usr/bin/env python3
"""Send InternSafari 'hire interns' emails to employers via Elastic Email (batches of 100)."""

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
import urllib.parse
from collections import Counter
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import requests

from console_refresh import RollingConsole
from cycle_logger import CycleLogWriter, start_cycle_log, DEFAULT_MAX_LINES
from email_quality import (
    all_blocked_domain_substrings,
    classify_email,
)
from elastic_verify import (
    DEFAULT_VERIFY_CHUNK,
    is_sendable_verify_result,
    verify_emails_bulk,
)

import sys as _sys
_ELASTICMAIL_ROOT = Path(__file__).resolve().parents[2]
if str(_ELASTICMAIL_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_ELASTICMAIL_ROOT))
from do_not_email import load_bounce_and_unsubscribe_set, refresh_and_load_college_block
from sync_elastic_bounces import run_bounce_sync

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = PROJECT_DIR / "mail_config.json"
ELASTIC_API_URL = "https://api.elasticemail.com/v4/emails/transactional"
TRACKING_DB = PROJECT_DIR / "hire_interns_sent.db"

CONSOLE_MAX_LINES = 100
CYCLE_LOG_KEEP = 10
CYCLE_LOG_MAX_LINES = DEFAULT_MAX_LINES
DEFAULT_BATCH_SIZE = 100

DEFAULT_RATE_LIMITS = {
    "between_emails_seconds": [2, 3],
    "milestones": [
        {"every": 100, "pause_seconds": [15, 25]},
    ],
}

SKIP_LOCAL_PARTS = (
    "noreply", "no-reply", "donotreply", "abuse", "postmaster", "webmaster",
    "hostmaster", "mailer-daemon", "bounce", "privacy", "unsubscribe",
)

GENERIC_ROLE_KEYWORDS = (
    "privacy", "support", "sales", "admin", "administrator",
    "helpdesk", "service", "servicedesk", "techsupport", "itsupport", "sysadmin",
    "webmaster", "postmaster", "hostmaster", "abuse", "noc", "root", "security",
    "compliance", "billing", "accounts", "media", "press", "library", "alumni",
    "student", "scorecard", "technical", "tech", "developer", "devops", "webadmin",
    "wordpress", "feedback", "inquiry", "enquiry", "office", "general", "marketing",
    "customerservice", "customercare", "help", "training", "hr", "jobs", "career",
    "careers", "recruit", "recruitment", "info", "contact", "hello", "team",
)


def load_config(config_path=None, campaign=None):
    path = Path(config_path or os.environ.get("MAIL_CONFIG_FILE") or DEFAULT_CONFIG)
    if not path.exists():
        raise FileNotFoundError(
            f"mail_config.json not found: {path}. "
            "Copy mail_config.example.json to mail_config.json and add your keys."
        )
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    if campaign:
        cfg["active_campaign"] = campaign
    return _apply_active_campaign(cfg), path


# Set from the active campaign by load_config (campaign_1 keeps the original table).
TRACKING_TABLE = "email_sent"
AUDIENCE_TABLE = ""
# Campaign options: max_per_domain (0 = no cap; free-mail domains exempt) and
# own_domain_only (skip addresses on another firm's domain than the company website).
MAX_PER_DOMAIN = 0
OWN_DOMAIN_ONLY = False
# allow_role_addresses: role mailboxes this campaign may email (e.g. hr, careers, info)
ALLOWED_ROLE_LOCALS = frozenset()
# Within the per-domain cap a company's hiring inbox goes before info@ / contact@
HIRING_ROLE_LOCALS = frozenset({"hr", "careers", "career", "jobs", "recruitment", "recruit"})

FREE_MAIL_DOMAINS = frozenset({
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "yahoo.in", "ymail.com",
    "hotmail.com", "outlook.com", "live.com", "msn.com", "rediffmail.com", "icloud.com",
    "aol.com", "protonmail.com", "proton.me", "zoho.com", "zohomail.in",
})


def _apply_active_campaign(cfg):
    """campaigns: {"campaign_1": {...}, "campaign_2": {...}} + active_campaign.

    The active entry is merged over the shared "campaign" block. Each campaign has its
    own tracking_table; audience_table (e.g. "email_sent") limits recipients to those
    successfully sent in that earlier campaign (reruns / follow-ups).
    """
    global TRACKING_TABLE, AUDIENCE_TABLE, MAX_PER_DOMAIN, OWN_DOMAIN_ONLY, ALLOWED_ROLE_LOCALS
    campaigns = cfg.get("campaigns") or {}
    active = (cfg.get("active_campaign") or "").strip()
    if campaigns and active:
        if active not in campaigns:
            raise ValueError(f"active_campaign '{active}' not found in campaigns")
        cfg["campaign"] = {**(cfg.get("campaign") or {}), **campaigns[active], "id": active}
    campaign = cfg.get("campaign") or {}
    TRACKING_TABLE = (campaign.get("tracking_table") or "email_sent").strip()
    AUDIENCE_TABLE = (campaign.get("audience_table") or "").strip()
    MAX_PER_DOMAIN = int(campaign.get("max_per_domain") or 0)
    OWN_DOMAIN_ONLY = bool(campaign.get("own_domain_only"))
    ALLOWED_ROLE_LOCALS = frozenset(r.strip().lower() for r in campaign.get("allow_role_addresses") or [])
    return cfg


def resolve_tracking_db(cfg):
    raw = ((cfg.get("tracking") or {}).get("path") or "").strip()
    if raw:
        return Path(raw)
    return TRACKING_DB


def init_tracking_db(conn):
    cursor = conn.cursor()
    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS {TRACKING_TABLE} (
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
            source_db TEXT
        )
    """)
    cols = {r[1] for r in cursor.execute(f"PRAGMA table_info({TRACKING_TABLE})")}
    if "entity_key" not in cols:
        cursor.execute(f"ALTER TABLE {TRACKING_TABLE} ADD COLUMN entity_key TEXT")
    if "source_db" not in cols:
        cursor.execute(f"ALTER TABLE {TRACKING_TABLE} ADD COLUMN source_db TEXT")
    cursor.execute(
        f"CREATE INDEX IF NOT EXISTS idx_{TRACKING_TABLE}_entity ON {TRACKING_TABLE}(entity_key)"
    )
    conn.commit()


def clean_email(raw_email, allow_role_addresses=False):
    if not raw_email:
        return ""
    quality = classify_email(raw_email)
    if quality["status"] in {"invalid", "blocked"}:
        return ""
    email = quality["email"]
    local_part = quality["local"]
    if not allow_role_addresses:
        for kw in GENERIC_ROLE_KEYWORDS:
            if kw in ALLOWED_ROLE_LOCALS:
                continue
            if (
                local_part == kw
                or local_part.startswith(kw + ".")
                or local_part.startswith(kw + "_")
                or local_part.endswith("." + kw)
                or local_part.endswith("_" + kw)
            ):
                return ""
    return email


def _open_source(path):
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def _table_exists(conn, table):
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    return bool(row)


def _website_host(website):
    url = (website or "").strip().lower()
    if url and "://" not in url:
        url = "http://" + url
    try:
        return (urllib.parse.urlparse(url).hostname or "").removeprefix("www.")
    except ValueError:
        return ""


def _brand_label(domain):
    """'avaamo.ai' / 'avaamo.com' / 'uniquetechnoservices.co.in' -> 'avaamo' / 'uniquetechnoservices'."""
    labels = [p for p in domain.split(".") if p]
    while len(labels) > 1 and (len(labels[-1]) <= 3 or labels[-1] in {"info", "tech", "online", "global"}):
        labels.pop()
    return labels[-1] if labels else ""


def email_on_company_domain(email, website):
    """True for free mail, the company's own domain, or the same brand on another TLD
    (avaamo.com for avaamo.ai). False for another firm's address scraped from its pages."""
    domain = email.rpartition("@")[2]
    host = _website_host(website)
    if domain in FREE_MAIL_DOMAINS or not host:
        return True
    if domain == host or domain.endswith("." + host) or host.endswith("." + domain):
        return True
    a, b = _brand_label(domain), _brand_label(host)
    short, long_ = sorted((a, b), key=len)
    return bool(short) and len(short) >= 5 and long_.startswith(short)


def _domain_allowed(email, domain_counts):
    """max_per_domain cap; counts sent addresses and this pool. Free mail is exempt."""
    if not MAX_PER_DOMAIN or domain_counts is None:
        return True
    domain = email.rpartition("@")[2]
    if domain in FREE_MAIL_DOMAINS:
        return True
    if domain_counts[domain] >= MAX_PER_DOMAIN:
        return False
    domain_counts[domain] += 1
    return True


def _load_from_companies_emails_schema(conn, label, run_limit, already_sent_emails, already_sent_entities, seen,
                                       domain_counts=None):
    """Schema: companies(id,name,website) + emails(company_id,email)."""
    if not (_table_exists(conn, "companies") and _table_exists(conn, "emails")):
        return []
    rows = conn.execute(
        """
        SELECT c.id AS company_id, c.name AS company_name, c.website AS website, e.email AS email
        FROM companies c
        JOIN emails e ON e.company_id = c.id
        WHERE e.email IS NOT NULL AND TRIM(e.email) != ''
        ORDER BY c.id ASC, e.id ASC
        """
    )
    if ALLOWED_ROLE_LOCALS:
        # per company: people and hiring inboxes first, then info@ / contact@ / hello@
        general = ALLOWED_ROLE_LOCALS - HIRING_ROLE_LOCALS
        rows = sorted(rows, key=lambda r: (
            r["company_id"], (r["email"] or "").strip().lower().partition("@")[0] in general,
        ))
    out = []
    for r in rows:
        if len(out) >= run_limit:
            break
        email = clean_email(r["email"])
        if not email or email in already_sent_emails or email in seen:
            continue
        entity_key = f"{label}:{r['company_id']}"
        if entity_key in already_sent_entities:
            continue
        if OWN_DOMAIN_ONLY and not email_on_company_domain(email, r["website"]):
            continue
        if not _domain_allowed(email, domain_counts):
            continue
        seen.add(email)
        out.append({
            "email": email,
            "company_name": (r["company_name"] or "").strip() or "your company",
            "website": r["website"] or "",
            "entity_key": entity_key,
            "source_db": label,
        })
    return out


def _load_from_nasscom_schema(conn, label, run_limit, already_sent_emails, already_sent_entities, seen,
                              domain_counts=None):
    """Schema: companies(id,name) + company_emails(company_id,email)."""
    if not (_table_exists(conn, "companies") and _table_exists(conn, "company_emails")):
        return []
    rows = conn.execute(
        """
        SELECT c.id AS company_id, c.name AS company_name, e.email AS email
        FROM companies c
        JOIN company_emails e ON e.company_id = c.id
        WHERE e.email IS NOT NULL AND TRIM(e.email) != ''
        ORDER BY c.id ASC, e.id ASC
        """
    )
    out = []
    for r in rows:
        if len(out) >= run_limit:
            break
        email = clean_email(r["email"])
        if not email or email in already_sent_emails or email in seen:
            continue
        entity_key = f"{label}:{r['company_id']}"
        if entity_key in already_sent_entities:
            continue
        if not _domain_allowed(email, domain_counts):
            continue
        seen.add(email)
        out.append({
            "email": email,
            "company_name": (r["company_name"] or "").strip() or "your company",
            "website": "",
            "entity_key": entity_key,
            "source_db": label,
        })
    return out


def get_employer_candidates(sources, tracking_db, run_limit):
    """Load unsent employer emails across one or more source databases."""
    track = sqlite3.connect(str(tracking_db))
    init_tracking_db(track)
    already_sent_emails = {
        r[0]
        for r in track.execute(
            f"SELECT LOWER(TRIM(email)) FROM {TRACKING_TABLE} "
            "WHERE status IN ('sent', 'invalid') AND email IS NOT NULL"
        )
    }
    already_sent_entities = {
        r[0]
        for r in track.execute(
            f"SELECT TRIM(entity_key) FROM {TRACKING_TABLE} "
            "WHERE status = 'sent' AND entity_key IS NOT NULL AND TRIM(entity_key) != ''"
        )
    }
    # Hard bounces + unsubscribes from Elastic (all campaigns, survives tracking resets)
    already_sent_emails |= load_bounce_and_unsubscribe_set()
    # Responders to college / hire-interns mails (college_emails.txt)
    college_blocked = refresh_and_load_college_block()
    print(f"[Do-not-email] College block list: {len(college_blocked)} addresses (college + intern campaigns)")
    already_sent_emails |= college_blocked

    if AUDIENCE_TABLE:
        # Rerun / follow-up: everyone successfully sent in the earlier campaign.
        track.row_factory = sqlite3.Row
        audience_cols = {r[1] for r in track.execute(f"PRAGMA table_info({AUDIENCE_TABLE})")}
        no_hard_bounce = (
            " AND (bounce IS NULL OR bounce NOT LIKE 'hard:%')" if "bounce" in audience_cols else ""
        )
        rows = track.execute(
            f"SELECT LOWER(TRIM(email)) AS email, company_name, entity_key, source_db FROM {AUDIENCE_TABLE} "
            f"WHERE status = 'sent' AND email IS NOT NULL{no_hard_bounce} ORDER BY id ASC"
        )
        candidates, seen = [], set()
        for r in rows:
            email = r["email"]
            if not email or email in already_sent_emails or email in seen:
                continue
            if (r["entity_key"] or "") in already_sent_entities:
                continue
            seen.add(email)
            candidates.append({
                "email": email,
                "company_name": (r["company_name"] or "").strip() or "your company",
                "website": "",
                "entity_key": r["entity_key"] or "",
                "source_db": r["source_db"] or "",
            })
            if len(candidates) >= max(1, int(run_limit)):
                break
        track.close()
        print(f"[Audience]    : sent in {AUDIENCE_TABLE} -> {len(candidates)} pooled")
        return candidates
    domain_counts = Counter(
        r[0].rpartition("@")[2]
        for r in track.execute(
            f"SELECT LOWER(TRIM(email)) FROM {TRACKING_TABLE} WHERE status = 'sent' AND email IS NOT NULL"
        )
    ) if MAX_PER_DOMAIN else None
    track.close()

    candidates = []
    seen = set()
    target = max(1, int(run_limit))

    for src in sources:
        if len(candidates) >= target:
            break
        path = Path((src.get("path") or "").strip())
        label = (src.get("label") or path.stem).strip()
        if not path.exists():
            print(f"[Warn] Skipping missing DB: {path}")
            continue
        remaining = target - len(candidates)
        conn = _open_source(path)
        try:
            batch = _load_from_companies_emails_schema(
                conn, label, remaining, already_sent_emails, already_sent_entities, seen, domain_counts
            )
            if not batch:
                batch = _load_from_nasscom_schema(
                    conn, label, remaining, already_sent_emails, already_sent_entities, seen, domain_counts
                )
            candidates.extend(batch)
            print(f"[Source] {label}: added {len(batch)} (path={path})")
        finally:
            conn.close()

    return candidates


def _iter_raw_emails_from_source(conn):
    """Yield (company_name, raw_email) from known schemas."""
    if _table_exists(conn, "companies") and _table_exists(conn, "emails"):
        rows = conn.execute(
            """
            SELECT c.name AS company_name, e.email AS email
            FROM companies c
            JOIN emails e ON e.company_id = c.id
            WHERE e.email IS NOT NULL AND TRIM(e.email) != ''
            """
        )
        for r in rows:
            yield (r["company_name"] or "", r["email"] or "")
        return
    if _table_exists(conn, "companies") and _table_exists(conn, "company_emails"):
        rows = conn.execute(
            """
            SELECT c.name AS company_name, e.email AS email
            FROM companies c
            JOIN company_emails e ON e.company_id = c.id
            WHERE e.email IS NOT NULL AND TRIM(e.email) != ''
            """
        )
        for r in rows:
            yield (r["company_name"] or "", r["email"] or "")


def audit_employer_emails(cfg, sample_limit=50):
    """
    Pre-scan all configured company DBs and report blocked + suspect emails.
    Does not send anything. Writes a report under logs/.
    """
    sources = (cfg.get("database") or {}).get("sources") or []
    if not sources:
        single = ((cfg.get("database") or {}).get("path") or "").strip()
        if single:
            sources = [{"path": single, "label": Path(single).stem}]
    if not sources:
        raise ValueError("Set database.sources in mail_config.json")

    counts = {"ok": 0, "blocked": 0, "suspect": 0, "invalid": 0}
    blocked_examples = []
    suspect_examples = []
    blocked_domains = Counter()
    suspect_reasons = Counter()
    seen_emails = set()

    print("=" * 70)
    print("=== Employer email AUDIT (no sends) ===")
    print(f"[Blocklist] {len(all_blocked_domain_substrings())} domain tokens "
          f"(builtin + blocked_domains.txt)")
    print("=" * 70)

    for src in sources:
        path = Path((src.get("path") or "").strip())
        label = (src.get("label") or path.stem).strip()
        if not path.exists():
            print(f"[Warn] Missing DB: {path}")
            continue
        conn = _open_source(path)
        src_counts = Counter()
        try:
            for company_name, raw in _iter_raw_emails_from_source(conn):
                result = classify_email(raw)
                status = result["status"]
                email = result["email"] or str(raw).strip().lower()
                if email in seen_emails:
                    continue
                if email:
                    seen_emails.add(email)
                counts[status] = counts.get(status, 0) + 1
                src_counts[status] += 1
                if status == "blocked":
                    blocked_domains[result["domain"] or "(none)"] += 1
                    if len(blocked_examples) < sample_limit:
                        blocked_examples.append(
                            (label, company_name, email, ",".join(result["reasons"]))
                        )
                elif status == "suspect":
                    for reason in result["reasons"]:
                        suspect_reasons[reason.split("(")[0]] += 1
                    if len(suspect_examples) < sample_limit:
                        suspect_examples.append(
                            (label, company_name, email, ",".join(result["reasons"]))
                        )
        finally:
            conn.close()
        print(
            f"[Source] {label}: ok={src_counts['ok']} blocked={src_counts['blocked']} "
            f"suspect={src_counts['suspect']} invalid={src_counts['invalid']}"
        )

    logs_dir = PROJECT_DIR / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    report_path = logs_dir / f"email_audit_{stamp}.txt"
    with open(report_path, "w", encoding="utf-8") as fh:
        fh.write("Employer email audit\n")
        fh.write(f"Totals: {counts}\n\n")
        fh.write("Top blocked domains:\n")
        for domain, n in blocked_domains.most_common(40):
            fh.write(f"  {n:6d}  {domain}\n")
        fh.write("\nTop suspect reason prefixes:\n")
        for reason, n in suspect_reasons.most_common(20):
            fh.write(f"  {n:6d}  {reason}\n")
        fh.write("\nBlocked samples:\n")
        for row in blocked_examples:
            fh.write(f"  {row}\n")
        fh.write("\nSuspect samples (currently still sendable — review & blocklist):\n")
        for row in suspect_examples:
            fh.write(f"  {row}\n")

    print("-" * 70)
    print(f"[Totals] ok={counts['ok']} blocked={counts['blocked']} "
          f"suspect={counts['suspect']} invalid={counts['invalid']}")
    print("[Top blocked domains]")
    for domain, n in blocked_domains.most_common(15):
        print(f"  {n:6d}  {domain}")
    if suspect_examples:
        print("[Suspect samples — still sendable unless you add to blocked_domains.txt]")
        for row in suspect_examples[:15]:
            print(f"  {row[2]}  ({row[3]})  [{row[0]}] {row[1]}")
    print(f"[Report] {report_path}")
    print("Add confirmed junk domains to blocked_domains.txt, then re-run audit.")
    return report_path


def record_sent_status(tracking_db, email, company_name, from_profile, subject, status,
                       error_message=None, message_id=None, entity_key=None, source_db=None):
    conn = sqlite3.connect(str(tracking_db))
    init_tracking_db(conn)
    conn.execute(f"""
        INSERT OR REPLACE INTO {TRACKING_TABLE}
            (email, company_name, from_profile, subject, status, error_message, message_id, entity_key, source_db)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (email, company_name, from_profile, subject, status, error_message, message_id, entity_key, source_db))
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


def apply_placeholders(text, company_name="", calendar_link=""):
    name = (company_name or "").strip() or "your company"
    cal = (calendar_link or "").strip() or "#"
    return (
        text.replace("{{company_name}}", name)
        .replace("[Company Name]", name)
        .replace("{{calendar_link}}", cal)
        .replace("[Calendar Link]", cal)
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


def send_hire_intern_emails(cfg, dry_run=False, limit=None, test_to=None, no_prompt=False):
    transport = validate_credentials(cfg)
    run_bounce_sync()
    tracking_db = resolve_tracking_db(cfg)
    tracking_db.parent.mkdir(parents=True, exist_ok=True)

    campaign = cfg.get("campaign") or {}
    subject_template = (campaign.get("subject") or "").strip()
    if not subject_template:
        raise ValueError("Set campaign.subject in mail_config.json")
    monitor_email = (campaign.get("monitor_email") or "").strip() or None
    calendar_link = (campaign.get("calendar_link") or "").strip()
    cycle_limit = int(limit or campaign.get("cycle_limit") or DEFAULT_BATCH_SIZE)
    campaign_label = (campaign.get("label") or "InternSafari Hire Interns").strip()
    template_html = load_template(cfg, PROJECT_DIR)

    sources = (cfg.get("database") or {}).get("sources") or []
    if not sources:
        single = ((cfg.get("database") or {}).get("path") or "").strip()
        if single:
            sources = [{"path": single, "label": Path(single).stem}]
    if not sources:
        raise ValueError("Set database.sources (list of company DBs) in mail_config.json")

    verify_chunk = DEFAULT_VERIFY_CHUNK
    # Oversample: some addresses will fail verification (~bounce-prone).
    pool_limit = max(cycle_limit * 3, cycle_limit + verify_chunk)
    candidates = get_employer_candidates(sources, tracking_db, pool_limit)
    rate_limits = load_rate_limits(cfg)

    print("=" * 70)
    print(f"=== {campaign_label} ===")
    print("=" * 70)
    print(f"[Campaign]     : {campaign.get('id') or 'campaign'} | template {campaign.get('template_html')} "
          f"| tracking {TRACKING_TABLE}" + (f" | audience: sent in {AUDIENCE_TABLE}" if AUDIENCE_TABLE else ""))
    print(f"[Subject]      : {subject_template}")
    print(f"[Send Method] : {transport['send_method']}")
    print(f"[Sender]      : {transport['sender_name']} <{transport['sender_email']}>")
    print(f"[Tracking DB] : {tracking_db}")
    print(f"[Sources]     : {len(sources)} database(s)")
    print(f"[Mode]        : verify {verify_chunk} then send; cycle cap {cycle_limit}")
    print(f"[Candidates]  : {len(candidates)} pooled (send up to {cycle_limit})")
    print("=" * 70)

    if test_to:
        if not candidates:
            print("[Status] No unsent employer candidates available.")
            return
        sample = candidates[0]
        subject = apply_placeholders(subject_template, sample["company_name"], calendar_link)
        body = apply_placeholders(template_html, sample["company_name"], calendar_link)
        print(f"\n[TEST SEND] company={sample['company_name']} ({sample.get('source_db')}) -> {test_to}")
        try:
            msg_id = send_one(transport, test_to.strip(), subject, body)
            print(f"  [OK] id={msg_id}")
        except Exception as e:
            print(f"  [X] Failed: {e}")
        return

    if dry_run:
        subject = apply_placeholders(subject_template, "Test Company", calendar_link)
        body = apply_placeholders(template_html, "Test Company", calendar_link)
        test_email = "sandeepjain200019@gmail.com"
        try:
            msg_id = send_one(transport, test_email, subject, body, bcc_email=monitor_email)
            print(f"[DRY RUN] Sent to {test_email}. id={msg_id}")
        except Exception as e:
            print(f"[DRY RUN] Failed: {e}")
        return

    if not candidates:
        print("[Status] No unsent employer emails remaining in configured databases.")
        return

    if not no_prompt:
        print(
            f"\nPress ENTER to verify-then-send up to {cycle_limit} employer emails "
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
        print(f"\n[{time.strftime('%H:%M:%S')}] Starting verify-then-send employer batch (no prompt)...")

    sent_in_cycle = 0
    failed_in_cycle = 0
    invalid_in_cycle = 0
    send_attempts = 0
    log_path = start_cycle_log(keep=CYCLE_LOG_KEEP)
    cycle_log = CycleLogWriter(log_path, max_lines=CYCLE_LOG_MAX_LINES)

    def rolling_banner():
        return (
            f"{time.strftime('%Y-%m-%d %H:%M:%S')} === Hire Interns Elastic Email | "
            f"sent {sent_in_cycle}/{cycle_limit} | failed {failed_in_cycle} | "
            f"invalid {invalid_in_cycle} ==="
        )

    console = RollingConsole(
        max_lines=CONSOLE_MAX_LINES,
        banner_fn=rolling_banner,
        file_writer=cycle_log,
    )
    try:
        console.writeln(
            f"[Cycle] Verify {verify_chunk} -> send Valid, until {cycle_limit} sent. "
            f"BCC on first send only: {monitor_email or '(none)'}"
        )
        offset = 0
        chunk_num = 0
        while sent_in_cycle < cycle_limit:
            if offset >= len(candidates):
                # Pull another oversample pool after marking invalids this cycle.
                more = get_employer_candidates(
                    sources, tracking_db, max(verify_chunk * 3, verify_chunk)
                )
                if not more:
                    console.writeln("[Status] No more employer candidates available.")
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
            verify_map = verify_emails_bulk(
                transport["api_key"],
                [c["email"] for c in chunk],
                log_fn=console.writeln,
            )

            to_send = []
            for candidate in chunk:
                email = candidate["email"]
                result = verify_map.get(email.lower(), "Unknown")
                if is_sendable_verify_result(result):
                    to_send.append(candidate)
                else:
                    company_name = candidate["company_name"]
                    entity_key = candidate.get("entity_key") or ""
                    source_db = candidate.get("source_db") or ""
                    console.writeln(
                        f"[{time.strftime('%H:%M:%S')}]   SKIP {company_name} | {email} | verify={result}"
                    )
                    record_sent_status(
                        tracking_db, email, company_name, transport["sender_email"],
                        "(not sent - failed verification)", "invalid",
                        f"verify:{result}", None,
                        entity_key=entity_key, source_db=source_db,
                    )
                    invalid_in_cycle += 1

            console.writeln(
                f"[{time.strftime('%H:%M:%S')}] [Send chunk {chunk_num}] "
                f"{len(to_send)} Valid of {len(chunk)}"
            )
            for candidate in to_send:
                if sent_in_cycle >= cycle_limit:
                    break
                email = candidate["email"]
                company_name = candidate["company_name"]
                entity_key = candidate.get("entity_key") or ""
                source_db = candidate.get("source_db") or ""
                subject = apply_placeholders(subject_template, company_name, calendar_link)
                body = apply_placeholders(template_html, company_name, calendar_link)
                send_attempts += 1
                should_bcc = bool(monitor_email and send_attempts == 1)
                bcc_tag = f" + BCC {monitor_email}" if should_bcc else ""
                console.writeln(
                    f"[{time.strftime('%H:%M:%S')}] "
                    f"[{sent_in_cycle + 1}/{cycle_limit}] "
                    f"{company_name} ({source_db}) -> {email}{bcc_tag}"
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
                        entity_key=entity_key, source_db=source_db,
                    )
                    sent_in_cycle += 1
                except Exception as e:
                    console.writeln(f"  FAIL {company_name} | {email} | {e}")
                    record_sent_status(
                        tracking_db, email, company_name, transport["sender_email"],
                        subject, "failed", str(e), None,
                        entity_key=entity_key, source_db=source_db,
                    )
                    failed_in_cycle += 1

                milestone = milestone_pause_after(sent_in_cycle, rate_limits["milestones"])
                if milestone and sent_in_cycle < cycle_limit:
                    every, pause_bounds = milestone
                    pause_s = pick_seconds(pause_bounds)
                    if pause_s > 0:
                        console.writeln(
                            f"[{time.strftime('%H:%M:%S')}] [Rate limit] "
                            f"Reached {sent_in_cycle} (every {every}) - pausing {pause_s}s..."
                        )
                        time.sleep(pause_s)
                elif sent_in_cycle < cycle_limit:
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
    print("[Next] Run the same command again for the next cycle.")


def main():
    parser = argparse.ArgumentParser(description="Send InternSafari hire-intern emails (batch 100)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--test-to", default=None)
    parser.add_argument("--limit", type=int, default=None, help="Override batch size (default 100)")
    parser.add_argument("--config", default=None)
    parser.add_argument("--no-prompt", action="store_true")
    parser.add_argument(
        "--audit",
        action="store_true",
        help="Pre-scan DBs for blocked/suspect technical emails; do not send",
    )
    parser.add_argument(
        "--campaign",
        default=None,
        help="Override active_campaign for this run, e.g. --campaign campaign_1",
    )
    args = parser.parse_args()

    cfg, cfg_path = load_config(args.config, campaign=args.campaign)
    print(f"[Config] Loaded {cfg_path}")
    if args.audit:
        audit_employer_emails(cfg)
        return
    send_hire_intern_emails(
        cfg,
        dry_run=args.dry_run,
        limit=args.limit,
        test_to=args.test_to,
        no_prompt=args.no_prompt,
    )
    run_bounce_sync()  # capture bounces from this run


if __name__ == "__main__":
    main()
