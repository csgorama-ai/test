"""SQLite persistence for Staffing USA scrape + email pipeline."""

from __future__ import annotations

import random
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .paths import DATA_DIR

DB_PATH = DATA_DIR / "db" / "staffing_usa.db"

SCRAPE_SOURCE_GOOGLE = "google"
SCRAPE_SOURCE_DICE = "dice"

# Listicles, directories, and tools — not US staffing employers to contact.
NON_STAFFING_DOMAINS = frozenset({
    "selectsoftwarereviews.com",
    "zoominfo.com",
    "lusha.com",
    "prospeo.io",
    "easyleadz.com",
    "michigan.gov",
    "americanstaffing.net",
    "usstaffing.org",
    "tekinspirations.com",
    "cyntexa.com",
    "bpoxperts.com",
    "righit.com",
    "employvision.com",
    "soaltech.com",
    "adityatekkali.edu.in",
    "uniqueschools.ie",
})


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def clean_domain(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    host = urlparse(raw).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def dice_employer_domain(name: str) -> str:
    """Stable domain key for a Dice employer before a real website is known."""
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    if not slug:
        return "dice.employer.unknown"
    return f"dice.employer.{slug}"[:240]


def is_dice_contact(item: dict[str, Any]) -> bool:
    """True for employers discovered via dice_scraper.py."""
    source = (item.get("scrape_source") or "").strip().lower()
    if source == SCRAPE_SOURCE_DICE:
        return True
    domain = (item.get("domain") or "").lower()
    if domain.startswith("dice.employer."):
        return True
    return "dice_employer:" in (item.get("notes") or "").lower()


class StaffingDB:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self) -> None:
        self.conn.close()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS search_queries (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                query_text  TEXT NOT NULL,
                industry    TEXT NOT NULL DEFAULT 'us_it_staffing',
                status      TEXT NOT NULL DEFAULT 'pending',
                source      TEXT,
                created_at  TEXT NOT NULL,
                completed_at TEXT,
                UNIQUE (query_text, industry)
            );

            CREATE TABLE IF NOT EXISTS companies (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                name            TEXT,
                website         TEXT,
                domain          TEXT NOT NULL UNIQUE,
                industry        TEXT NOT NULL DEFAULT 'us_it_staffing',
                search_query_id INTEGER,
                email_status    TEXT NOT NULL DEFAULT 'pending',
                scraped_at      TEXT,
                notes           TEXT,
                scrape_source   TEXT NOT NULL DEFAULT '',
                FOREIGN KEY (search_query_id) REFERENCES search_queries(id)
            );

            CREATE TABLE IF NOT EXISTS company_emails (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                company_id  INTEGER NOT NULL,
                email       TEXT NOT NULL UNIQUE,
                source_page TEXT,
                found_at    TEXT NOT NULL,
                FOREIGN KEY (company_id) REFERENCES companies(id)
            );

            CREATE TABLE IF NOT EXISTS email_sent (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                email         TEXT NOT NULL UNIQUE,
                company_id    INTEGER,
                company_name  TEXT,
                from_profile  TEXT,
                subject       TEXT,
                status        TEXT NOT NULL DEFAULT 'sent',
                error_message TEXT,
                sent_at       TEXT,
                FOREIGN KEY (company_id) REFERENCES companies(id)
            );

            CREATE TABLE IF NOT EXISTS campaign_subjects (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                subject    TEXT NOT NULL UNIQUE,
                first_used TEXT NOT NULL,
                last_used  TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reply_forwards (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                gmail_account    TEXT NOT NULL,
                incoming_msg_id  TEXT NOT NULL,
                from_address     TEXT,
                subject          TEXT,
                detection_method TEXT,
                llm_reason       TEXT,
                forwarded_at     TEXT NOT NULL,
                UNIQUE (gmail_account, incoming_msg_id)
            );

            CREATE TABLE IF NOT EXISTS ignore_list (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                domain     TEXT UNIQUE,
                email      TEXT UNIQUE,
                name       TEXT,
                reason     TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_companies_domain ON companies(domain);
            CREATE INDEX IF NOT EXISTS idx_search_status ON search_queries(status);
            """
        )
        self._migrate_schema()
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_companies_industry ON companies(industry)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_search_industry ON search_queries(industry)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_companies_scrape_source ON companies(scrape_source)"
        )
        self.conn.commit()

    def _migrate_schema(self) -> None:
        sq_cols = {r[1] for r in self.conn.execute("PRAGMA table_info(search_queries)")}
        if "industry" not in sq_cols:
            self.conn.execute(
                "ALTER TABLE search_queries ADD COLUMN industry TEXT NOT NULL "
                "DEFAULT 'us_it_staffing'"
            )
        co_cols = {r[1] for r in self.conn.execute("PRAGMA table_info(companies)")}
        if "industry" not in co_cols:
            self.conn.execute(
                "ALTER TABLE companies ADD COLUMN industry TEXT NOT NULL "
                "DEFAULT 'us_it_staffing'"
            )
        es_cols = {r[1] for r in self.conn.execute("PRAGMA table_info(email_sent)")}
        if "message_id" not in es_cols:
            self.conn.execute("ALTER TABLE email_sent ADD COLUMN message_id TEXT")
        if "scrape_source" not in co_cols:
            self.conn.execute(
                "ALTER TABLE companies ADD COLUMN scrape_source TEXT NOT NULL DEFAULT ''"
            )
            self.conn.execute(
                """
                UPDATE companies
                SET scrape_source = ?
                WHERE scrape_source = ''
                  AND (notes LIKE '%dice_employer:%' OR domain LIKE 'dice.employer.%')
                """,
                (SCRAPE_SOURCE_DICE,),
            )
            self.conn.execute(
                """
                UPDATE companies
                SET scrape_source = ?
                WHERE scrape_source = ''
                  AND search_query_id IS NOT NULL
                """,
                (SCRAPE_SOURCE_GOOGLE,),
            )

        self.conn.execute(
            "UPDATE companies SET industry = 'lawyers' WHERE industry = 'alumni_fundraising'"
        )
        self.conn.execute(
            "UPDATE search_queries SET industry = 'lawyers' WHERE industry = 'alumni_fundraising'"
        )

    def ensure_campaign_subject(self, subject: str) -> None:
        subject = (subject or "").strip()
        if not subject:
            return
        now = utc_now()
        self.conn.execute(
            """
            INSERT INTO campaign_subjects (subject, first_used, last_used)
            VALUES (?, ?, ?)
            ON CONFLICT(subject) DO UPDATE SET last_used = excluded.last_used
            """,
            (subject, now, now),
        )
        self.conn.commit()

    def list_campaign_subjects(self) -> list[str]:
        rows = self.conn.execute(
            "SELECT subject FROM campaign_subjects ORDER BY last_used DESC"
        ).fetchall()
        return [r[0] for r in rows]

    def distinct_sent_subjects(self) -> list[str]:
        rows = self.conn.execute(
            """
            SELECT DISTINCT subject FROM email_sent
            WHERE status = 'sent' AND subject IS NOT NULL AND trim(subject) != ''
            """
        ).fetchall()
        return [r[0] for r in rows]

    def sent_message_ids(self) -> set[str]:
        rows = self.conn.execute(
            """
            SELECT message_id FROM email_sent
            WHERE status = 'sent' AND message_id IS NOT NULL AND trim(message_id) != ''
            """
        ).fetchall()
        return {r[0].strip().lower() for r in rows}

    def sent_recipient_emails(self) -> set[str]:
        rows = self.conn.execute(
            "SELECT email FROM email_sent WHERE status = 'sent'"
        ).fetchall()
        return {r[0].strip().lower() for r in rows}

    def reply_already_forwarded(self, gmail_account: str, incoming_msg_id: str) -> bool:
        row = self.conn.execute(
            """
            SELECT 1 FROM reply_forwards
            WHERE lower(gmail_account) = lower(?) AND lower(incoming_msg_id) = lower(?)
            LIMIT 1
            """,
            (gmail_account, incoming_msg_id),
        ).fetchone()
        return row is not None

    def record_reply_forward(
        self,
        *,
        gmail_account: str,
        incoming_msg_id: str,
        from_address: str,
        subject: str,
        detection_method: str,
        llm_reason: str = "",
    ) -> None:
        self.conn.execute(
            """
            INSERT OR IGNORE INTO reply_forwards
                (gmail_account, incoming_msg_id, from_address, subject,
                 detection_method, llm_reason, forwarded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                gmail_account,
                incoming_msg_id,
                from_address,
                subject,
                detection_method,
                llm_reason,
                utc_now(),
            ),
        )
        self.conn.commit()

    def add_search_queries(
        self,
        queries: list[str],
        *,
        industry: str = "us_it_staffing",
        source: str = "seed",
    ) -> int:
        added = 0
        now = utc_now()
        industry = (industry or "us_it_staffing").strip()
        for q in queries:
            q = (q or "").strip()
            if not q:
                continue
            cur = self.conn.execute(
                """
                INSERT OR IGNORE INTO search_queries
                    (query_text, industry, status, source, created_at)
                VALUES (?, ?, 'pending', ?, ?)
                """,
                (q, industry, source, now),
            )
            if cur.rowcount:
                added += 1
        self.conn.commit()
        return added

    def next_pending_query(
        self,
        industry: str | None = None,
        *,
        prefer_industry: str | None = None,
        exclude_industries: list[str] | None = None,
    ) -> sqlite3.Row | None:
        exclude = {i.strip().lower() for i in (exclude_industries or []) if i and i.strip()}

        def _allowed(row: sqlite3.Row | None) -> sqlite3.Row | None:
            if not row:
                return None
            iid = (row["industry"] if "industry" in row.keys() else "").strip().lower()
            if iid in exclude:
                return None
            return row

        if industry:
            row = self.conn.execute(
                """
                SELECT * FROM search_queries
                WHERE status = 'pending' AND industry = ?
                ORDER BY id ASC
                LIMIT 1
                """,
                (industry.strip(),),
            ).fetchone()
            return _allowed(row)

        prefer = (prefer_industry or "").strip()
        if prefer and prefer.lower() not in exclude:
            row = self.conn.execute(
                """
                SELECT * FROM search_queries
                WHERE status = 'pending' AND industry = ?
                ORDER BY id ASC
                LIMIT 1
                """,
                (prefer,),
            ).fetchone()
            if row:
                return row

        pending_industries = [
            r[0]
            for r in self.conn.execute(
                """
                SELECT DISTINCT industry FROM search_queries
                WHERE status = 'pending'
                """
            ).fetchall()
        ]
        pending_industries = [i for i in pending_industries if i.strip().lower() not in exclude]
        if not pending_industries:
            return None

        random.shuffle(pending_industries)
        for iid in pending_industries:
            row = self.conn.execute(
                """
                SELECT * FROM search_queries
                WHERE status = 'pending' AND industry = ?
                ORDER BY id ASC
                LIMIT 1
                """,
                (iid,),
            ).fetchone()
            if row:
                return row
        return None

    def mark_query_done(self, query_id: int, status: str = "done") -> None:
        self.conn.execute(
            """
            UPDATE search_queries
            SET status = ?, completed_at = ?
            WHERE id = ?
            """,
            (status, utc_now(), query_id),
        )
        self.conn.commit()

    def reset_done_queries_to_pending(self, industry: str | None = None) -> int:
        cursor = self.conn.cursor()
        if industry:
            cursor.execute(
                "UPDATE search_queries SET status = 'pending' WHERE status = 'done' AND industry = ?",
                (industry,),
            )
        else:
            cursor.execute("UPDATE search_queries SET status = 'pending' WHERE status = 'done'")
        self.conn.commit()
        return cursor.rowcount

    def add_to_ignore_list(self, domain_or_email: str, name: str = "", reason: str = "") -> bool:
        clean = (domain_or_email or "").strip().lower()
        if not clean:
            return False
        cursor = self.conn.cursor()
        if "@" in clean:
            cursor.execute(
                "INSERT OR IGNORE INTO ignore_list (email, name, reason) VALUES (?, ?, ?)",
                (clean, name, reason),
            )
        else:
            clean = clean_domain(clean) or clean
            cursor.execute(
                "INSERT OR IGNORE INTO ignore_list (domain, name, reason) VALUES (?, ?, ?)",
                (clean, name, reason),
            )
        self.conn.commit()
        return cursor.rowcount > 0

    def is_ignored(self, domain_or_email: str) -> bool:
        clean = (domain_or_email or "").strip().lower()
        if not clean:
            return False
        if "@" in clean:
            dom = clean.split("@")[-1]
            row = self.conn.execute(
                "SELECT 1 FROM ignore_list WHERE LOWER(email) = ? OR LOWER(domain) = ? LIMIT 1",
                (clean, dom),
            ).fetchone()
            return row is not None
        else:
            dom = clean_domain(clean) or clean
            row = self.conn.execute(
                "SELECT 1 FROM ignore_list WHERE LOWER(domain) = ? LIMIT 1",
                (dom,),
            ).fetchone()
            return row is not None

    def domain_exists(self, domain: str) -> bool:
        domain = clean_domain(domain)
        if not domain:
            return True
        if domain in NON_STAFFING_DOMAINS or self.is_ignored(domain):
            return True
        row = self.conn.execute(
            "SELECT 1 FROM companies WHERE domain = ? LIMIT 1",
            (domain,),
        ).fetchone()
        return row is not None

    def upsert_company(
        self,
        *,
        name: str,
        website: str,
        search_query_id: int | None,
        industry: str = "us_it_staffing",
        email_status: str = "pending",
        notes: str = "",
        domain: str | None = None,
        scrape_source: str = "",
    ) -> int | None:
        domain = (domain or "").strip() or clean_domain(website)
        if not domain or domain in NON_STAFFING_DOMAINS or self.is_ignored(domain):
            return None
        if not scrape_source and search_query_id is not None:
            scrape_source = SCRAPE_SOURCE_GOOGLE
        now = utc_now()
        cur = self.conn.execute(
            """
            INSERT INTO companies
                (name, website, domain, industry, search_query_id, email_status,
                 scraped_at, notes, scrape_source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(domain) DO UPDATE SET
                name = COALESCE(excluded.name, companies.name),
                website = COALESCE(excluded.website, companies.website),
                industry = COALESCE(companies.industry, excluded.industry),
                scraped_at = excluded.scraped_at,
                notes = CASE
                    WHEN excluded.notes != '' THEN excluded.notes
                    ELSE companies.notes
                END,
                scrape_source = CASE
                    WHEN excluded.scrape_source != '' THEN excluded.scrape_source
                    ELSE companies.scrape_source
                END
            """,
            (
                name or domain,
                website,
                domain,
                industry,
                search_query_id,
                email_status,
                now,
                notes,
                scrape_source,
            ),
        )
        self.conn.commit()
        if cur.lastrowid:
            return int(cur.lastrowid)
        row = self.conn.execute(
            "SELECT id FROM companies WHERE domain = ?",
            (domain,),
        ).fetchone()
        return int(row["id"]) if row else None

    def add_company_email(self, company_id: int, email: str, source_page: str) -> bool:
        email = (email or "").strip().lower()
        if not email:
            return False
        cur = self.conn.execute(
            """
            INSERT OR IGNORE INTO company_emails (company_id, email, source_page, found_at)
            VALUES (?, ?, ?, ?)
            """,
            (company_id, email, source_page, utc_now()),
        )
        if cur.rowcount:
            self.conn.execute(
                "UPDATE companies SET email_status = 'found' WHERE id = ?",
                (company_id,),
            )
            self.conn.commit()
            return True
        self.conn.commit()
        return False

    def mark_company_no_email(self, company_id: int) -> None:
        self.conn.execute(
            """
            UPDATE companies
            SET email_status = 'no_email', scraped_at = ?
            WHERE id = ?
            """,
            (utc_now(), company_id),
        )
        self.conn.commit()

    def mark_company_no_website(self, company_id: int) -> None:
        self.conn.execute(
            """
            UPDATE companies
            SET email_status = 'no_website', website = '', scraped_at = ?
            WHERE id = ?
            """,
            (utc_now(), company_id),
        )
        self.conn.commit()

    def mark_company_scrape_source(self, company_id: int, scrape_source: str) -> None:
        source = (scrape_source or "").strip().lower()
        if not source:
            return
        self.conn.execute(
            "UPDATE companies SET scrape_source = ? WHERE id = ?",
            (source, company_id),
        )
        self.conn.commit()

    def dice_employer_processed(self, employer_name: str) -> bool:
        name = (employer_name or "").strip()
        if not name:
            return True
        domain = dice_employer_domain(name)
        if self.domain_exists(domain):
            return True
        row = self.conn.execute(
            """
            SELECT 1 FROM companies
            WHERE lower(trim(name)) = lower(trim(?))
               OR notes LIKE ?
               OR (scrape_source = ? AND lower(trim(name)) = lower(trim(?)))
            LIMIT 1
            """,
            (name, f"%dice_employer:{name}%", SCRAPE_SOURCE_DICE, name),
        ).fetchone()
        return row is not None

    def _email_priority(self, email: str) -> int:
        local = email.split("@", 1)[0].lower()
        preferred = (
            "info",
            "contact",
            "enquiries",
            "inquiry",
            "hello",
            "admin",
            "support",
            "sales",
            "office",
        )
        if local in preferred:
            return preferred.index(local)
        if local.startswith("info") or local.startswith("contact"):
            return 2
        return 100

    def _pending_send_candidates(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT ce.email, ce.company_id, c.name AS company_name, c.domain,
                   c.website, c.industry, c.notes, c.scrape_source, ce.source_page
            FROM company_emails ce
            JOIN companies c ON c.id = ce.company_id
            LEFT JOIN email_sent es ON lower(es.email) = lower(ce.email)
            WHERE es.id IS NULL
            ORDER BY ce.company_id ASC, ce.id ASC
            """
        ).fetchall()

        best_by_company: dict[int, dict[str, Any]] = {}
        for row in rows:
            item = dict(row)
            cid = int(item["company_id"])
            email = item["email"]
            score = self._email_priority(email)
            current = best_by_company.get(cid)
            if current is None or score < current["_priority"]:
                item["_priority"] = score
                best_by_company[cid] = item

        ordered = sorted(best_by_company.values(), key=lambda x: (x["_priority"], x["company_id"]))
        out: list[dict[str, Any]] = []
        for item in ordered:
            item.pop("_priority", None)
            out.append(item)
        return out

    def pending_send_queue(
        self,
        limit: int = 50,
        *,
        ensure_industry: str | None = None,
        min_from_industry: int = 0,
        min_from_dice: int = 0,
        industry_reserves: dict[str, int] | None = None,
    ) -> list[dict[str, Any]]:
        candidates = self._pending_send_candidates()
        if limit <= 0:
            return []

        queue: list[dict[str, Any]] = []
        seen_emails: set[str] = set()

        def _add_items(items: list[dict[str, Any]], max_count: int | None = None) -> int:
            added = 0
            for item in items:
                if max_count is not None and added >= max_count:
                    break
                if len(queue) >= limit:
                    break
                email = (item.get("email") or "").lower()
                if not email or email in seen_emails:
                    continue
                queue.append(item)
                seen_emails.add(email)
                added += 1
            return added

        dice_reserve = max(0, int(min_from_dice or 0))
        if dice_reserve > 0:
            dice_items = [item for item in candidates if is_dice_contact(item)]
            _add_items(dice_items, dice_reserve)

        for iid, reserve_count in (industry_reserves or {}).items():
            key = (iid or "").strip().lower()
            count = max(0, int(reserve_count or 0))
            if not key or count <= 0:
                continue
            industry_items = [
                item for item in candidates if (item.get("industry") or "").lower() == key
            ]
            _add_items(industry_items, count)

        industry_key = (ensure_industry or "").strip().lower()
        industry_reserve = max(0, int(min_from_industry or 0))
        if industry_key and industry_reserve > 0:
            industry_items = [
                item
                for item in candidates
                if (item.get("industry") or "").lower() == industry_key
            ]
            _add_items(industry_items, industry_reserve)

        google_in_queue = sum(1 for item in queue if not is_dice_contact(item))
        google_reserve = max(0, (limit - dice_reserve) - google_in_queue)
        if google_reserve > 0:
            google_items = [item for item in candidates if not is_dice_contact(item)]
            _add_items(google_items, google_reserve)

        _add_items(candidates)
        return queue[:limit]

    def record_email_sent(
        self,
        *,
        email: str,
        company_id: int | None,
        company_name: str,
        from_profile: str,
        subject: str,
        status: str = "sent",
        error_message: str = "",
        message_id: str = "",
    ) -> None:
        self.conn.execute(
            """
            INSERT OR REPLACE INTO email_sent
                (email, company_id, company_name, from_profile, subject,
                 status, error_message, sent_at, message_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                email.lower(),
                company_id,
                company_name,
                from_profile,
                subject,
                status,
                error_message,
                utc_now() if status == "sent" else None,
                (message_id or "").strip() or None,
            ),
        )
        if status == "sent" and subject:
            self.ensure_campaign_subject(subject)
        self.conn.commit()

    def cleanup_non_staffing_data(self, *, dry_run: bool = False) -> dict[str, Any]:
        """Remove CA Connect, wrong industries, and non-employer junk domains."""
        ids: set[int] = set()
        reasons: dict[int, str] = {}

        def _mark(rows: list[sqlite3.Row], reason: str) -> None:
            for row in rows:
                cid = int(row["id"])
                ids.add(cid)
                reasons[cid] = reason

        _mark(
            self.conn.execute(
                """
                SELECT id FROM companies
                WHERE industry != ?
                   OR scrape_source NOT IN (?, ?)
                   OR domain LIKE 'caconnect.icai.org.%'
                   OR lower(notes) LIKE '%ca connect%'
                """,
                ("us_it_staffing", SCRAPE_SOURCE_GOOGLE, SCRAPE_SOURCE_DICE),
            ).fetchall(),
            "not_staffing_industry_or_source",
        )

        junk_domains = tuple(sorted(NON_STAFFING_DOMAINS))
        if junk_domains:
            placeholders = ",".join("?" for _ in junk_domains)
            _mark(
                self.conn.execute(
                    f"SELECT id, domain FROM companies WHERE domain IN ({placeholders})",
                    junk_domains,
                ).fetchall(),
                "junk_non_staffing_domain",
            )

        _mark(
            self.conn.execute(
                """
                SELECT id FROM companies
                WHERE scrape_source = ''
                  AND NOT (notes LIKE '%dice_employer:%' OR domain LIKE 'dice.employer.%')
                """
            ).fetchall(),
            "legacy_unknown_source",
        )

        stats: dict[str, Any] = {
            "dry_run": dry_run,
            "companies_removed": len(ids),
            "company_emails_removed": 0,
            "email_sent_removed": 0,
            "search_queries_removed": 0,
            "removed_domains": [],
        }
        if not ids:
            return stats

        id_list = sorted(ids)
        stats["removed_domains"] = [
            row["domain"]
            for row in self.conn.execute(
                f"SELECT domain FROM companies WHERE id IN ({','.join('?' for _ in id_list)})",
                id_list,
            ).fetchall()
        ]

        if dry_run:
            stats["reasons"] = {str(k): v for k, v in reasons.items()}
            return stats

        email_rows = self.conn.execute(
            f"SELECT email FROM company_emails WHERE company_id IN ({','.join('?' for _ in id_list)})",
            id_list,
        ).fetchall()
        orphan_emails = [row[0] for row in email_rows]

        cur = self.conn.execute(
            f"DELETE FROM company_emails WHERE company_id IN ({','.join('?' for _ in id_list)})",
            id_list,
        )
        stats["company_emails_removed"] = cur.rowcount

        cur = self.conn.execute(
            f"DELETE FROM email_sent WHERE company_id IN ({','.join('?' for _ in id_list)})",
            id_list,
        )
        stats["email_sent_removed"] = cur.rowcount

        if orphan_emails:
            placeholders = ",".join("?" for _ in orphan_emails)
            cur = self.conn.execute(
                f"DELETE FROM email_sent WHERE lower(email) IN ({placeholders})",
                [e.lower() for e in orphan_emails],
            )
            stats["email_sent_removed"] += cur.rowcount

        cur = self.conn.execute(
            f"DELETE FROM companies WHERE id IN ({','.join('?' for _ in id_list)})",
            id_list,
        )
        stats["companies_removed"] = cur.rowcount

        cur = self.conn.execute(
            "DELETE FROM search_queries WHERE industry != ?",
            ("us_it_staffing",),
        )
        stats["search_queries_removed"] = cur.rowcount

        self.conn.commit()
        return stats

    def count_unsent_recipients(self) -> int:
        return len(self._pending_send_candidates())

    def count_unsent_recipients_for_industry(self, industry_id: str) -> int:
        key = (industry_id or "").strip().lower()
        if not key:
            return 0
        return sum(
            1
            for item in self._pending_send_candidates()
            if (item.get("industry") or "").lower() == key
        )

    def email_already_sent(self, email: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM email_sent WHERE lower(email) = lower(?) AND status = 'sent' LIMIT 1",
            (email,),
        ).fetchone()
        return row is not None

    def last_scraped_company(self) -> dict[str, Any] | None:
        row = self.conn.execute(
            """
            SELECT id, name, domain, website, industry, scraped_at
            FROM companies
            ORDER BY scraped_at DESC, id DESC
            LIMIT 1
            """
        ).fetchone()
        return dict(row) if row else None

    def summary(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for label, sql in {
            "search_queries_pending": "SELECT COUNT(*) FROM search_queries WHERE status='pending'",
            "search_queries_done": "SELECT COUNT(*) FROM search_queries WHERE status='done'",
            "companies_total": "SELECT COUNT(*) FROM companies",
            "companies_with_email": "SELECT COUNT(*) FROM companies WHERE email_status='found'",
            "companies_google": f"SELECT COUNT(*) FROM companies WHERE scrape_source='{SCRAPE_SOURCE_GOOGLE}'",
            "companies_dice": f"SELECT COUNT(*) FROM companies WHERE scrape_source='{SCRAPE_SOURCE_DICE}'",
            "emails_found": "SELECT COUNT(*) FROM company_emails",
            "emails_sent": "SELECT COUNT(*) FROM email_sent WHERE status='sent'",
            "emails_failed": "SELECT COUNT(*) FROM email_sent WHERE status='failed'",
            "replies_forwarded": "SELECT COUNT(*) FROM reply_forwards",
            "campaign_subjects": "SELECT COUNT(*) FROM campaign_subjects",
        }.items():
            out[label] = int(self.conn.execute(sql).fetchone()[0])
        return out

    def summary_by_industry(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT
                c.industry,
                COUNT(*) AS companies_total,
                SUM(CASE WHEN c.email_status = 'found' THEN 1 ELSE 0 END) AS companies_with_email
            FROM companies c
            GROUP BY c.industry
            ORDER BY c.industry ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]
