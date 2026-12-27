"""
Shared never-mail list for all job / GCC email campaigns
(US H1B, UK, international / European GovData, country GCC, India GCC,
LinkedIn CV campaigns, StaffingUSA, etc.).

DB: elasticmail/shared_do_not_email.db
Table: do_not_email

Two kinds of rows:
  exclude_always = 1  -> people who responded / had a discussion. Never email
                         again in ANY job campaign, even after a 'sent' reset
                         or a new campaign version. Never cleared by tools.
  exclude_always = 0  -> temporary blocks (already_sent_gcc, prefilter_invalid).
                         Can be cleared with --clear-already-sent.

Responders file(s): gcc_mailer_emails.txt (one email per line; an optional
leading 'YYYY-MM-DD HH:MM<TAB>' date is stored as responded_at).

CLI:
  python3 do_not_email.py                    # import responder files
  python3 do_not_email.py --file other.txt   # import another responder file
  python3 do_not_email.py --stats
  python3 do_not_email.py --check someone@example.com
  python3 do_not_email.py --clear-already-sent [--source united_kingdom]
  python3 do_not_email.py --block-domain uniqueschools.ie   # whole company
  python3 do_not_email.py --unblock-domain uniqueschools.ie

Company blocks (table do_not_email_domains) cover the domain and its subdomains
in every job campaign.

College campaigns (India, Pakistan, Indonesia, Bangladesh, Sri Lanka, Nepal)
use their own central list, table college_do_not_email, loaded from
college_emails.txt (elasticmail/ and ~/Downloads/). Never cleared; applies to
every country and every rerun of the college campaign.
  python3 do_not_email.py --college            # import college_emails.txt
  python3 do_not_email.py --college --file x.txt
  python3 do_not_email.py --college --check someone@college.edu
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from pathlib import Path

ELASTICMAIL_ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ELASTICMAIL_ROOT / "shared_do_not_email.db"
DEFAULT_IMPORT_FILE = ELASTICMAIL_ROOT / "employers_sponsors" / "gcc_mailer_emails.txt"
DOWNLOADS_IMPORT_FILE = Path.home() / "Downloads" / "gcc_mailer_emails.txt"
COLLEGE_IMPORT_FILE = ELASTICMAIL_ROOT / "college_emails.txt"
DOWNLOADS_COLLEGE_IMPORT_FILE = Path.home() / "Downloads" / "college_emails.txt"
NON_COMPANY_FILE = ELASTICMAIL_ROOT / "non_company_filters.json"
RESPONDED_REASON = "responded_do_not_contact"
ALREADY_SENT_REASON = "already_sent_gcc"

_DATE_RE = re.compile(r"^\s*(\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?)")


def resolve_db_path(path=None) -> Path:
    return Path(path) if path else DEFAULT_DB


def init_do_not_email_db(db_path=None) -> Path:
    path = resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS do_not_email (
            email TEXT PRIMARY KEY,
            reason TEXT,
            source_file TEXT,
            notes TEXT,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cols = {c[1] for c in conn.execute("PRAGMA table_info(do_not_email)")}
    if "exclude_always" not in cols:
        conn.execute("ALTER TABLE do_not_email ADD COLUMN exclude_always INTEGER NOT NULL DEFAULT 0")
        conn.execute(
            "UPDATE do_not_email SET exclude_always = 1 WHERE reason = ?",
            (RESPONDED_REASON,),
        )
    if "responded_at" not in cols:
        conn.execute("ALTER TABLE do_not_email ADD COLUMN responded_at TEXT")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_do_not_email_email ON do_not_email(email)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_do_not_email_always ON do_not_email(exclude_always)"
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS do_not_email_domains (
            domain TEXT PRIMARY KEY,
            reason TEXT,
            source_file TEXT,
            notes TEXT,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS college_do_not_email (
            email TEXT PRIMARY KEY,
            reason TEXT,
            source_file TEXT,
            responded_at TEXT,
            notes TEXT,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()
    return path


def normalize_email(raw: str) -> str:
    if not raw:
        return ""
    text = str(raw).strip().lower()
    if text.startswith("#"):
        return ""
    match = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text)
    return match.group(0) if match else ""


def _upsert_exclude_always(conn, email, source_file, responded_at=None, notes="") -> str:
    """Insert or upgrade a row to exclude_always=1. Returns 'new', 'upgraded' or 'present'."""
    row = conn.execute(
        "SELECT exclude_always FROM do_not_email WHERE email = ?", (email,)
    ).fetchone()
    if row is None:
        conn.execute(
            """
            INSERT INTO do_not_email (email, reason, source_file, notes, exclude_always, responded_at)
            VALUES (?, ?, ?, ?, 1, ?)
            """,
            (email, RESPONDED_REASON, source_file, notes, responded_at),
        )
        return "new"
    if row[0]:
        if responded_at:
            conn.execute(
                "UPDATE do_not_email SET responded_at = COALESCE(responded_at, ?) WHERE email = ?",
                (responded_at, email),
            )
        return "present"
    conn.execute(
        """
        UPDATE do_not_email
        SET exclude_always = 1, reason = ?, source_file = ?,
            responded_at = COALESCE(responded_at, ?)
        WHERE email = ?
        """,
        (RESPONDED_REASON, source_file, responded_at, email),
    )
    return "upgraded"


def _import_one_file(conn, src: Path, reason: str, stats: dict) -> None:
    for line in src.read_text(encoding="utf-8", errors="replace").splitlines():
        email = normalize_email(line)
        if not email:
            if line.strip() and not line.strip().startswith("#"):
                stats["invalid_lines"] += 1
            continue
        if reason == RESPONDED_REASON:
            m = _DATE_RE.match(line)
            result = _upsert_exclude_always(
                conn, email, str(src), responded_at=m.group(1) if m else None
            )
            if result == "new":
                stats["inserted"] += 1
            elif result == "upgraded":
                stats["upgraded"] += 1
            else:
                stats["already_present"] += 1
            continue
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO do_not_email (email, reason, source_file)
            VALUES (?, ?, ?)
            """,
            (email, reason, str(src)),
        )
        if cur.rowcount:
            stats["inserted"] += 1
        else:
            stats["already_present"] += 1


def import_emails_from_file(
    file_path=None,
    db_path=None,
    reason=RESPONDED_REASON,
) -> dict:
    """Load emails from a text file (one per line) into do_not_email.

    Responder imports (default reason) set exclude_always=1, upgrading rows that
    were only blocked as already_sent_gcc. The default file also pulls in
    ~/Downloads/gcc_mailer_emails.txt when present.
    """
    src = Path(file_path) if file_path else DEFAULT_IMPORT_FILE
    db = init_do_not_email_db(db_path)
    sources = [src]
    if src.resolve() == DEFAULT_IMPORT_FILE.resolve() and DOWNLOADS_IMPORT_FILE.exists():
        sources.append(DOWNLOADS_IMPORT_FILE)
    if not any(s.exists() for s in sources):
        raise FileNotFoundError(f"Import file not found: {src}")

    stats = {"inserted": 0, "upgraded": 0, "already_present": 0, "invalid_lines": 0}
    conn = sqlite3.connect(str(db))
    for s in sources:
        if s.exists():
            _import_one_file(conn, s, reason, stats)
    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM do_not_email").fetchone()[0]
    always = conn.execute(
        "SELECT COUNT(*) FROM do_not_email WHERE exclude_always = 1"
    ).fetchone()[0]
    conn.close()
    stats.update({
        "db": str(db),
        "source": ", ".join(str(s) for s in sources if s.exists()),
        "total_in_table": total,
        "exclude_always_total": always,
    })
    return stats


def load_do_not_email_set(db_path=None, exclude_reasons=()) -> set[str]:
    """Every blocked address (exclude_always + temporary blocks).
    exclude_reasons: temporary reasons to ignore, e.g. (ALREADY_SENT_REASON,) for a
    campaign with a different letter than the GCC one (exclude_always rows always stay)."""
    db = init_do_not_email_db(db_path)
    conn = sqlite3.connect(str(db))
    reasons = tuple(exclude_reasons or ())
    skip = f"AND (exclude_always = 1 OR reason NOT IN ({','.join('?' * len(reasons))}))" if reasons else ""
    rows = conn.execute(
        f"SELECT LOWER(TRIM(email)) FROM do_not_email WHERE email IS NOT NULL {skip}", reasons
    )
    out = {r[0] for r in rows if r[0]}
    conn.close()
    return out


def load_exclude_always_set(db_path=None) -> set[str]:
    """Addresses that must never be emailed again by any job campaign."""
    db = init_do_not_email_db(db_path)
    conn = sqlite3.connect(str(db))
    rows = conn.execute(
        "SELECT LOWER(TRIM(email)) FROM do_not_email "
        "WHERE exclude_always = 1 AND email IS NOT NULL"
    )
    out = {r[0] for r in rows if r[0]}
    conn.close()
    return out


def refresh_and_load_exclude_always(db_path=None) -> set[str]:
    """Import the responder file(s), then return the exclude_always set."""
    try:
        import_emails_from_file(DEFAULT_IMPORT_FILE, db_path=db_path)
    except FileNotFoundError:
        pass
    return load_exclude_always_set(db_path)


def is_do_not_email(email: str, blocked: set[str] | None = None, db_path=None) -> bool:
    e = normalize_email(email)
    if not e:
        return False
    if blocked is not None:
        return e in blocked
    return e in load_do_not_email_set(db_path)


def add_email(email: str, reason="manual", source_file="", notes="", db_path=None,
              exclude_always=False) -> bool:
    e = normalize_email(email)
    if not e:
        return False
    db = init_do_not_email_db(db_path)
    conn = sqlite3.connect(str(db))
    if exclude_always:
        ok = _upsert_exclude_always(conn, e, source_file, notes=notes) != "present"
    else:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO do_not_email (email, reason, source_file, notes)
            VALUES (?, ?, ?, ?)
            """,
            (e, reason, source_file, notes),
        )
        ok = bool(cur.rowcount)
    conn.commit()
    conn.close()
    return ok


def normalize_domain(raw: str) -> str:
    """'https://www.UniqueSchools.ie/x', 'info@uniqueschools.ie' -> 'uniqueschools.ie'"""
    text = (raw or "").strip().lower()
    if "@" in text:
        text = text.rsplit("@", 1)[1]
    text = re.sub(r"^[a-z]+://", "", text).split("/")[0].split(":")[0].strip(".")
    if text.startswith("www."):
        text = text[4:]
    return text if re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", text) else ""


def add_domain(domain: str, reason="company_blocked", source_file="", notes="", db_path=None) -> bool:
    """Block a whole company: every address on this domain (and its subdomains)."""
    d = normalize_domain(domain)
    if not d:
        return False
    db = init_do_not_email_db(db_path)
    conn = sqlite3.connect(str(db))
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO do_not_email_domains (domain, reason, source_file, notes)
        VALUES (?, ?, ?, ?)
        """,
        (d, reason, source_file, notes),
    )
    conn.commit()
    conn.close()
    _BLOCKED_DOMAINS_CACHE.clear()
    return bool(cur.rowcount)


def remove_domain(domain: str, db_path=None) -> bool:
    d = normalize_domain(domain)
    db = init_do_not_email_db(db_path)
    conn = sqlite3.connect(str(db))
    cur = conn.execute("DELETE FROM do_not_email_domains WHERE domain = ?", (d,))
    conn.commit()
    conn.close()
    _BLOCKED_DOMAINS_CACHE.clear()
    return bool(cur.rowcount)


def load_blocked_domains(db_path=None) -> set[str]:
    db = init_do_not_email_db(db_path)
    conn = sqlite3.connect(str(db))
    out = {r[0] for r in conn.execute("SELECT LOWER(TRIM(domain)) FROM do_not_email_domains") if r[0]}
    conn.close()
    return out


_BLOCKED_DOMAINS_CACHE: dict[str, set[str]] = {}


def is_company_blocked(email: str, domains: set[str] | None = None, db_path=None) -> bool:
    """True when the email's domain (or a parent domain) is company-blocked."""
    if domains is None:
        key = str(resolve_db_path(db_path))
        if key not in _BLOCKED_DOMAINS_CACHE:
            _BLOCKED_DOMAINS_CACHE[key] = load_blocked_domains(db_path)
        domains = _BLOCKED_DOMAINS_CACHE[key]
    if not domains:
        return False
    d = normalize_domain(normalize_email(email) or email)
    while d:
        if d in domains:
            return True
        d = d.split(".", 1)[1] if d.count(".") > 1 else ""
    return False


_NON_COMPANY_CACHE: dict = {}


def _load_non_company_filters() -> dict:
    if not _NON_COMPANY_CACHE:
        try:
            data = json.loads(NON_COMPANY_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        words = [w.strip().lower() for w in data.get("name_keywords", []) if w.strip()]
        _NON_COMPANY_CACHE.update({
            "domains": {normalize_domain(d) for d in data.get("domains", []) if normalize_domain(d)},
            "suffixes": tuple(s.lower() for s in data.get("domain_suffixes", [])),
            "name_re": re.compile(r"\b(" + "|".join(re.escape(w) for w in words) + r")\b") if words else None,
        })
    return _NON_COMPANY_CACHE


def is_non_company(email: str, company_name: str = "", website: str = "") -> bool:
    """True for media, universities, agencies, business parks, churches ... listed in
    non_company_filters.json (country GCC senders; startup lists pick these up)."""
    f = _load_non_company_filters()
    for raw in (normalize_email(email) or email, website):
        d = normalize_domain(raw or "")
        if d and d.endswith(f["suffixes"]):
            return True
        while d:
            if d in f["domains"]:
                return True
            d = d.split(".", 1)[1] if d.count(".") > 1 else ""
    return bool(f["name_re"] and company_name and f["name_re"].search(company_name.lower()))


def load_bounce_and_unsubscribe_set(db_path=None) -> set[str]:
    """Hard bounces + Elastic unsubscribes/complaints (written by sync_elastic_bounces.py).
    For campaigns that do not use the full do_not_email set (colleges, employers)."""
    db = init_do_not_email_db(db_path)
    conn = sqlite3.connect(str(db))
    rows = conn.execute(
        "SELECT LOWER(TRIM(email)) FROM do_not_email "
        "WHERE reason LIKE 'bounce_%' OR notes LIKE 'elastic %'"
    )
    out = {r[0] for r in rows if r[0]}
    conn.close()
    return out


def import_college_emails(file_path=None, db_path=None) -> dict:
    """Load college responders (one per line, optional 'YYYY-MM-DD HH:MM<TAB>')
    into college_do_not_email. The default file also pulls in
    ~/Downloads/college_emails.txt when present."""
    src = Path(file_path) if file_path else COLLEGE_IMPORT_FILE
    db = init_do_not_email_db(db_path)
    sources = [src]
    if src.resolve() == COLLEGE_IMPORT_FILE.resolve() and DOWNLOADS_COLLEGE_IMPORT_FILE.exists():
        sources.append(DOWNLOADS_COLLEGE_IMPORT_FILE)
    if not any(s.exists() for s in sources):
        raise FileNotFoundError(f"Import file not found: {src}")

    stats = {"inserted": 0, "already_present": 0, "invalid_lines": 0}
    conn = sqlite3.connect(str(db))
    for s in sources:
        if not s.exists():
            continue
        for line in s.read_text(encoding="utf-8", errors="replace").splitlines():
            email = normalize_email(line)
            if not email:
                if line.strip() and not line.strip().startswith("#"):
                    stats["invalid_lines"] += 1
                continue
            m = _DATE_RE.match(line)
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO college_do_not_email (email, reason, source_file, responded_at)
                VALUES (?, ?, ?, ?)
                """,
                (email, RESPONDED_REASON, str(s), m.group(1) if m else None),
            )
            if cur.rowcount:
                stats["inserted"] += 1
            else:
                stats["already_present"] += 1
    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM college_do_not_email").fetchone()[0]
    conn.close()
    stats.update({
        "db": str(db),
        "source": ", ".join(str(s) for s in sources if s.exists()),
        "total_in_table": total,
    })
    return stats


def load_college_block_set(db_path=None) -> set[str]:
    """Addresses that must never be emailed again by any college campaign."""
    db = init_do_not_email_db(db_path)
    conn = sqlite3.connect(str(db))
    rows = conn.execute(
        "SELECT LOWER(TRIM(email)) FROM college_do_not_email WHERE email IS NOT NULL"
    )
    out = {r[0] for r in rows if r[0]}
    conn.close()
    return out


def refresh_and_load_college_block(db_path=None) -> set[str]:
    """Import college_emails.txt (elasticmail/ + ~/Downloads/), then return the set."""
    try:
        import_college_emails(db_path=db_path)
    except FileNotFoundError:
        pass
    return load_college_block_set(db_path)


def clear_temporary_blocks(reason=ALREADY_SENT_REASON, source_contains="", db_path=None) -> int:
    """Delete temporary rows (never exclude_always=1). Returns rows deleted."""
    db = init_do_not_email_db(db_path)
    conn = sqlite3.connect(str(db))
    sql = "DELETE FROM do_not_email WHERE exclude_always = 0 AND reason = ?"
    params = [reason]
    if source_contains:
        sql += " AND LOWER(COALESCE(source_file, '')) LIKE ?"
        params.append(f"%{source_contains.lower()}%")
    cur = conn.execute(sql, params)
    conn.commit()
    conn.close()
    return cur.rowcount


def print_stats(db_path=None) -> None:
    db = init_do_not_email_db(db_path)
    conn = sqlite3.connect(str(db))
    print(f"[DB] {db}")
    for always, reason, n in conn.execute(
        "SELECT exclude_always, reason, COUNT(*) FROM do_not_email "
        "GROUP BY exclude_always, reason ORDER BY exclude_always DESC, 3 DESC"
    ):
        tag = "EXCLUDE ALWAYS" if always else "temporary"
        print(f"  {tag:<15} {reason or '-':<28} {n}")
    domains = conn.execute(
        "SELECT domain, reason FROM do_not_email_domains ORDER BY domain"
    ).fetchall()
    print(f"  COMPANY BLOCKS  {len(domains)} domain(s)")
    for d, reason in domains:
        print(f"    {d}  ({reason or '-'})")
    colleges = conn.execute("SELECT COUNT(*) FROM college_do_not_email").fetchone()[0]
    print(f"  COLLEGE BLOCKS  {colleges} address(es)  (all college campaigns)")
    conn.close()


def main():
    parser = argparse.ArgumentParser(description="Shared do-not-email list for job campaigns")
    parser.add_argument("--file", default=None, help="Responder file to import (default: gcc_mailer_emails.txt)")
    parser.add_argument("--stats", action="store_true", help="Show counts by flag/reason")
    parser.add_argument("--check", default=None, help="Show the entry for one email")
    parser.add_argument(
        "--clear-already-sent",
        action="store_true",
        help="Remove already_sent_gcc blocks (responders are never removed)",
    )
    parser.add_argument("--source", default="", help="With --clear-already-sent: only rows whose tracker name contains this")
    parser.add_argument("--block-domain", default=None, help="Block a whole company domain, e.g. uniqueschools.ie")
    parser.add_argument("--unblock-domain", default=None, help="Remove a company domain block")
    parser.add_argument("--reason", default="company_blocked", help="With --block-domain: reason to store")
    parser.add_argument(
        "--college",
        action="store_true",
        help="College campaigns list: import college_emails.txt (or --file); with --check, look up there",
    )
    args = parser.parse_args()

    if args.college:
        if args.check:
            e = normalize_email(args.check)
            conn = sqlite3.connect(str(init_do_not_email_db()))
            row = conn.execute(
                "SELECT email, reason, responded_at, source_file, added_at "
                "FROM college_do_not_email WHERE email = ?", (e,)
            ).fetchone()
            conn.close()
            print(row or f"{e}: not on the college block list")
            return
        print(import_college_emails(args.file))
        print_stats()
        return

    if args.block_domain:
        d = normalize_domain(args.block_domain)
        if not d:
            print(f"[Error] Not a domain: {args.block_domain}")
            return
        added = add_domain(d, reason=args.reason, source_file="cli")
        print(f"[Company block] {d}: {'added' if added else 'already blocked'}")
        print_stats()
        return
    if args.unblock_domain:
        removed = remove_domain(args.unblock_domain)
        print(f"[Company block] {normalize_domain(args.unblock_domain)}: {'removed' if removed else 'not found'}")
        print_stats()
        return
    if args.stats:
        print_stats()
        return
    if args.check:
        e = normalize_email(args.check)
        conn = sqlite3.connect(str(init_do_not_email_db()))
        row = conn.execute(
            "SELECT email, exclude_always, reason, responded_at, source_file, added_at "
            "FROM do_not_email WHERE email = ?", (e,)
        ).fetchone()
        conn.close()
        print(row or f"{e}: not on the email list")
        if is_company_blocked(e):
            print(f"{e}: company domain is blocked")
        return
    if args.clear_already_sent:
        n = clear_temporary_blocks(ALREADY_SENT_REASON, args.source)
        print(f"[Cleared] {n} already_sent_gcc rows" + (f" matching '{args.source}'" if args.source else ""))
        print_stats()
        return
    print(import_emails_from_file(args.file))
    print_stats()


if __name__ == "__main__":
    main()
