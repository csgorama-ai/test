"""
Generic role-based emails per college domain.

One row per (college, role). Used for validation and outbound send tracking.
"""

from __future__ import annotations

import re
import sqlite3
from urllib.parse import urlparse

GENERIC_ROLES = (
    "placement",
    "tpo",
    "registrar",
    "vc",
    "director",
    "principal",
    "admin",
    "info",
)


def _roles_check_sql() -> str:
    return ", ".join(f"'{role}'" for role in GENERIC_ROLES)


def _email_table_sql() -> str:
    roles = _roles_check_sql()
    return f"""
CREATE TABLE IF NOT EXISTS college_generic_emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    aishe_code TEXT NOT NULL,
    role TEXT NOT NULL CHECK (
        role IN ({roles})
    ),
    domain TEXT NOT NULL,
    email TEXT NOT NULL,
    validation_result TEXT,
    validated_at TEXT,
    is_sent INTEGER NOT NULL DEFAULT 0 CHECK (is_sent IN (0, 1)),
    sent_at TEXT,
    delivery_result TEXT CHECK (
        delivery_result IS NULL
        OR delivery_result IN (
            'success', 'bounce', 'accepted', 'delivered',
            'api_failed', 'delivery_failed'
        )
    ),
    message_id TEXT,
    send_error TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (aishe_code) REFERENCES colleges (aishe_code),
    UNIQUE (aishe_code, role),
    UNIQUE (email)
);

CREATE INDEX IF NOT EXISTS idx_college_generic_emails_pending_validation
    ON college_generic_emails (aishe_code)
    WHERE validation_result IS NULL;

CREATE INDEX IF NOT EXISTS idx_college_generic_emails_pending_send
    ON college_generic_emails (aishe_code)
    WHERE is_sent = 0;

CREATE INDEX IF NOT EXISTS idx_college_generic_emails_aishe
    ON college_generic_emails (aishe_code);
"""


EMAIL_TABLE_SQL = _email_table_sql()


def _table_needs_role_migration(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='college_generic_emails'"
    ).fetchone()
    if not row or not row[0]:
        return False
    ddl = row[0].lower()
    return "placement" not in ddl or "info" not in ddl


def migrate_generic_email_roles(conn: sqlite3.Connection) -> bool:
    """Expand role CHECK constraint when new generic roles are added."""
    if not _table_needs_role_migration(conn):
        return False

    roles = _roles_check_sql()
    conn.executescript(
        f"""
        PRAGMA foreign_keys=OFF;
        BEGIN;
        CREATE TABLE college_generic_emails_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            aishe_code TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ({roles})),
            domain TEXT NOT NULL,
            email TEXT NOT NULL,
            validation_result TEXT,
            validated_at TEXT,
            is_sent INTEGER NOT NULL DEFAULT 0 CHECK (is_sent IN (0, 1)),
            sent_at TEXT,
            delivery_result TEXT CHECK (
                delivery_result IS NULL
                OR delivery_result IN (
                    'success', 'bounce', 'accepted', 'delivered',
                    'api_failed', 'delivery_failed'
                )
            ),
            message_id TEXT,
            send_error TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            FOREIGN KEY (aishe_code) REFERENCES colleges (aishe_code),
            UNIQUE (aishe_code, role),
            UNIQUE (email)
        );
        INSERT INTO college_generic_emails_new (
            id, aishe_code, role, domain, email,
            validation_result, validated_at, is_sent, sent_at,
            delivery_result, message_id, send_error, created_at, updated_at
        )
        SELECT
            id, aishe_code, role, domain, email,
            validation_result, validated_at, is_sent, sent_at,
            delivery_result, NULL, NULL, created_at, updated_at
        FROM college_generic_emails;
        DROP TABLE college_generic_emails;
        ALTER TABLE college_generic_emails_new RENAME TO college_generic_emails;
        CREATE INDEX IF NOT EXISTS idx_college_generic_emails_pending_validation
            ON college_generic_emails (aishe_code)
            WHERE validation_result IS NULL;
        CREATE INDEX IF NOT EXISTS idx_college_generic_emails_pending_send
            ON college_generic_emails (aishe_code)
            WHERE is_sent = 0;
        CREATE INDEX IF NOT EXISTS idx_college_generic_emails_aishe
            ON college_generic_emails (aishe_code);
        COMMIT;
        PRAGMA foreign_keys=ON;
        """
    )
    conn.commit()
    return True


def init_email_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(_email_table_sql())
    migrate_generic_email_roles(conn)
    migrate_send_tracking_columns(conn)
    conn.commit()


def migrate_send_tracking_columns(conn: sqlite3.Connection) -> None:
    """Add message_id / send_error and expand delivery_result values on existing DBs."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(college_generic_emails)")}
    if not cols:
        return

    if "message_id" not in cols:
        conn.execute("ALTER TABLE college_generic_emails ADD COLUMN message_id TEXT")
    if "send_error" not in cols:
        conn.execute("ALTER TABLE college_generic_emails ADD COLUMN send_error TEXT")

    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='college_generic_emails'"
    ).fetchone()
    ddl = (row[0] or "").lower() if row else ""
    if "api_failed" in ddl and "message_id" in ddl:
        return

    roles = _roles_check_sql()
    conn.executescript(
        f"""
        PRAGMA foreign_keys=OFF;
        BEGIN;
        CREATE TABLE college_generic_emails_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            aishe_code TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ({roles})),
            domain TEXT NOT NULL,
            email TEXT NOT NULL,
            validation_result TEXT,
            validated_at TEXT,
            is_sent INTEGER NOT NULL DEFAULT 0 CHECK (is_sent IN (0, 1)),
            sent_at TEXT,
            delivery_result TEXT CHECK (
                delivery_result IS NULL
                OR delivery_result IN (
                    'success', 'bounce', 'accepted', 'delivered',
                    'api_failed', 'delivery_failed'
                )
            ),
            message_id TEXT,
            send_error TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            FOREIGN KEY (aishe_code) REFERENCES colleges (aishe_code),
            UNIQUE (aishe_code, role),
            UNIQUE (email)
        );
        INSERT INTO college_generic_emails_new (
            id, aishe_code, role, domain, email,
            validation_result, validated_at, is_sent, sent_at,
            delivery_result, message_id, send_error, created_at, updated_at
        )
        SELECT
            id, aishe_code, role, domain, email,
            validation_result, validated_at, is_sent, sent_at,
            delivery_result, message_id, send_error, created_at, updated_at
        FROM college_generic_emails;
        DROP TABLE college_generic_emails;
        ALTER TABLE college_generic_emails_new RENAME TO college_generic_emails;
        CREATE INDEX IF NOT EXISTS idx_college_generic_emails_pending_validation
            ON college_generic_emails (aishe_code)
            WHERE validation_result IS NULL;
        CREATE INDEX IF NOT EXISTS idx_college_generic_emails_pending_send
            ON college_generic_emails (aishe_code)
            WHERE is_sent = 0;
        CREATE INDEX IF NOT EXISTS idx_college_generic_emails_aishe
            ON college_generic_emails (aishe_code);
        COMMIT;
        PRAGMA foreign_keys=ON;
        """
    )


def domain_from_web_url(web_url: str) -> str | None:
    """Extract a hostname suitable for generic addresses (e.g. mjcollege.kces.in)."""
    raw = (web_url or "").strip()
    if not raw:
        return None

    candidate = raw if "://" in raw else f"https://{raw}"
    try:
        host = urlparse(candidate).hostname
    except ValueError:
        return None
    if not host:
        host = raw.split("/")[0].split("?")[0].strip()

    host = host.lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    if not host or "." not in host:
        return None
    if not re.match(r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$", host):
        return None
    return host


def generic_email(role: str, domain: str) -> str:
    return f"{role}@{domain}"


def populate_generic_emails(
    conn: sqlite3.Connection,
    *,
    limit: int | None = None,
    only_missing: bool = True,
) -> tuple[int, int, int]:
    """
    Insert generic emails for colleges with a parseable web_url domain.

    With only_missing=True, adds any missing roles per college (INSERT OR IGNORE).
    Returns (colleges_seen, colleges_with_domain, rows_inserted).
    """
    init_email_tables(conn)

    sql = """
        SELECT aishe_code, web_url
        FROM colleges
        WHERE length(trim(web_url)) > 0
    """
    if limit is not None:
        sql += f" LIMIT {int(limit)}"

    insert_sql = """
        INSERT OR IGNORE INTO college_generic_emails (
            aishe_code, role, domain, email
        ) VALUES (?, ?, ?, ?)
    """

    colleges_seen = 0
    colleges_with_domain = 0
    rows_inserted = 0

    for row in conn.execute(sql):
        colleges_seen += 1
        aishe_code = row[0]
        domain = domain_from_web_url(row[1])
        if not domain:
            continue
        colleges_with_domain += 1

        roles = GENERIC_ROLES
        if only_missing:
            existing_roles = {
                r[0]
                for r in conn.execute(
                    "SELECT role FROM college_generic_emails WHERE aishe_code = ?",
                    (aishe_code,),
                )
            }
            roles = tuple(r for r in GENERIC_ROLES if r not in existing_roles)
            if not roles:
                continue

        for role in roles:
            email = generic_email(role, domain)
            cur = conn.execute(insert_sql, (aishe_code, role, domain, email))
            if cur.rowcount:
                rows_inserted += 1

    conn.commit()
    return colleges_seen, colleges_with_domain, rows_inserted
