#!/usr/bin/env python3
"""Elastic Email verification helpers (single by default; optional bulk CSV).

Verification results are stored in a shared SQLite cache so every campaign
(colleges, India employers, GCC/international, regional) can skip re-verifying
addresses already checked:

  elasticmail/shared_email_verify.db  (table: email_verify_cache)

Disable cache:  ELASTIC_VERIFY_CACHE=0
Force refresh:  ELASTIC_VERIFY_REFRESH=1
"""

from __future__ import annotations

import io
import os
import sqlite3
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import requests

ELASTIC_VERIFY_BASE = "https://api.elasticemail.com/v4/verifications"
# Only send addresses Elastic Email marks Valid (reduces bounce risk).
SENDABLE_VERIFY_RESULTS = frozenset({"Valid"})
DEFAULT_VERIFY_CHUNK = 1000

# Bulk CSV upload has been returning HTTP 400 ("missing email column").
# Default to single-verify. Set ELASTIC_VERIFY_MODE=bulk to try bulk first
# (with a proper email header); still falls back to single on failure.
DEFAULT_VERIFY_MODE = (os.environ.get("ELASTIC_VERIFY_MODE") or "single").strip().lower()

# Shared cache next to this module (works for root + copied local modules).
_MODULE_DIR = Path(__file__).resolve().parent
# Prefer elasticmail root when this file is a per-campaign copy.
if (_MODULE_DIR / "do_not_email.py").is_file():
    ELASTICMAIL_ROOT = _MODULE_DIR
elif (_MODULE_DIR.parent / "do_not_email.py").is_file():
    ELASTICMAIL_ROOT = _MODULE_DIR.parent
elif (_MODULE_DIR.parent.parent / "do_not_email.py").is_file():
    ELASTICMAIL_ROOT = _MODULE_DIR.parent.parent
else:
    ELASTICMAIL_ROOT = _MODULE_DIR

DEFAULT_VERIFY_CACHE_DB = ELASTICMAIL_ROOT / "shared_email_verify.db"

# Do not persist inconclusive results — retry next time.
_UNCACHED_RESULTS = frozenset({"", "unknown", "error", "none"})


def _cache_enabled() -> bool:
    if (os.environ.get("ELASTIC_VERIFY_REFRESH") or "").strip() in {"1", "true", "yes"}:
        return False
    flag = (os.environ.get("ELASTIC_VERIFY_CACHE") or "1").strip().lower()
    return flag not in {"0", "false", "no", "off"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def resolve_verify_cache_db(path=None) -> Path:
    return Path(path) if path else DEFAULT_VERIFY_CACHE_DB


def init_verify_cache_db(db_path=None) -> Path:
    path = resolve_verify_cache_db(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS email_verify_cache (
            email TEXT PRIMARY KEY,
            result TEXT NOT NULL,
            source TEXT,
            verified_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_email_verify_result "
        "ON email_verify_cache(result)"
    )
    conn.commit()
    conn.close()
    return path


def _normalize_email(raw: str) -> str:
    return (raw or "").strip().lower()


def _should_store_result(result: str) -> bool:
    return (result or "").strip().lower() not in _UNCACHED_RESULTS


def lookup_cached_results(emails, db_path=None) -> dict:
    """Return {email: result} for addresses already in the shared cache."""
    wanted = [_normalize_email(e) for e in emails]
    wanted = [e for e in wanted if e and "@" in e]
    if not wanted:
        return {}
    path = init_verify_cache_db(db_path)
    conn = sqlite3.connect(str(path))
    out = {}
    try:
        # Chunk IN clause for large lists
        chunk = 500
        for i in range(0, len(wanted), chunk):
            part = wanted[i : i + chunk]
            placeholders = ",".join("?" * len(part))
            rows = conn.execute(
                f"SELECT email, result FROM email_verify_cache "
                f"WHERE email IN ({placeholders})",
                part,
            )
            for email, result in rows:
                if email and result:
                    out[email] = result
    finally:
        conn.close()
    return out


def store_verify_results(results: dict, *, source: str = "elastic", db_path=None) -> int:
    """Upsert verification results. Returns number of rows written."""
    if not results:
        return 0
    path = init_verify_cache_db(db_path)
    now = _utc_now()
    conn = sqlite3.connect(str(path))
    written = 0
    try:
        for raw_email, raw_result in results.items():
            email = _normalize_email(raw_email)
            result = (raw_result or "").strip() or "Unknown"
            if not email or "@" not in email or not _should_store_result(result):
                continue
            conn.execute(
                """
                INSERT INTO email_verify_cache (email, result, source, verified_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(email) DO UPDATE SET
                    result = excluded.result,
                    source = excluded.source,
                    updated_at = excluded.updated_at
                """,
                (email, result, source, now, now),
            )
            written += 1
        conn.commit()
    finally:
        conn.close()
    return written


def _headers(api_key):
    return {"X-ElasticEmail-ApiKey": api_key, "Accept": "application/json"}


def verify_email_single(api_key, email, timeout=60):
    """POST /verifications/{email} -> EmailValidationResult dict."""
    enc = urllib.parse.quote(email.strip(), safe="")
    resp = requests.post(
        f"{ELASTIC_VERIFY_BASE}/{enc}",
        headers=_headers(api_key),
        timeout=timeout,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Verify HTTP {resp.status_code}: {resp.text}")
    return resp.json() if resp.text else {}


def verify_emails_bulk(
    api_key,
    emails,
    poll_seconds=5,
    timeout_seconds=900,
    log_fn=None,
    mode=None,
    use_cache=None,
):
    """
    Verify emails. Returns dict: lowercased email -> result status string.

    Uses shared_email_verify.db when cache is enabled (default): cached hits
    skip the Elastic API; new results are stored for all future campaigns.

    mode:
      - "single" (default): one API call per address
      - "bulk": CSV upload; falls back to single if upload/poll fails
    Override with ELASTIC_VERIFY_MODE=bulk|single.
    """
    log = log_fn or (lambda *_a, **_k: None)
    cleaned = []
    seen = set()
    for raw in emails:
        e = _normalize_email(raw)
        if not e or "@" not in e or e in seen:
            continue
        seen.add(e)
        cleaned.append(e)
    if not cleaned:
        return {}

    cache_on = _cache_enabled() if use_cache is None else bool(use_cache)
    results = {}
    to_check = cleaned

    if cache_on:
        cached = lookup_cached_results(cleaned)
        if cached:
            results.update(cached)
            to_check = [e for e in cleaned if e not in cached]
            log(
                f"[Verify] Cache hit {len(cached)}/{len(cleaned)}; "
                f"API check {len(to_check)}"
            )
        else:
            log(f"[Verify] Cache empty for this batch; API check {len(to_check)}")

    if not to_check:
        return results

    use_mode = (mode or DEFAULT_VERIFY_MODE or "single").strip().lower()
    if use_mode != "bulk":
        log(f"[Verify] Single-verify {len(to_check)} emails...")
        fresh = _verify_singly(api_key, to_check, log)
    else:
        try:
            fresh = _verify_bulk_csv(
                api_key, to_check, poll_seconds, timeout_seconds, log
            )
        except Exception as exc:
            log(f"[Verify] Bulk verify failed ({exc}); falling back to single verify")
            fresh = _verify_singly(api_key, to_check, log)

    results.update(fresh)

    if cache_on and fresh:
        source = "elastic_bulk" if use_mode == "bulk" else "elastic_single"
        written = store_verify_results(fresh, source=source)
        if written:
            log(f"[Verify] Cached {written} new result(s) → {DEFAULT_VERIFY_CACHE_DB.name}")

    return results


def _verify_bulk_csv(api_key, emails, poll_seconds, timeout_seconds, log):
    # Elastic expects a CSV with an email column header.
    csv_body = "email\n" + "\n".join(emails)
    files = {
        "file": ("emails.csv", io.BytesIO(csv_body.encode("utf-8")), "text/csv"),
    }
    resp = requests.post(
        f"{ELASTIC_VERIFY_BASE}/files",
        headers={"X-ElasticEmail-ApiKey": api_key, "Accept": "application/json"},
        files=files,
        timeout=120,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Upload HTTP {resp.status_code}: {resp.text}")
    meta = resp.json() if resp.text else {}
    file_id = (
        meta.get("VerificationID")
        or meta.get("verificationID")
        or meta.get("Id")
        or meta.get("id")
    )
    if not file_id:
        raise RuntimeError(f"No VerificationID in upload response: {meta}")

    start = requests.post(
        f"{ELASTIC_VERIFY_BASE}/files/{file_id}/verification",
        headers=_headers(api_key),
        timeout=60,
    )
    if start.status_code >= 400:
        raise RuntimeError(f"Start verify HTTP {start.status_code}: {start.text}")

    log(f"[Verify] Bulk job {file_id} started for {len(emails)} emails; polling...")
    deadline = time.time() + timeout_seconds
    details = {}
    while time.time() < deadline:
        poll = requests.get(
            f"{ELASTIC_VERIFY_BASE}/files/{file_id}/result",
            headers=_headers(api_key),
            params={"limit": max(len(emails), 1000), "offset": 0},
            timeout=60,
        )
        if poll.status_code >= 400:
            raise RuntimeError(f"Result HTTP {poll.status_code}: {poll.text}")
        details = poll.json() if poll.text else {}
        status = (
            details.get("VerificationStatus")
            or details.get("verificationStatus")
            or ""
        )
        if status in ("Ready", "Verified"):
            break
        if status == "Error":
            raise RuntimeError(f"Bulk verification Error: {details}")
        time.sleep(max(1, int(poll_seconds)))
    else:
        raise RuntimeError(
            f"Bulk verification timed out after {timeout_seconds}s "
            f"(last status={details.get('VerificationStatus')})"
        )

    results = {}
    for item in details.get("VerificationResult") or details.get("verificationResult") or []:
        email = (item.get("Email") or item.get("email") or "").strip().lower()
        result = (item.get("Result") or item.get("result") or "Unknown").strip()
        if email:
            results[email] = result or "Unknown"

    for e in emails:
        results.setdefault(e, "Unknown")
    valid = sum(1 for v in results.values() if v == "Valid")
    invalid = sum(1 for v in results.values() if v == "Invalid")
    other = len(results) - valid - invalid
    log(f"[Verify] Bulk done: Valid={valid} Invalid={invalid} other={other}")
    return results


class VerifyQuotaError(RuntimeError):
    """Elastic refused verification for the account (plan/contacts limit)."""


_QUOTA_MARKERS = ("not_enough_contacts", "contacts limit is too low", "upgrade your plan")


def _verify_singly(api_key, emails, log):
    results = {}
    for i, email in enumerate(emails, start=1):
        try:
            data = verify_email_single(api_key, email)
        except Exception as exc:
            if any(m in str(exc).lower() for m in _QUOTA_MARKERS):
                raise VerifyQuotaError(str(exc)) from exc
            log(f"[Verify] Single failed for {email}: {exc}")
            results[email] = "Unknown"
            continue
        try:
            result = (
                data.get("Result") or data.get("result") or "Unknown"
            ).strip() or "Unknown"
            score = data.get("PredictedScore")
            if result == "Unknown" and isinstance(score, (int, float)):
                # Keep Elastic's predicted score, e.g. "Unknown:0.7744".
                result = f"Unknown:{float(score):.4f}"
            results[email] = result
        except Exception as exc:
            log(f"[Verify] Single failed for {email}: {exc}")
            results[email] = "Unknown"
        if i % 50 == 0:
            log(f"[Verify] Single progress {i}/{len(emails)}")
        time.sleep(0.05)
    return results


def is_sendable_verify_result(result):
    return (result or "").strip() in SENDABLE_VERIFY_RESULTS


GMAIL_DOMAINS = frozenset({"gmail.com", "googlemail.com"})


def unknown_predicted_score(result):
    """Return score from "Unknown:0.7744", else None."""
    text = (result or "").strip()
    if not text.startswith("Unknown:"):
        return None
    try:
        return float(text.split(":", 1)[1])
    except ValueError:
        return None


def is_sendable_gmail_unknown(email, result, min_score):
    """Gmail cannot be mailbox-checked; accept Unknown when predicted score is high."""
    if min_score is None:
        return False
    domain = (email or "").strip().lower().rpartition("@")[2]
    if domain not in GMAIL_DOMAINS:
        return False
    text = (result or "").strip()
    if not text.startswith("Unknown"):
        return False
    if float(min_score) <= 0:
        return True
    score = unknown_predicted_score(text)
    return score is not None and score >= float(min_score)
