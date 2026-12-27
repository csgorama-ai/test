"""SQLite persistence for india.gov.in officer contacts."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from email_utils import deobfuscate_email, title_text
from project_paths import DEFAULT_DB

META_KEY_NEXT_INDEX = "next_org_index"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS scrape_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS organizations (
            npi_sanitized_id TEXT PRIMARY KEY,
            npi_alias TEXT NOT NULL DEFAULT '',
            title TEXT NOT NULL DEFAULT '',
            organization_type TEXT NOT NULL DEFAULT '',
            org_email TEXT,
            org_email_normalized TEXT,
            org_phone TEXT,
            address TEXT,
            url TEXT,
            fax TEXT,
            source_url TEXT NOT NULL DEFAULT '',
            officer_count INTEGER NOT NULL DEFAULT 0,
            scraped_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS officers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            npi_sanitized_id TEXT NOT NULL,
            name TEXT NOT NULL DEFAULT '',
            designation TEXT NOT NULL DEFAULT '',
            section_division TEXT NOT NULL DEFAULT '',
            email TEXT,
            email_raw TEXT,
            landline_1 TEXT,
            landline_2 TEXT,
            mobile_1 TEXT,
            mobile_2 TEXT,
            fax TEXT,
            office_address TEXT NOT NULL DEFAULT '',
            display_order INTEGER,
            scraped_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (npi_sanitized_id, name, designation, email_raw, landline_1),
            FOREIGN KEY (npi_sanitized_id) REFERENCES organizations(npi_sanitized_id)
        );

        CREATE INDEX IF NOT EXISTS idx_officers_email ON officers(email);
        CREATE INDEX IF NOT EXISTS idx_officers_org ON officers(npi_sanitized_id);

        CREATE TABLE IF NOT EXISTS email_sent (
            officer_id INTEGER PRIMARY KEY,
            email TEXT NOT NULL,
            organization TEXT NOT NULL DEFAULT '',
            officer_name TEXT NOT NULL DEFAULT '',
            designation TEXT NOT NULL DEFAULT '',
            subject TEXT NOT NULL DEFAULT '',
            is_sent INTEGER NOT NULL DEFAULT 0,
            sent_at TEXT,
            delivery_result TEXT,
            message_id TEXT,
            send_error TEXT,
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            FOREIGN KEY (officer_id) REFERENCES officers(id)
        );

        CREATE INDEX IF NOT EXISTS idx_email_sent_result ON email_sent(delivery_result);
        CREATE INDEX IF NOT EXISTS idx_email_sent_sent_at ON email_sent(sent_at);
        """
    )
    # Database migration for existing databases: check if mobile_1 and mobile_2 are present, add them if missing
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(officers)")
    columns = [row[1] for row in cursor.fetchall()]
    if "mobile_1" not in columns:
        conn.execute("ALTER TABLE officers ADD COLUMN mobile_1 TEXT")
    if "mobile_2" not in columns:
        conn.execute("ALTER TABLE officers ADD COLUMN mobile_2 TEXT")
    conn.commit()


def connect_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    init_db(conn)
    return conn


def get_next_index(conn: sqlite3.Connection, category: str = "ug") -> int:
    key = f"next_org_index_{category}"
    row = conn.execute(
        "SELECT value FROM scrape_meta WHERE key = ?",
        (key,),
    ).fetchone()
    
    # Backward compatibility fallback for category 'ug'
    if not row and category == "ug":
        row = conn.execute(
            "SELECT value FROM scrape_meta WHERE key = ?",
            (META_KEY_NEXT_INDEX,),
        ).fetchone()
        
    if not row:
        return 0
    try:
        return int(row["value"])
    except (TypeError, ValueError):
        return 0


def set_next_index(conn: sqlite3.Connection, index: int, category: str = "ug") -> None:
    key = f"next_org_index_{category}"
    conn.execute(
        """
        INSERT INTO scrape_meta (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (key, str(index)),
    )
    conn.commit()


def count_organizations(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS n FROM organizations").fetchone()
    return int(row["n"])


def count_officers(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS n FROM officers").fetchone()
    return int(row["n"])


def count_officers_with_email(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM officers WHERE email IS NOT NULL AND email != ''"
    ).fetchone()
    return int(row["n"])


def save_organization(
    conn: sqlite3.Connection,
    *,
    org_summary: dict[str, Any],
    detail: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    npi_id = org_summary["npi_sanitized_id"]
    source_url = (
        f"https://www.india.gov.in/directory/contact-directory/central/{npi_id}"
    )
    org_email_raw = (detail or {}).get("email")
    org_email = deobfuscate_email(org_email_raw)
    officers_raw = (detail or {}).get("contact_directory") or []
    officers: list[dict[str, Any]] = []

    conn.execute(
        """
        INSERT INTO organizations (
            npi_sanitized_id, npi_alias, title, organization_type,
            org_email, org_email_normalized, org_phone, address, url, fax,
            source_url, officer_count, scraped_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(npi_sanitized_id) DO UPDATE SET
            npi_alias = excluded.npi_alias,
            title = excluded.title,
            organization_type = excluded.organization_type,
            org_email = excluded.org_email,
            org_email_normalized = excluded.org_email_normalized,
            org_phone = excluded.org_phone,
            address = excluded.address,
            url = excluded.url,
            fax = excluded.fax,
            source_url = excluded.source_url,
            officer_count = excluded.officer_count,
            scraped_at = excluded.scraped_at
        """,
        (
            npi_id,
            org_summary.get("npi_alias") or "",
            (detail or {}).get("title") or org_summary.get("title") or "",
            org_summary.get("organization_type") or "",
            org_email_raw,
            org_email,
            (detail or {}).get("phone_1"),
            (detail or {}).get("address"),
            (detail or {}).get("url"),
            (detail or {}).get("fax"),
            source_url,
            len(officers_raw),
            utc_now(),
        ),
    )

    for item in officers_raw:
        email_raw = item.get("email")
        email = deobfuscate_email(email_raw)
        record = {
            "npi_sanitized_id": npi_id,
            "name": title_text(item.get("name")),
            "designation": title_text(item.get("designation")),
            "section_division": title_text(item.get("section_division")),
            "email": email,
            "email_raw": email_raw,
            "landline_1": item.get("landline_1"),
            "landline_2": item.get("landline_2"),
            "mobile_1": item.get("mobile_1"),
            "mobile_2": item.get("mobile_2"),
            "fax": item.get("fax"),
            "office_address": title_text(item.get("office_address")),
            "display_order": int(item.get("display_order_int") or 0),
            "scraped_at": utc_now(),
        }
        conn.execute(
            """
            INSERT OR IGNORE INTO officers (
                npi_sanitized_id, name, designation, section_division,
                email, email_raw, landline_1, landline_2, mobile_1, mobile_2, fax,
                office_address, display_order, scraped_at
            ) VALUES (
                :npi_sanitized_id, :name, :designation, :section_division,
                :email, :email_raw, :landline_1, :landline_2, :mobile_1, :mobile_2, :fax,
                :office_address, :display_order, :scraped_at
            )
            """,
            record,
        )
        officers.append(record)

    conn.commit()
    return officers


def export_officers_csv(conn: sqlite3.Connection, path: Path) -> int:
    import csv

    rows = conn.execute(
        """
        SELECT
            o.title AS organization,
            o.organization_type,
            o.org_email_normalized AS organization_email,
            o.address AS organization_address,
            o.source_url,
            f.name AS officer_name,
            f.designation,
            f.section_division,
            f.email,
            f.email_raw,
            f.landline_1,
            f.landline_2,
            f.mobile_1,
            f.mobile_2,
            f.fax,
            f.office_address
        FROM officers f
        JOIN organizations o ON o.npi_sanitized_id = f.npi_sanitized_id
        ORDER BY o.title, f.display_order, f.name
        """
    ).fetchall()
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys()) if rows else [
        "organization",
        "organization_type",
        "organization_email",
        "organization_address",
        "source_url",
        "officer_name",
        "designation",
        "section_division",
        "email",
        "email_raw",
        "landline_1",
        "landline_2",
        "mobile_1",
        "mobile_2",
        "fax",
        "office_address",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(dict(row))
    return len(rows)


def count_sendable_officers(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        """
        SELECT COUNT(*) AS n
        FROM officers f
        WHERE f.email IS NOT NULL AND TRIM(f.email) != ''
          AND NOT EXISTS (
            SELECT 1 FROM email_sent es
            WHERE es.officer_id = f.id
              AND es.is_sent = 1
              AND COALESCE(es.delivery_result, '') NOT IN ('api_failed', 'delivery_failed')
          )
        """
    ).fetchone()
    return int(row["n"])


def count_sent_emails(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        """
        SELECT COUNT(*) AS n FROM email_sent
        WHERE is_sent = 1
          AND COALESCE(delivery_result, '') NOT IN ('api_failed', 'delivery_failed')
        """
    ).fetchone()
    return int(row["n"])


def count_sent_today(conn: sqlite3.Connection, start_utc: str, end_utc: str) -> int:
    row = conn.execute(
        """
        SELECT COUNT(*) AS n FROM email_sent
        WHERE is_sent = 1
          AND sent_at >= ?
          AND sent_at <= ?
          AND COALESCE(delivery_result, '') NOT IN ('api_failed', 'delivery_failed')
        """,
        (start_utc, end_utc),
    ).fetchone()
    return int(row["n"])


def fetch_officers_to_send(conn: sqlite3.Connection, limit: int) -> list[sqlite3.Row]:
    """FIFO: oldest unsent officer emails first; retries api/delivery failures."""
    return conn.execute(
        """
        SELECT
            f.id AS officer_id,
            f.email,
            f.name AS officer_name,
            f.designation,
            f.section_division,
            COALESCE(o.title, '') AS organization
        FROM officers f
        JOIN organizations o ON o.npi_sanitized_id = f.npi_sanitized_id
        LEFT JOIN email_sent es ON es.officer_id = f.id
        WHERE f.email IS NOT NULL AND TRIM(f.email) != ''
          AND (
            es.officer_id IS NULL
            OR es.is_sent = 0
            OR COALESCE(es.delivery_result, '') IN ('api_failed', 'delivery_failed')
          )
        ORDER BY f.id
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def record_send_accepted(
    conn: sqlite3.Connection,
    *,
    officer_id: int,
    email: str,
    organization: str,
    officer_name: str,
    designation: str,
    subject: str,
    message_id: str,
) -> None:
    sent_at = utc_now()
    conn.execute(
        """
        INSERT INTO email_sent (
            officer_id, email, organization, officer_name, designation,
            subject, is_sent, sent_at, delivery_result, message_id,
            send_error, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, 'accepted', ?, NULL, ?)
        ON CONFLICT(officer_id) DO UPDATE SET
            email = excluded.email,
            organization = excluded.organization,
            officer_name = excluded.officer_name,
            designation = excluded.designation,
            subject = excluded.subject,
            is_sent = 1,
            sent_at = excluded.sent_at,
            delivery_result = 'accepted',
            message_id = excluded.message_id,
            send_error = NULL,
            updated_at = excluded.updated_at
        """,
        (
            officer_id,
            email,
            organization,
            officer_name,
            designation,
            subject,
            sent_at,
            message_id or None,
            sent_at,
        ),
    )
    conn.commit()


def record_send_api_failure(
    conn: sqlite3.Connection,
    *,
    officer_id: int,
    email: str,
    organization: str,
    officer_name: str,
    designation: str,
    subject: str,
    error_message: str,
) -> None:
    updated_at = utc_now()
    conn.execute(
        """
        INSERT INTO email_sent (
            officer_id, email, organization, officer_name, designation,
            subject, is_sent, sent_at, delivery_result, message_id,
            send_error, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 0, NULL, 'api_failed', NULL, ?, ?)
        ON CONFLICT(officer_id) DO UPDATE SET
            email = excluded.email,
            organization = excluded.organization,
            officer_name = excluded.officer_name,
            designation = excluded.designation,
            subject = excluded.subject,
            is_sent = 0,
            sent_at = NULL,
            delivery_result = 'api_failed',
            send_error = excluded.send_error,
            updated_at = excluded.updated_at
        """,
        (
            officer_id,
            email,
            organization,
            officer_name,
            designation,
            subject,
            error_message[:500],
            updated_at,
        ),
    )
    conn.commit()


def record_delivery_failed(
    conn: sqlite3.Connection,
    officer_id: int,
    *,
    error_message: str,
) -> None:
    updated_at = utc_now()
    conn.execute(
        """
        UPDATE email_sent
        SET is_sent = 0,
            sent_at = NULL,
            delivery_result = 'delivery_failed',
            send_error = ?,
            updated_at = ?
        WHERE officer_id = ?
        """,
        (error_message[:500], updated_at, officer_id),
    )
    conn.commit()


def record_delivery_confirmed(conn: sqlite3.Connection, officer_id: int) -> None:
    updated_at = utc_now()
    conn.execute(
        """
        UPDATE email_sent
        SET delivery_result = 'delivered',
            send_error = NULL,
            updated_at = ?
        WHERE officer_id = ?
        """,
        (updated_at, officer_id),
    )
    conn.commit()


def fetch_rows_for_brevo_audit(
    conn: sqlite3.Connection,
    *,
    days: int = 14,
    limit: int = 200,
) -> list[sqlite3.Row]:
    from datetime import timedelta

    cutoff = (datetime.now(timezone.utc) - timedelta(days=max(days, 1))).strftime("%Y-%m-%d")
    return conn.execute(
        """
        SELECT officer_id, email, organization, message_id, delivery_result, sent_at
        FROM email_sent
        WHERE message_id IS NOT NULL
          AND TRIM(message_id) != ''
          AND delivery_result IN ('accepted', 'success')
          AND (sent_at IS NULL OR substr(sent_at, 1, 10) >= ?)
        ORDER BY sent_at DESC
        LIMIT ?
        """,
        (cutoff, max(limit, 1)),
    ).fetchall()
