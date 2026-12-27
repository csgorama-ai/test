#!/usr/bin/env python3
"""Pull bounce events from Elastic Email into our databases.

Elastic event types:
  Error          -> hard bounce (final): NoMailbox, AccountProblem, DNSProblem, Spam, BlackListed ...
  FailedAttempt  -> soft bounce (Elastic still retrying): GreyListed, Throttled, Timeout ...

Elastic keeps events for about a week; its suppression lists are all-time:
  suppressions/bounces       every address that ever hard-bounced (error code + message)
  suppressions/unsubscribes  people who unsubscribed
  suppressions/complaints    people who marked an email as spam

What it writes:
  shared_do_not_email.db / email_bounces       one row per transaction (hard overrides soft)
  shared_do_not_email.db / email_suppressions  the three suppression lists
  shared_do_not_email.db / do_not_email        hard bounces ('bounce_<Category>' / 'bounce_suppressed'),
                                               blocked in every GCC campaign; unsubscribes and
                                               complaints as exclude_always (never mailed again)
  every campaign tracking DB (email_sent)      column 'bounce' = 'hard:NoMailbox' / 'soft:Throttled'
                                               by message_id (Elastic TransactionID), else
                                               'hard:Suppressed' by email for older sends

  python3 sync_elastic_bounces.py                 # since last sync (first run: 2026-09-01)
  python3 sync_elastic_bounces.py --since 2026-09-15
  python3 sync_elastic_bounces.py --stats

Send scripts call run_bounce_sync() at start-up, so this also runs on every send.
"""

import argparse
import json
import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import requests

from do_not_email import add_email, init_do_not_email_db, normalize_email

ELASTICMAIL_ROOT = Path(__file__).resolve().parent
EVENTS_URL = "https://api.elasticemail.com/v4/events"
PAGE_SIZE = 1000
DEFAULT_SINCE = "2026-09-01"
EVENT_KINDS = {"Error": "hard", "FailedAttempt": "soft"}
SUPPRESSIONS_URL = "https://api.elasticemail.com/v4/suppressions/"
SUPPRESSION_LISTS = ("bounces", "unsubscribes", "complaints")


def load_api_key():
    key = (os.environ.get("ELASTIC_EMAIL_API_KEY") or "").strip()
    if key:
        return key
    for cfg_path in sorted(ELASTICMAIL_ROOT.glob("*/mail_config.json")):
        try:
            key = ((json.loads(cfg_path.read_text(encoding="utf-8")).get("elasticemail") or {})
                   .get("api_key") or "").strip()
        except (OSError, ValueError):
            continue
        if key and not key.startswith("YOUR_"):
            return key
    raise SystemExit("No Elastic Email API key found (ELASTIC_EMAIL_API_KEY or */mail_config.json)")


def init_bounce_tables(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS email_bounces (
            transaction_id TEXT PRIMARY KEY,
            email TEXT,
            msg_id TEXT,
            kind TEXT,
            event_type TEXT,
            category TEXT,
            message TEXT,
            event_date TEXT,
            synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_email_bounces_email ON email_bounces(email)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS email_suppressions (
            email TEXT,
            list TEXT,
            error_code TEXT,
            message TEXT,
            date_updated TEXT,
            synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (email, list)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS elastic_bounce_sync (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            last_event_date TEXT
        )
    """)


def fetch_events(api_key, event_type, since, verbose=True):
    """All events of one type since 'since' (paged)."""
    out, offset = [], 0
    while True:
        r = requests.get(
            EVENTS_URL,
            headers={"X-ElasticEmail-ApiKey": api_key},
            params={"eventTypes": event_type, "from": f"{since}T00:00:00",
                    "limit": PAGE_SIZE, "offset": offset},
            timeout=120,
        )
        r.raise_for_status()
        page = r.json() or []
        out.extend(page)
        if verbose:
            print(f"  [{event_type}] offset {offset}: {len(page)} events")
        if len(page) < PAGE_SIZE:
            return out
        offset += PAGE_SIZE


def fetch_suppressions(api_key, list_name, verbose=True):
    """Whole suppression list (paged); no date filter on Elastic's side."""
    out, offset = [], 0
    while True:
        r = requests.get(
            SUPPRESSIONS_URL + list_name,
            headers={"X-ElasticEmail-ApiKey": api_key},
            params={"limit": PAGE_SIZE, "offset": offset},
            timeout=120,
        )
        r.raise_for_status()
        page = r.json() or []
        out.extend(page)
        if len(page) < PAGE_SIZE:
            if verbose:
                print(f"  [suppressions/{list_name}] {len(out)} addresses")
            return out
        offset += PAGE_SIZE


def tracking_dbs():
    """Every sqlite DB a campaign config points at that has an email_sent table."""
    seen, out = set(), []
    for cfg_path in sorted(ELASTICMAIL_ROOT.rglob("mail_config.json")):
        if "europe_company_scrape" in cfg_path.parts:
            continue
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for raw in ((cfg.get("tracking") or {}).get("path"), (cfg.get("database") or {}).get("path")):
            if not raw:
                continue
            p = Path(raw) if Path(raw).is_absolute() else (cfg_path.parent / raw)
            p = p.resolve()
            if p in seen or not p.exists():
                continue
            seen.add(p)
            try:
                conn = sqlite3.connect(str(p))
                has = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='email_sent'"
                ).fetchone()
                conn.close()
            except sqlite3.Error:
                continue
            if has:
                out.append(p)
    return out


def mark_tracking_db(path, shared_db):
    """Copy email_bounces (hard already overrides soft) onto email_sent.bounce,
    matched by message_id = TransactionID. Returns (hard, soft) rows marked."""
    conn = sqlite3.connect(str(path), timeout=30)
    conn.execute("ATTACH DATABASE ? AS shared", (str(shared_db),))
    hard = soft = 0
    # email_sent plus per-campaign tables (email_sent_campaign_2, ...)
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM main.sqlite_master WHERE type='table' AND (name = 'email_sent' OR name LIKE 'email_sent_campaign_%')"
    )]
    for table in tables:
        cols = {r[1] for r in conn.execute(f"PRAGMA main.table_info({table})")}
        if "message_id" not in cols:
            continue
        if "bounce" not in cols:
            conn.execute(f"ALTER TABLE main.{table} ADD COLUMN bounce TEXT")
        conn.execute(f"""
            UPDATE main.{table}
            SET bounce = (SELECT b.kind || ':' || b.category FROM shared.email_bounces b
                          WHERE b.transaction_id = {table}.message_id)
            WHERE message_id IN (SELECT transaction_id FROM shared.email_bounces)
        """)
        conn.execute(f"""
            UPDATE main.{table} SET bounce = 'hard:Suppressed'
            WHERE bounce IS NULL
              AND LOWER(TRIM(email)) IN (SELECT email FROM shared.email_suppressions WHERE list = 'bounces')
        """)
        conn.commit()
        hard += conn.execute(f"SELECT COUNT(*) FROM main.{table} WHERE bounce LIKE 'hard:%'").fetchone()[0]
        soft += conn.execute(f"SELECT COUNT(*) FROM main.{table} WHERE bounce LIKE 'soft:%'").fetchone()[0]
    conn.execute("DETACH DATABASE shared")
    conn.close()
    return hard, soft


def print_stats(conn):
    print("[Bounces] shared_do_not_email.db / email_bounces")
    for kind, cat, n in conn.execute(
        "SELECT kind, category, COUNT(*) FROM email_bounces GROUP BY kind, category ORDER BY kind, 3 DESC"
    ):
        print(f"  {kind:<5} {cat or '-':<16} {n}")
    last = conn.execute("SELECT last_event_date FROM elastic_bounce_sync WHERE id = 1").fetchone()
    print(f"  last synced event: {last[0] if last else '-'}")
    print("[Suppressions] shared_do_not_email.db / email_suppressions (all-time)")
    for list_name, n, first, latest in conn.execute(
        "SELECT list, COUNT(*), MIN(date_updated), MAX(date_updated) FROM email_suppressions GROUP BY list"
    ):
        print(f"  {list_name:<13} {n:>6}   {(first or '-')[:10]} .. {(latest or '-')[:10]}")


def sync_bounces(since=None, verbose=True) -> dict:
    """Fetch new bounce events, block hard bounces, mark tracking DBs. Returns counts."""
    db = init_do_not_email_db()
    conn = sqlite3.connect(str(db), timeout=30)
    init_bounce_tables(conn)
    conn.commit()
    if not since:
        row = conn.execute("SELECT last_event_date FROM elastic_bounce_sync WHERE id = 1").fetchone()
        since = DEFAULT_SINCE
        if row and row[0]:
            since = (datetime.fromisoformat(row[0][:10]) - timedelta(days=1)).strftime("%Y-%m-%d")
    if verbose:
        print(f"[Elastic] bounce events since {since}")

    api_key = load_api_key()
    last_date, hard_emails, events = None, {}, 0
    for event_type in ("FailedAttempt", "Error"):
        kind = EVENT_KINDS[event_type]
        fetched = fetch_events(api_key, event_type, since, verbose=verbose)
        events += len(fetched)
        for e in fetched:
            tid = (e.get("TransactionID") or "").strip()
            email = normalize_email(e.get("To") or "")
            if not tid or not email:
                continue
            cat = (e.get("MessageCategory") or "Unknown").strip()
            date = (e.get("EventDate") or "").strip()
            last_date = max(last_date or date, date)
            conn.execute(
                """
                INSERT INTO email_bounces (transaction_id, email, msg_id, kind, event_type, category, message, event_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(transaction_id) DO UPDATE SET
                    kind = excluded.kind, event_type = excluded.event_type, category = excluded.category,
                    message = excluded.message, event_date = excluded.event_date, synced_at = CURRENT_TIMESTAMP
                WHERE excluded.kind = 'hard' OR email_bounces.kind = 'soft'
                """,
                (tid, email, e.get("MsgID"), kind, event_type, cat, (e.get("Message") or "")[:500], date),
            )
            if kind == "hard":
                hard_emails[email] = cat
    if last_date:
        conn.execute(
            "INSERT INTO elastic_bounce_sync (id, last_event_date) VALUES (1, ?) "
            "ON CONFLICT(id) DO UPDATE SET last_event_date = excluded.last_event_date",
            (last_date,),
        )
    conn.commit()

    suppressed = {}
    for list_name in SUPPRESSION_LISTS:
        rows = []
        for s in fetch_suppressions(api_key, list_name, verbose=verbose):
            email = normalize_email(s.get("Email") or "")
            if email:
                rows.append((email, list_name, str(s.get("ErrorCode") or ""),
                             (s.get("FriendlyErrorMessage") or "")[:500], s.get("DateUpdated") or ""))
        conn.executemany(
            """
            INSERT INTO email_suppressions (email, list, error_code, message, date_updated)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(email, list) DO UPDATE SET
                error_code = excluded.error_code, message = excluded.message,
                date_updated = excluded.date_updated, synced_at = CURRENT_TIMESTAMP
            """,
            rows,
        )
        suppressed[list_name] = {r[0] for r in rows}
    conn.commit()

    # Hard bounces: one bulk write (thousands of rows on every send start-up)
    before = conn.execute("SELECT COUNT(*) FROM do_not_email").fetchone()[0]
    conn.executemany(
        "INSERT OR IGNORE INTO do_not_email (email, reason, source_file) VALUES (?, ?, 'elastic_events')",
        [(e, f"bounce_{cat}") for e, cat in hard_emails.items()],
    )
    conn.executemany(
        "INSERT OR IGNORE INTO do_not_email (email, reason, source_file) "
        "VALUES (?, 'bounce_suppressed', 'elastic_suppressions')",
        [(e,) for e in suppressed["bounces"]],
    )
    # Rows already blocked as temporary (already_sent_gcc, prefilter_invalid) would be removed by
    # --clear-already-sent; relabel them as bounces so they stay blocked.
    conn.execute("""
        UPDATE do_not_email
        SET reason = 'bounce_' || (SELECT b.category FROM email_bounces b
                                   WHERE b.email = do_not_email.email AND b.kind = 'hard' LIMIT 1),
            source_file = 'elastic_events'
        WHERE exclude_always = 0 AND reason NOT LIKE 'bounce_%'
          AND email IN (SELECT email FROM email_bounces WHERE kind = 'hard')
    """)
    conn.execute("""
        UPDATE do_not_email SET reason = 'bounce_suppressed', source_file = 'elastic_suppressions'
        WHERE exclude_always = 0 AND reason NOT LIKE 'bounce_%'
          AND email IN (SELECT email FROM email_suppressions WHERE list = 'bounces')
    """)
    conn.commit()
    blocked = conn.execute("SELECT COUNT(*) FROM do_not_email").fetchone()[0] - before
    # Unsubscribes / complaints: never email again, in any campaign
    for list_name in ("unsubscribes", "complaints"):
        for e in suppressed[list_name]:
            add_email(e, source_file="elastic_suppressions", notes=f"elastic {list_name}", exclude_always=True)
    if verbose:
        print(f"[Do-not-email] {len(hard_emails)} hard bounces (events) + {len(suppressed['bounces'])} "
              f"suppressed bounces -> {blocked} newly blocked; "
              f"{len(suppressed['unsubscribes'])} unsubscribes + {len(suppressed['complaints'])} "
              f"complaints kept as exclude_always")

    for path in tracking_dbs():
        hard, soft = mark_tracking_db(path, db)
        if verbose and (hard or soft):
            name = path.relative_to(ELASTICMAIL_ROOT) if ELASTICMAIL_ROOT in path.parents else path
            print(f"[Tracking] {name}: hard={hard} soft={soft}")

    if verbose:
        print_stats(conn)
    conn.close()
    return {"since": since, "events": events, "hard": len(hard_emails), "newly_blocked": blocked,
            "suppressed": {k: len(v) for k, v in suppressed.items()}}


def run_bounce_sync(max_seconds: float = 90.0) -> None:
    """For send scripts: refresh bounces before picking recipients; never stops a send.

    Caps wall time so a stuck Elastic HTTPS call cannot freeze the mailer for hours.
    """
    from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout

    print(f"[Bounces] Elastic sync starting (max {int(max_seconds)}s)...")
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(sync_bounces, verbose=False)
            try:
                r = fut.result(timeout=max_seconds)
            except FuturesTimeout:
                print(
                    f"[Bounces] Elastic sync skipped: exceeded {int(max_seconds)}s "
                    "(send continues with existing block lists)"
                )
                return
        s = r["suppressed"]
        print(f"[Bounces] Elastic sync since {r['since']}: {r['events']} events, {r['hard']} hard bounces, "
              f"suppressions {s['bounces']} bounced / {s['unsubscribes']} unsubscribed / "
              f"{s['complaints']} complaints; {r['newly_blocked']} newly blocked")
    except Exception as e:  # network / API problems must not block sending
        print(f"[Bounces] Elastic sync skipped: {e}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--since", default=None, help="YYYY-MM-DD (default: day before last synced event)")
    parser.add_argument("--stats", action="store_true", help="Show stored bounce counts and exit")
    args = parser.parse_args()

    if args.stats:
        conn = sqlite3.connect(str(init_do_not_email_db()))
        init_bounce_tables(conn)
        print_stats(conn)
        conn.close()
        return
    sync_bounces(since=args.since)


if __name__ == "__main__":
    main()
