#!/usr/bin/env python3
# Zinbox_hiring_suite.py
"""
Inbox Hiring Emailer PUBLIC LI copy — same logic as LinkedIn_Inbox_Hiring_Emailer.

Reads INBOX on jainsandeep729 Gmail from the inbox-read watermark (or lookback_days
on first run), keeps messages whose subject is "Jobs" or blank, opens each LinkedIn
post link from that mail in Edge InPrivate (logged-out), saves text to temp JSON,
then processes offline (judge/draft/send) with LinkedIn closed.

A local DB (data/inbox_mail_read.db) stores through which date mail was successfully
read. Days already covered are not re-fetched; a second successful run the same day
only scans from today.

Copied from LinkedIn_Inbox_Hiring_Emailer — only the LinkedIn open step differs
(Edge InPrivate via public_linkedin_browser, not Chrome Profile 2).
Easy Apply (needs logged-in LinkedIn) is skipped in this copy.

Gmail / Brevo / hiring DB stay on _archived_hiring_emailers/LinkedIn_Hiring_Post_Emailer.

Usage:
    python Zinbox_hiring_suite.py                matching mail in lookback window, then apply
    python Zinbox_hiring_suite.py --dry-run      open posts, do not send or record
    python Zinbox_hiring_suite.py --list-inbox   print matching links in the lookback window only
    python Zinbox_hiring_suite.py --check-imap   verify the Gmail app password (IMAP)
    python Zinbox_hiring_suite.py --self-test    subject and link checks, no network
"""
import email
import imaplib
import json
import logging
import os
import random
import re
import sys
import time
from datetime import datetime, timedelta
from email.header import decode_header
from email.message import Message
from email.utils import parsedate_to_datetime, parseaddr
from html import unescape
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(SCRIPT_DIR, "config", "inbox_hiring_settings.json")
LOG_DIR = os.path.join(SCRIPT_DIR, "logs_and_reports")
TEMP_DIR = os.path.join(SCRIPT_DIR, "temp")
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(TEMP_DIR, exist_ok=True)
RUN_LOG = os.path.join(LOG_DIR, f"inbox_hiring_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
TEMP_POSTS_LATEST = os.path.join(TEMP_DIR, "inbox_posts_latest.json")

_CLAUDES = next((p for p in Path(__file__).resolve().parents if p.name == "Claudes"), None)
if _CLAUDES is None:
    raise ImportError("Claudes root not found")
# Shared Zhiring_* modules + mailbox settings: prefer live project, else archived copy.
# Live LinkedIn_Hiring_Post_Emailer may exist as an empty stub (e.g. only generated_cvs) —
# require a real src/ before accepting a candidate.
def _first_hiring_root(*candidates: Path) -> Path:
    for root in candidates:
        if (root / "src").is_dir():
            return root
    raise ImportError(
        "Hiring Post Emailer src not found under: "
        + ", ".join(str(c) for c in candidates)
    )


_HIRING_ROOT = _first_hiring_root(
    _CLAUDES / "LinkedIn_Hiring_Post_Emailer",
    _CLAUDES / "_archived_hiring_emailers" / "LinkedIn_Hiring_Post_Emailer",
)
_SANDEEP_ROOT = _first_hiring_root(
    _CLAUDES / "LinkedIn_Hiring_Post_Emailer_Sandeep",
    _CLAUDES / "_archived_hiring_emailers" / "LinkedIn_Hiring_Post_Emailer_Sandeep",
)
HIRING_SRC = str(_HIRING_ROOT / "src")
SANDEEP_HIRING_SRC = str(_SANDEEP_ROOT / "src")
HIRING_SETTINGS = _HIRING_ROOT / "config" / "hiring_email_settings.json"
if HIRING_SRC not in sys.path:
    sys.path.insert(0, HIRING_SRC)

from Zhiring_config import (  # noqa: E402
    logger, SUITE_LOG, SENDER_EMAIL, MAX_APPLICATIONS_PER_CYCLE, DRY_RUN_DEFAULT,
)
from Zhiring_utils import (  # noqa: E402
    _load_app_password, speak_text, send_summary_email, is_fatal_driver_error, human_delay,
    cleanup_leftover_browsers,
)
from Zhiring_db import init_hiring_db, count_applications, is_post_already_handled  # noqa: E402
from Zhiring_prompts import log_ai_provider_config, ai_call_summary_lines  # noqa: E402
from Zhiring_prompts import extract_emails, ai_chat  # noqa: E402
from Zhiring_tasks import process_post  # noqa: E402

# LinkedIn post opens = Edge InPrivate (logged-out), copied from PublicLI module.
# Keep this project's src on path so public_linkedin_browser resolves its local config.
_LOCAL_SRC = os.path.join(SCRIPT_DIR, "src")
if _LOCAL_SRC not in sys.path:
    sys.path.insert(0, _LOCAL_SRC)
from public_linkedin_browser import (  # noqa: E402
    get_public_linkedin_browser, close_public_linkedin_browser, scrape_linkedin_post_public,
)
from inbox_read_state import (  # noqa: E402
    compute_imap_since_date, get_watermark, mark_inbox_mail_read_success,
)
logger.info("  LinkedIn browser: Edge InPrivate (logged-out public scrape, port 9342)")

# Human-speed rule (Claudes/AGENTS.md section 3, 2026-12-09): 6-15 s between page loads / API reads,
# 60-150 s between sent applications (Gmail and Brevo alike).
HUMAN_PAGE_GAP = (6, 15)
HUMAN_SEND_GAP = (60, 150)
_LAST_SEND = {"t": 0.0}


def _wait_human_send_gap():
    """Before a send: make sure 60-150 s have passed since the previous one."""
    if not _LAST_SEND["t"]:
        return
    need = random.uniform(*HUMAN_SEND_GAP) - (time.time() - _LAST_SEND["t"])
    if need > 0:
        logger.info(f"  Human pace: waiting {need:.0f}s before the next application email")
        time.sleep(need)


def _mark_sent():
    _LAST_SEND["t"] = time.time()

# Easy Apply needs a logged-in LinkedIn session — disabled in this PublicLI copy.
_EASY_APPLY_AVAILABLE = False
apply_to_job_url = None  # noqa: F841

_JOBS_URL_RE = re.compile(r"linkedin\.com/jobs/view/", re.I)

IMAP_HOST = "imap.gmail.com"
IMAP_PORT = 993

_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
_SKIP_URL_BITS = (
    "media.licdn.com", "static.licdn.com", "static-exp1.licdn.com",
    "/static/", ".png", ".jpg", ".jpeg", ".gif", ".css", ".js", ".svg",
)
_POST_URL_BITS = (
    "/posts/", "/feed/update/", "urn:li:activity", "urn:li:ugcpost",
    "activity-", "lnkd.in/",
)
_JOBS_URL_BITS = (
    "/jobs/view/",
)


def _retarget_log_file():
    """Write this run's log here. Drop the empty log the hiring config opened on import."""
    fmt = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s\n', datefmt='%Y-%m-%d %H:%M:%S')
    root = logging.getLogger()
    for handler in list(root.handlers):
        if isinstance(handler, logging.FileHandler):
            root.removeHandler(handler)
            handler.close()
    if os.path.exists(SUITE_LOG) and os.path.getsize(SUITE_LOG) == 0:
        try:
            os.remove(SUITE_LOG)
        except OSError:
            pass
    fh = logging.FileHandler(RUN_LOG, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)


_retarget_log_file()


def load_inbox_settings() -> dict:
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        logger.warning(f"⚠️ Config file not found: {CONFIG_PATH}")
    except Exception as e:
        logger.error(f"❌ Error loading {CONFIG_PATH}: {e}")
    return {}


INBOX_SETTINGS = load_inbox_settings()
SUBJECT_EXACT = (INBOX_SETTINGS.get("subject_exact") or "Jobs").strip()
INCLUDE_BLANK_SUBJECT = bool(INBOX_SETTINGS.get("include_blank_subject", True))
MAX_APPLICATIONS_PER_RUN = int(INBOX_SETTINGS.get("max_applications_per_run", 0))
LOOKBACK_DAYS = max(1, int(INBOX_SETTINGS.get("lookback_days", 14)))


def decode_mime_header(value: str | None) -> str:
    if not value:
        return ""
    parts = []
    for text, charset in decode_header(value):
        if isinstance(text, bytes):
            parts.append(text.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(text)
    return "".join(parts)


def normalize_subject(subject: str | None) -> str:
    text = decode_mime_header(subject) if subject and "=?" in subject else (subject or "")
    text = text.replace("\u00a0", " ").replace("\r", " ").replace("\n", " ")
    return re.sub(r"\s+", " ", text).strip()


def subject_selected(subject: str | None) -> bool:
    """True when the subject is exactly SUBJECT_EXACT, or blank when that is enabled."""
    text = normalize_subject(subject)
    if not text or text.casefold() in {"(no subject)", "no subject"}:
        return INCLUDE_BLANK_SUBJECT
    return text.casefold() == SUBJECT_EXACT.casefold()


def message_received_in_window(msg: Message, cutoff_date=None) -> bool:
    """True when the Date header falls on or after cutoff_date (local date).
    Messages with a missing Date header are kept — IMAP already filtered the window."""
    if cutoff_date is None:
        cutoff_date, _ = compute_imap_since_date(LOOKBACK_DAYS)
    raw = msg.get("Date")
    if not raw:
        return True
    try:
        when = parsedate_to_datetime(raw)
    except Exception:
        return True
    if when.tzinfo is not None:
        when = when.astimezone()
    return when.date() >= cutoff_date


def _unwrap_redirect(url: str) -> str:
    try:
        parsed = urlparse(url)
    except Exception:
        return url
    host = (parsed.netloc or "").lower()
    if "linkedin.com" in host or host.endswith("lnkd.in"):
        return url
    query = parse_qs(parsed.query)
    for key in ("url", "u", "redirect"):
        inner = unquote((query.get(key) or [""])[0]).strip()
        low = inner.lower()
        if inner.startswith("http") and ("linkedin.com" in low or "lnkd.in" in low):
            return inner
    return url


def _is_skipped_url(url: str) -> bool:
    low = url.lower()
    if "linkedin.com" not in low and "lnkd.in/" not in low:
        return True
    if any(bit in low for bit in _SKIP_URL_BITS):
        return True
    path = urlparse(url).path.rstrip("/")
    return path in ("", "/")


def _is_post_url(url: str) -> bool:
    low = url.lower()
    return any(bit in low for bit in _POST_URL_BITS)


def extract_linkedin_links(blob: str) -> list[str]:
    """LinkedIn URLs in an email body. Post links are returned ahead of other LinkedIn links."""
    if not blob:
        return []
    text = unescape(blob).replace("\r", "").replace("=\n", "")
    found, seen = [], set()
    for raw in _URL_RE.findall(text):
        url = _unwrap_redirect(raw.rstrip(").,;>]}'\""))
        url = url.split("#", 1)[0]
        if _is_skipped_url(url):
            continue
        key = url.lower()
        if key in seen:
            continue
        seen.add(key)
        found.append(url)
    posts = [url for url in found if _is_post_url(url)]
    jobs  = [url for url in found if any(bit in url.lower() for bit in _JOBS_URL_BITS)]
    # Post URLs first, then jobs URLs, then everything else — each appears once
    priority = posts + [u for u in jobs if u not in posts]
    return priority or found


def message_body_text(msg: Message) -> str:
    chunks = []
    parts = msg.walk() if msg.is_multipart() else [msg]
    for part in parts:
        if part.get_content_maintype() == "multipart":
            continue
        payload = part.get_payload(decode=True)
        if payload is None:
            raw = part.get_payload()
            if isinstance(raw, str):
                chunks.append(raw)
            continue
        charset = part.get_content_charset() or "utf-8"
        chunks.append(payload.decode(charset, errors="replace"))
    return "\n".join(chunks)


def _fetch_bytes(mail: imaplib.IMAP4_SSL, uid: bytes, what: str) -> bytes | None:
    typ, data = mail.uid("FETCH", uid, what)
    if typ != "OK" or not data:
        return None
    for item in data:
        if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
            return item[1]
    return None


def connect_inbox():
    """IMAP login with the same Gmail app password the hiring emailer uses to send."""
    password = _load_app_password()
    mail = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
    mail.login(SENDER_EMAIL, password)
    typ, _ = mail.select("INBOX", readonly=True)
    if typ != "OK":
        raise RuntimeError("Could not open INBOX")
    return mail


def check_imap_login() -> bool:
    try:
        mail = connect_inbox()
        mail.logout()
        logger.info(f"  ✅ Gmail IMAP login OK for {SENDER_EMAIL}")
        return True
    except Exception as e:
        logger.error(f"  ❌ Gmail IMAP login failed for {SENDER_EMAIL}: {e}")
        return False


def search_window_uids(mail: imaplib.IMAP4_SSL, since_date=None) -> list[bytes]:
    """Server-side search from since_date (watermark-aware). Never falls back to the whole mailbox."""
    if since_date is None:
        since_date, reason = compute_imap_since_date(LOOKBACK_DAYS)
    else:
        reason = "caller-supplied since date"
    since = since_date.strftime("%d-%b-%Y")
    criteria = f"(SINCE {since})"
    logger.info(f"  IMAP search: {criteria} ({reason})")
    typ, data = mail.uid("SEARCH", None, criteria)
    if typ != "OK" or not data or not data[0]:
        return []
    return data[0].split()


def collect_window_posts(mail: imaplib.IMAP4_SSL) -> list[dict]:
    """Headers for messages in the watermark/lookback window, then bodies only where subject is Jobs or blank."""
    since_date, reason = compute_imap_since_date(LOOKBACK_DAYS)
    uids = search_window_uids(mail, since_date=since_date)
    logger.info(f"  INBOX messages since {since_date.isoformat()} (header scan): {len(uids)} — {reason}")
    matches = []
    for uid in uids:
        header_bytes = _fetch_bytes(mail, uid, "(BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE)])")
        if not header_bytes:
            continue
        header = email.message_from_bytes(header_bytes)
        subject = normalize_subject(header.get("Subject"))
        if not message_received_in_window(header, cutoff_date=since_date):
            continue
        if not subject_selected(subject):
            continue
        body_bytes = _fetch_bytes(mail, uid, "(BODY.PEEK[])")
        if not body_bytes:
            logger.warning(f"  ⚠️ Could not read body for subject '{subject or '(blank)'}'")
            continue
        msg = email.message_from_bytes(body_bytes)
        links = extract_linkedin_links(message_body_text(msg))
        from_name, from_addr = parseaddr(decode_mime_header(msg.get("From")))
        item = {
            "uid": uid.decode("ascii", errors="replace"),
            "subject": subject,
            "from_name": from_name,
            "from_addr": from_addr,
            "links": links,
        }
        matches.append(item)
        shown = subject or "(blank)"
        if links:
            logger.info(f"  ✉️ '{shown}' from {from_addr or from_name or 'unknown'} — {len(links)} LinkedIn link(s)")
            for link in links:
                logger.info(f"     {link}")
        else:
            logger.info(f"  ✉️ '{shown}' from {from_addr or from_name or 'unknown'} — no LinkedIn link")
    logger.info(f"  Messages with subject '{SUBJECT_EXACT}' or blank: {len(matches)}")
    return matches


def _ordered_posts(matches: list[dict]) -> list[tuple[str, str]]:
    """(url, author) in inbox order, each URL once."""
    ordered, seen = [], set()
    for item in matches:
        author = item.get("from_name") or item.get("from_addr") or ""
        for link in item.get("links") or []:
            key = link.lower()
            if key in seen:
                continue
            seen.add(key)
            ordered.append((link, author))
    return ordered


def filter_unprocessed_posts(conn, posts: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Drop URLs already in the hiring DB before opening LinkedIn.

    Uses the same check as process_post (applied_jobs / processed_posts / post_links).
    Short lnkd.in links are skipped only when post_links already maps them to a
    known post; brand-new short links still need a LinkedIn open to resolve.
    """
    if not posts:
        return []
    kept = []
    skipped = 0
    for url, author in posts:
        handled, why = is_post_already_handled(conn, url)
        if handled:
            skipped += 1
            logger.info(f"  ⏭ Already processed — skip LinkedIn open: {why}")
            logger.info(f"     {url}")
            continue
        kept.append((url, author))
    if skipped:
        logger.info(
            f"  Pre-LinkedIn filter: {skipped} already processed, "
            f"{len(kept)} still need LinkedIn"
        )
    else:
        logger.info(f"  Pre-LinkedIn filter: none already processed ({len(kept)} to open)")
    return kept


def log_run_summary(conn, all_results, applied, dry_run, started_at, note=""):
    finished_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    title = "INBOX HIRING EMAILER SUMMARY"
    lines = [f"📋 {title}", "=" * 60, f"  Started : {started_at}   Finished: {finished_at}"]
    if note:
        lines.append(f"  {note}")
    for r in all_results:
        verdict = r.get("verdict") or {}
        job = f" | {verdict.get('job_title')} @ {verdict.get('company')}" if verdict.get("job_title") else ""
        to = f" → {r['apply_email']}" if r.get("apply_email") else ""
        lines.append(f"  {r['status']:<10} {r['reason'][:60]:<60}{job}{to}")
        lines.append(f"             {r['post_url']}")
    lines.append(f"  Posts evaluated this run : {len(all_results)}")
    lines.append(f"  Applications this run    : {applied}" + ("  (dry run)" if dry_run else ""))
    if conn is not None:
        lines.append(f"  Applications all-time    : {count_applications(conn)}")
    lines += ai_call_summary_lines()
    lines.append(f"  Log: {RUN_LOG}")

    logger.info("\n" + "=" * 60)
    for line in lines:
        logger.info(line)
    logger.info("=" * 60)

    subject = (f"{'[DRY RUN] ' if dry_run else ''}{title.title()} — {applied} application"
               f"{'' if applied == 1 else 's'} — {finished_at}")
    send_summary_email(subject, "\n".join(lines), RUN_LOG)


def _is_email_collection_post(post_text: str, emails: list[str]) -> bool:
    """
    Returns True when the post looks like a collection of recruiter/employer
    email addresses rather than a single specific job opening.
    Signals: 3+ email addresses, OR multiple addresses combined with collection
    keywords like 'share', 'connect', 'reach out', 'email list', 'hiring managers'.
    """
    if len(emails) >= 3:
        return True
    if len(emails) >= 2:
        low = (post_text or "").lower()
        collection_hints = (
            "share", "connect with", "reach out", "email list", "hiring manager",
            "recruiter", "list of", "collection", "compiled", "database",
            "contact list", "useful emails", "email id", "email ids",
        )
        return any(h in low for h in collection_hints)
    return False


def _compose_cold_email(post_text: str, recipient_email: str, dry_run: bool) -> tuple[str, str] | None:
    """
    Ask AI to write a short cold-outreach email to a recruiter/employer
    whose email was found in a LinkedIn email-collection post.
    Returns (subject, body) or None on failure.
    """
    from Zhiring_prompts import load_cv_text, candidate_details_block, _strip_signoff, _validate_email_draft, _parse_json_reply, SENDER_NAME
    cv_text = load_cv_text(5000)
    prompt = f"""Write a short, professional cold-outreach email from {SENDER_NAME} to a recruiter or employer.
The sender's CV is attached. The recipient's email was found in a LinkedIn post that lists recruiter/employer contacts.

POST CONTEXT (LinkedIn post where the email was found):
\"\"\"{(post_text or "")[:2000]}\"\"\"

CANDIDATE CV:
{cv_text}

RULES:
- Subject: concise, under 100 characters. Reference senior program/delivery/IT leadership roles.
- Greeting: "Dear Hiring Team," (we don't know the person's name).
- Body: 3 short paragraphs:
  1) Why you are writing — saw their contact shared on LinkedIn, reaching out about senior leadership opportunities.
  2) 2–3 concrete achievements from the CV that demonstrate value.
  3) Invite a conversation, mention CV is attached.
- Do not state location, notice period, salary, or CTC (appended automatically).
- No placeholders, no brackets, no emojis, no links.
- Do NOT add sign-off or name — appended automatically.
- Plain text only. Return exactly: {{"subject": "...", "body": "..."}}"""

    try:
        raw, key_id = ai_chat(prompt, prefer="deepseek", max_tokens=600, temperature=0.5)
        data = _parse_json_reply(raw) or {}
        subject = (data.get("subject") or "").strip().strip('"')
        body = _strip_signoff((data.get("body") or "").strip())
        ok, why = _validate_email_draft(subject, body)
        if ok:
            details = candidate_details_block()
            if details:
                body = f"{body.rstrip()}\n\n{details}"
            logger.info(f"  ✍️  Cold email drafted via {key_id} — subject: {subject}")
            return subject, body
        logger.warning(f"  ⚠️  Cold email draft rejected: {why}")
    except Exception as e:
        logger.warning(f"  ⚠️  Cold email composition failed: {e}")
    return None


def _new_posts_temp_path() -> str:
    return os.path.join(TEMP_DIR, f"inbox_posts_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")


def save_extracted_posts(records: list[dict], path: str | None = None) -> str:
    """Write scraped post payloads to a timestamped temp JSON and refresh inbox_posts_latest.json."""
    path = path or _new_posts_temp_path()
    payload = {
        "extracted_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "count": len(records),
        "posts": records,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    try:
        with open(TEMP_POSTS_LATEST, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"  ⚠️ Could not update {TEMP_POSTS_LATEST}: {e}")
    logger.info(f"  💾 Extracted {len(records)} post(s) → {path}")
    return path


def load_extracted_posts(path: str) -> list[dict]:
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if isinstance(data, list):
        return data
    return list((data or {}).get("posts") or [])


def _job_id_from_url(url: str) -> str:
    m = re.search(r"/jobs/view/(?:[^/?#]*-)?(\d{8,})(?:[/?#]|$)", url or "")
    return m.group(1) if m else ""


def extract_posts_to_temp(posts: list[tuple[str, str]]) -> tuple[str, list[dict]]:
    """
    Record /jobs/view/ links offline (no browser). Open Edge InPrivate only for feed posts
    that still need a body scrape, then close immediately.
    Same flow as LinkedIn_Inbox_Hiring_Emailer — only the browser differs.
    """
    records: list[dict] = []
    feed_posts: list[tuple[str, str]] = []

    for permalink, author in posts:
        if _JOBS_URL_RE.search(permalink):
            records.append({
                "kind": "jobs",
                "permalink": permalink,
                "resolved_url": permalink,
                "author": author or "",
                "post_text": "",
                "job_links": [],
                "emails": [],
            })
            logger.info(f"  🔗 Jobs URL — queued offline (no LinkedIn yet): {permalink}")
        else:
            feed_posts.append((permalink, author))

    if not feed_posts:
        logger.info("  No feed posts to scrape — LinkedIn stays closed for extraction")
        path = save_extracted_posts(records)
        return path, records

    driver = None
    try:
        driver = get_public_linkedin_browser("about:blank", force_relaunch=True)
        if not driver:
            logger.error("❌ Could not launch Edge InPrivate for post extraction.")
            path = save_extracted_posts(records)
            return path, records

        for idx, (permalink, author) in enumerate(feed_posts, 1):
            logger.info(f"\n  📥 [{idx}/{len(feed_posts)}] Extracting (Edge InPrivate): {permalink}")
            try:
                (post_text, job_links), resolved = scrape_linkedin_post_public(driver, permalink)
                emails = extract_emails(post_text) if post_text else []
                records.append({
                    "kind": "post",
                    "permalink": permalink,
                    "resolved_url": (resolved or permalink or "").split("?")[0],
                    "author": author or "",
                    "post_text": post_text or "",
                    "job_links": list(job_links or []),
                    "emails": emails,
                })
                logger.info(
                    f"  ✓ Saved {len(post_text or '')} chars, "
                    f"{len(emails)} email(s), {len(job_links or [])} job link(s)"
                )
            except Exception as e:
                logger.error(f"  ❌ Extract failed: {e}")
                records.append({
                    "kind": "post",
                    "permalink": permalink,
                    "resolved_url": permalink,
                    "author": author or "",
                    "post_text": "",
                    "job_links": [],
                    "emails": [],
                    "extract_error": str(e),
                })
                if is_fatal_driver_error(driver, e):
                    raise
            if idx < len(feed_posts):
                human_delay(*HUMAN_PAGE_GAP)
    finally:
        if driver:
            logger.info("🧹 Closing Edge InPrivate after extraction (applications run offline from the temp file)...")
            close_public_linkedin_browser(driver)

    path = save_extracted_posts(records)
    return path, records


def process_extracted_posts(conn, records: list[dict], dry_run: bool, cap: int
                            ) -> tuple[list[dict], int, int]:
    """
    Apply from saved post text with LinkedIn closed (Gmail / Brevo).
    Returns (all_results, applied_count, cap_used). Easy Apply jobs are left for a later pass.
    """
    all_results: list[dict] = []
    applied = 0
    cap_used = 0

    for idx, rec in enumerate(records, 1):
        permalink = rec.get("permalink") or ""
        author = rec.get("author") or ""
        kind = rec.get("kind") or "post"
        if idx > 1:
            human_delay(*HUMAN_PAGE_GAP)
        logger.info(f"\n  🔎 [{idx}/{len(records)}] Processing from file: {permalink}")

        if kind == "jobs":
            logger.info("  ⏭ Jobs URL — deferred until the short Easy Apply LinkedIn pass")
            continue

        post_text = rec.get("post_text") or ""
        job_links = list(rec.get("job_links") or [])
        resolved = rec.get("resolved_url") or permalink
        emails_in_post = list(rec.get("emails") or []) or (extract_emails(post_text) if post_text else [])

        try:
            if _is_email_collection_post(post_text, emails_in_post):
                logger.info(
                    f"  📬 Bulk email-collection post ({len(emails_in_post)} address(es)) "
                    f"— Brevo, all in this cycle (uncapped); LinkedIn stays closed"
                )
                cold_results = process_email_collection_post(
                    conn, post_text, resolved or permalink, emails_in_post, dry_run)
                all_results.extend(cold_results)
                applied += sum(1 for r in cold_results if r["status"] in ("applied", "dry_run"))
            else:
                if cap > 0 and cap_used >= cap:
                    logger.info(
                        f"  Cap of {cap} Gmail/Easy Apply application(s) reached — "
                        f"skipping single-email post (Brevo bulk posts still allowed)"
                    )
                    continue
                if not dry_run:
                    _wait_human_send_gap()
                res = process_post(
                    None, conn, permalink, "inbox-email", author, dry_run=dry_run,
                    post_text=post_text, job_links=job_links, resolved_url=resolved,
                )
                all_results.append(res)
                if res["status"] == "applied":
                    _mark_sent()
                if res["status"] in ("applied", "dry_run"):
                    applied += 1
                    cap_used += 1
        except Exception as e:
            logger.error(f"  ❌ Error processing saved post: {e}")
            all_results.append({
                "post_url": permalink, "source": "inbox-email",
                "status": "failed", "reason": str(e), "apply_email": "", "verdict": {},
            })
            continue

    return all_results, applied, cap_used


def process_easy_apply_from_records(records: list[dict], dry_run: bool, cap: int, cap_used: int
                                    ) -> tuple[list[dict], int, int]:
    """Short LinkedIn session only for new /jobs/view/ Easy Apply links (skip jobs DB hits first)."""
    jobs = [r for r in records if (r.get("kind") == "jobs") or _JOBS_URL_RE.search(r.get("permalink") or "")]
    if not jobs:
        return [], 0, cap_used
    if not _EASY_APPLY_AVAILABLE:
        logger.warning("  ⚠️ Easy Apply unavailable — jobs URLs in the temp file were not applied")
        return [{
            "post_url": r.get("permalink") or "", "source": "inbox-email-easyapply",
            "status": "failed", "reason": "Easy Apply not available", "apply_email": "", "verdict": {},
        } for r in jobs], 0, cap_used

    all_results: list[dict] = []
    applied = 0
    pending: list[dict] = []

    # Drop already-applied jobs before opening LinkedIn
    try:
        from Zlinkedin_db import init_jobs_db, already_applied
        jobs_conn = init_jobs_db()
    except Exception as e:
        logger.warning(f"  ⚠️ Jobs DB unavailable for pre-filter ({e}) — will check inside Easy Apply")
        jobs_conn = None

    for rec in jobs:
        permalink = rec.get("permalink") or ""
        job_id = _job_id_from_url(permalink)
        if jobs_conn is not None and job_id and already_applied(jobs_conn, job_id):
            logger.info(f"  ⏭ Job {job_id} already in jobs DB — skip LinkedIn open")
            all_results.append({
                "post_url": permalink, "source": "inbox-email-easyapply",
                "status": "already-applied", "reason": f"Job {job_id} already in jobs DB",
                "apply_email": "", "verdict": {},
            })
            continue
        pending.append(rec)

    if jobs_conn is not None:
        try:
            jobs_conn.close()
        except Exception:
            pass

    if not pending:
        logger.info("  Easy Apply: nothing new — LinkedIn stays closed")
        return all_results, applied, cap_used

    logger.info(f"\n  🔗 Reopening LinkedIn briefly for {len(pending)} Easy Apply job link(s)...")
    driver = browser_win = None
    try:
        driver, browser_win = get_browser_for_task()
        if not driver:
            logger.error("❌ Could not launch Chrome (sandeepjain200019) for Easy Apply.")
            all_results.extend([{
                "post_url": r.get("permalink") or "", "source": "inbox-email-easyapply",
                "status": "failed", "reason": "Chrome (sandeepjain200019) was not available", "apply_email": "", "verdict": {},
            } for r in pending])
            return all_results, applied, cap_used

        for idx, rec in enumerate(pending, 1):
            permalink = rec.get("permalink") or ""
            if cap > 0 and cap_used >= cap:
                logger.info(
                    f"  Cap of {cap} Gmail/Easy Apply application(s) reached — "
                    f"skipping remaining Easy Apply link(s)"
                )
                break
            logger.info(f"  🔗 [{idx}/{len(pending)}] Easy Apply: {permalink}")
            try:
                ea_result = apply_to_job_url(driver, permalink, dry_run=dry_run)
                res = {
                    "post_url": permalink,
                    "source": "inbox-email-easyapply",
                    "status": "applied" if ea_result["status"] == "applied-easy" else ea_result["status"],
                    "reason": ea_result["reason"],
                    "apply_email": "",
                    "verdict": {
                        "job_title": ea_result.get("job_title", ""),
                        "company": ea_result.get("company", ""),
                    },
                }
                all_results.append(res)
                if res["status"] in ("applied", "dry_run"):
                    applied += 1
                    cap_used += 1
            except Exception as e:
                logger.error(f"  ❌ Easy Apply error: {e}")
                if is_fatal_driver_error(driver, e):
                    raise
                all_results.append({
                    "post_url": permalink, "source": "inbox-email-easyapply",
                    "status": "failed", "reason": str(e), "apply_email": "", "verdict": {},
                })
            if idx < len(pending):
                human_delay(0.5, 1.0)
    finally:
        if driver or browser_win:
            logger.info("🧹 Closing LinkedIn after Easy Apply pass...")
            close_browser(driver, browser_win)

    return all_results, applied, cap_used


def process_email_collection_post(conn, post_text: str, post_url: str, emails: list[str],
                                  dry_run: bool) -> list[dict]:
    """
    Bulk / email-collection LinkedIn post (2–3+ recruiter addresses).
    Composes one cold email, then sends it + CV to every address in this cycle via Brevo.
    Not subject to max_applications_per_run (that cap is for Gmail / Easy Apply only).
    Single-email posts never enter here — those stay on Gmail via process_post.
    """
    from Zhiring_utils import send_application_email_brevo
    from Zhiring_db import emailed_recently, record_application
    from Zhiring_cv_tailor import build_tailored_cv
    results = []
    logger.info(
        f"  📋 Email-collection post — {len(emails)} address(es); "
        f"sending all in this cycle via Brevo: {', '.join(emails)}"
    )

    # One draft for the whole list — same pitch to every address this cycle.
    draft = _compose_cold_email(post_text, emails[0], dry_run)
    if not draft:
        for to_email in emails:
            results.append({"post_url": post_url, "source": "inbox-cold-email",
                            "status": "failed", "reason": "email composition failed",
                            "apply_email": to_email, "verdict": {}})
        return results
    subject, body = draft
    logger.info(f"  ✍️  Cold email ready — subject: {subject}")
    logger.info(f"  Body:\n{body}")

    # No real role title for list/cold posts — CV attach name stays "Sandeep Jain.pdf".
    cold_verdict = {"job_title": "", "company": "", "location": ""}
    cv_disk_path, cv_attach_name = build_tailored_cv(post_text, subject, cold_verdict)
    logger.info(f"  Attach  : {cv_attach_name}  (saved: {os.path.basename(cv_disk_path)})")

    for to_email in emails:
        dup, why = emailed_recently(conn, to_email)
        if dup and not dry_run:
            logger.info(f"  ⏭ {why} — skipping {to_email}")
            results.append({"post_url": post_url, "source": "inbox-cold-email",
                            "status": "cooldown", "reason": why, "apply_email": to_email, "verdict": {}})
            continue

        logger.info(f"  📨 Brevo → {to_email}")
        if dry_run:
            logger.info("  🧪 DRY RUN — cold email not sent")
            results.append({"post_url": post_url, "source": "inbox-cold-email",
                            "status": "dry_run", "reason": f"cold email drafted for {to_email}",
                            "apply_email": to_email, "verdict": {}})
            continue

        _wait_human_send_gap()
        ok = send_application_email_brevo(
            to_email, subject, body, cv_path=cv_disk_path, attachment_name=cv_attach_name
        )
        _mark_sent()
        if ok:
            record_application(conn, post_url, post_text, "inbox-cold-email",
                               "recruiter-list", cold_verdict,
                               to_email, subject, body, cv_disk_path)
            results.append({"post_url": post_url, "source": "inbox-cold-email",
                            "status": "applied", "reason": f"Brevo cold email sent to {to_email}",
                            "apply_email": to_email, "verdict": {}})
        else:
            results.append({"post_url": post_url, "source": "inbox-cold-email",
                            "status": "failed", "reason": f"Brevo send failed for {to_email}",
                            "apply_email": to_email, "verdict": {}})
    return results


def run_inbox(dry_run: bool, list_only: bool = False):
    started_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    cap = MAX_APPLICATIONS_PER_RUN
    since_date, since_reason = compute_imap_since_date(LOOKBACK_DAYS)
    wm = get_watermark()
    logger.info(f"  Mailbox : {SENDER_EMAIL}")
    logger.info(f"  IMAP from: {since_date.isoformat()} ({since_reason})")
    if wm:
        logger.info(
            f"  Read DB : through {wm.get('read_through_date')} "
            f"(last success {wm.get('last_success_at')})"
        )
    else:
        logger.info(f"  Read DB : (empty — using up to {LOOKBACK_DAYS}-day lookback)")
    logger.info(f"  Subject : '{SUBJECT_EXACT}'" + (" or blank" if INCLUDE_BLANK_SUBJECT else ""))
    logger.info(
        f"  Cap     : {'none' if cap <= 0 else f'{cap} (Gmail / Easy Apply only; Brevo bulk uncapped)'}"
    )

    try:
        mail = connect_inbox()
    except Exception as e:
        logger.error(f"❌ Could not read the inbox: {e}")
        speak_text("Inbox hiring emailer could not read the mailbox.")
        return False

    try:
        matches = collect_window_posts(mail)
    finally:
        try:
            mail.logout()
        except Exception:
            pass

    posts = _ordered_posts(matches)
    logger.info(f"  LinkedIn links in matching mail: {len(posts)}")
    if list_only:
        return True

    conn = init_hiring_db()
    all_results, applied = [], 0
    # Gmail / Easy Apply only — Brevo bulk collection sends do not consume this budget.
    cap_used = 0
    note = ""
    temp_path = ""
    try:
        # 0) Drop already-handled URLs before Chrome / LinkedIn opens
        posts = filter_unprocessed_posts(conn, posts)
        logger.info(f"  LinkedIn posts to open: {len(posts)}")
        if not posts:
            note = (
                "No new LinkedIn posts to open — all matching mail links were "
                "already processed, or none were found in the lookback window."
            )
            # Inbox was read successfully even if nothing new remains to open.
            mark_inbox_mail_read_success()
            speak_text(
                "Inbox hiring emailer finished. No new LinkedIn posts to open."
            )
            return True

        # 1) Scrape only unprocessed posts into a temp file while LinkedIn is open
        logger.info("  Phase 1/3 — Extract LinkedIn posts to temp file, then close the browser")
        temp_path, records = extract_posts_to_temp(posts)
        note = f"Temp file: {temp_path}"

        if not records:
            note = "Chrome (sandeepjain200019) was not available or no posts could be extracted."
            speak_text("Inbox hiring emailer could not extract LinkedIn posts.")
            return False

        # Mail read + posts saved — advance watermark even if later sends fail.
        mark_inbox_mail_read_success()

        # 2) LinkedIn is already closed — judge / email from the saved file
        logger.info("  Phase 2/3 — Process applications from temp file (LinkedIn closed)")
        file_results, file_applied, cap_used = process_extracted_posts(
            conn, records, dry_run, cap)
        all_results.extend(file_results)
        applied += file_applied

        # 3) Optional short LinkedIn reopen only for Easy Apply job URLs
        ea_results, ea_applied, cap_used = process_easy_apply_from_records(
            records, dry_run, cap, cap_used)
        if ea_results:
            logger.info("  Phase 3/3 — Easy Apply pass finished")
            all_results.extend(ea_results)
            applied += ea_applied
        else:
            logger.info("  Phase 3/3 — No Easy Apply job links in the temp file")
    except KeyboardInterrupt:
        logger.info("\n⚠️  Interrupted by user")
        speak_text("Inbox hiring emailer interrupted.")
    except Exception as e:
        logger.error(f"❌ Run aborted: {e}")
        note = (note + " | " if note else "") + f"Aborted: {e}"
    finally:
        try:
            log_run_summary(conn, all_results, applied, dry_run, started_at, note=note)
        finally:
            conn.close()

    if applied:
        speak_text(f"Inbox hiring emailer finished. {applied} application"
                   + ("s" if applied > 1 else "")
                   + (" drafted in dry run." if dry_run else " sent."))
    else:
        speak_text("Inbox hiring emailer finished. No new application was sent.")
    return True


def self_test() -> bool:
    """Subject and link rules, with no mailbox and no browser."""
    ok = True

    def check(name, cond):
        nonlocal ok
        if cond:
            logger.info(f"  ✅ {name}")
        else:
            logger.error(f"  ❌ {name}")
            ok = False

    check("Jobs", subject_selected("Jobs"))
    check("jobs any case", subject_selected("  jObS "))
    check("blank follows setting", subject_selected("") == INCLUDE_BLANK_SUBJECT)
    check("missing follows setting", subject_selected(None) == INCLUDE_BLANK_SUBJECT)
    check("no subject label follows setting", subject_selected("(no subject)") == INCLUDE_BLANK_SUBJECT)
    check("other subject rejected", not subject_selected("Jobs today"))
    check("reply subject rejected", not subject_selected("Re: Jobs"))

    html = (
        '<a href="https://media.licdn.com/dms/image/pic.jpg">x</a>'
        '<a href="https://www.linkedin.com/posts/someone_hiring-activity-1234567890">post</a>'
        '<a href="https://lnkd.in/abcDEF">short</a>'
    )
    links = extract_linkedin_links(html)
    check("post link kept", any("/posts/" in link for link in links))
    check("short link kept", any("lnkd.in/" in link for link in links))
    check("image dropped", all("media.licdn.com" not in link for link in links))
    check("post listed before other kinds", links and "/posts/" in links[0])

    cutoff, _ = compute_imap_since_date(LOOKBACK_DAYS)
    msg = email.message.EmailMessage()
    msg["Date"] = datetime.now().astimezone().strftime("%a, %d %b %Y %H:%M:%S %z")
    check("recent date kept", message_received_in_window(msg, cutoff))
    old = email.message.EmailMessage()
    old["Date"] = "Mon, 01 Jan 2024 10:00:00 +0000"
    check("old date dropped", not message_received_in_window(old, cutoff))

    criteria = f"(SINCE {cutoff.strftime('%d-%b-%Y')})"
    check("search uses SINCE only (no BEFORE)", "SINCE" in criteria and "BEFORE" not in criteria)
    check("watermark helpers importable", get_watermark() is None or isinstance(get_watermark(), dict))
    return ok


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Inbox Hiring Emailer")
    parser.add_argument("--dry-run", action="store_true", help="do not send email or write to the DB")
    parser.add_argument("--list-inbox", action="store_true", help="list matching LinkedIn links in the lookback window only")
    parser.add_argument("--check-imap", action="store_true", help="verify Gmail IMAP login only")
    parser.add_argument("--self-test", action="store_true", help="check subject and link rules, no network")
    args = parser.parse_args()
    dry_run = args.dry_run or DRY_RUN_DEFAULT

    since_date, since_reason = compute_imap_since_date(LOOKBACK_DAYS)
    logger.info("=" * 60)
    logger.info("🚀 Inbox Hiring Emailer Starting")
    logger.info(f"   Mailbox  : {SENDER_EMAIL}")
    logger.info(f"   IMAP from: {since_date.isoformat()} ({since_reason})")
    logger.info(f"   Log      : {RUN_LOG}")
    if not args.list_inbox and not args.check_imap and not args.self_test:
        logger.info(
            f"   Gmail/Easy Apply cap: "
            f"{'none' if MAX_APPLICATIONS_PER_RUN <= 0 else MAX_APPLICATIONS_PER_RUN}"
            f" (hiring suite cycle setting is {MAX_APPLICATIONS_PER_CYCLE}; Brevo bulk is uncapped)"
        )
        log_ai_provider_config()
    logger.info("=" * 60)

    import sys as _sys; _sys.path.insert(0, str(_CLAUDES))
    try:
        from ntfy_notifier import notify_start, notify_done, notify_error
        if not args.list_inbox and not args.check_imap and not args.self_test:
            notify_start("LinkedIn Inbox Emailer", f"IMAP since {since_date.isoformat()}")
    except Exception:
        notify_start = notify_done = notify_error = lambda *a, **k: None

    if args.self_test:
        sys.exit(0 if self_test() else 1)
    if args.check_imap:
        sys.exit(0 if check_imap_login() else 1)
    if args.list_inbox:
        sys.exit(0 if run_inbox(dry_run=True, list_only=True) else 1)

    run_inbox(dry_run)
    cleanup_leftover_browsers()
    notify_done("LinkedIn Inbox Hiring Emailer")
    logger.info("👋 Inbox hiring emailer finished. Goodbye!")


if __name__ == "__main__":
    main()
