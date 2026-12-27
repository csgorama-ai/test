"""SQLite tables for India college postal addresses (envelope labels).

Lives in faculty_emails.db. colleges table is not altered.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Optional

ADDRESS_SCHEMA = """
CREATE TABLE IF NOT EXISTS college_postal_addresses (
    aishe_code TEXT PRIMARY KEY,
    college_name TEXT NOT NULL,
    addressee TEXT NOT NULL DEFAULT 'E-Cell, Care of Director',
    street_line TEXT,
    district TEXT,
    state TEXT,
    pin TEXT,
    phone TEXT,
    label_text TEXT NOT NULL,
    source_url TEXT,
    status TEXT NOT NULL DEFAULT 'found',
    -- found | none | failed | no_website
    scraped_at TEXT NOT NULL DEFAULT (datetime('now')),
    exported_at TEXT,
    export_batch TEXT,
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE TABLE IF NOT EXISTS address_search_queue (
    aishe_code TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    -- pending | running | found | none | failed | no_website
    last_error TEXT,
    scraped_at TEXT,
    FOREIGN KEY (aishe_code) REFERENCES colleges(aishe_code)
);

CREATE INDEX IF NOT EXISTS idx_address_queue_status ON address_search_queue(status);
CREATE INDEX IF NOT EXISTS idx_postal_pin ON college_postal_addresses(pin);
"""

ADDRESSEE_DEFAULT = "E-Cell, Care of Director"


def init_address_schema(conn: sqlite3.Connection) -> int:
    conn.executescript(ADDRESS_SCHEMA)
    before = conn.execute("SELECT COUNT(*) FROM address_search_queue").fetchone()[0]
    conn.execute(
        "INSERT OR IGNORE INTO address_search_queue (aishe_code) SELECT aishe_code FROM colleges"
    )
    conn.execute(
        "UPDATE address_search_queue SET status = 'pending' WHERE status = 'running'"
    )
    conn.commit()
    return conn.execute("SELECT COUNT(*) FROM address_search_queue").fetchone()[0] - before


def format_label_text(
    college_name: str,
    *,
    street_line: str = "",
    district: str = "",
    state: str = "",
    pin: str = "",
    phone: str = "",
    addressee: str = ADDRESSEE_DEFAULT,
) -> str:
    lines = [addressee.strip() or ADDRESSEE_DEFAULT, (college_name or "").strip() or "College"]
    if (street_line or "").strip():
        lines.append(street_line.strip())
    if (district or "").strip():
        lines.append(district.strip())
    state_s = (state or "").strip()
    pin_s = (pin or "").strip()
    if state_s and pin_s:
        lines.append(f"{state_s} – {pin_s}")
    elif state_s:
        lines.append(state_s)
    elif pin_s:
        lines.append(pin_s)
    if (phone or "").strip():
        lines.append(f"Phone: {phone.strip()}")
    return "\n".join(lines)


def _place_filter(states: Optional[list[str]], districts: Optional[list[str]]) -> tuple[str, list[str]]:
    extra, params = "", []
    if states:
        extra += f" AND LOWER(TRIM(c.state)) IN ({','.join('?' * len(states))})"
        params += [s.strip().lower() for s in states]
    if districts:
        extra += f" AND LOWER(TRIM(c.district)) IN ({','.join('?' * len(districts))})"
        params += [d.strip().lower() for d in districts]
    return extra, params


def count_pending(
    conn: sqlite3.Connection,
    states: Optional[list[str]] = None,
    districts: Optional[list[str]] = None,
) -> int:
    extra, params = _place_filter(states, districts)
    return conn.execute(
        f"""
        SELECT COUNT(*) FROM address_search_queue q
        JOIN colleges c ON c.aishe_code = q.aishe_code
        WHERE q.status = 'pending' {extra}
        """,
        params,
    ).fetchone()[0]


def claim_colleges(
    conn: sqlite3.Connection,
    limit: int,
    states: Optional[list[str]] = None,
    districts: Optional[list[str]] = None,
) -> list[sqlite3.Row]:
    extra, params = _place_filter(states, districts)
    rows = conn.execute(
        f"""
        SELECT c.aishe_code, c.name, c.state, c.district, c.web_url
        FROM address_search_queue q
        JOIN colleges c ON c.aishe_code = q.aishe_code
        WHERE q.status = 'pending' {extra}
        ORDER BY
            CASE WHEN c.web_url IS NOT NULL AND TRIM(c.web_url) != ''
                      AND LOWER(TRIM(c.web_url)) NOT IN ('na','n/a','nil','-','none','null')
                 THEN 0 ELSE 1 END,
            c.aishe_code
        LIMIT ?
        """,
        params + [limit],
    ).fetchall()
    if rows:
        conn.executemany(
            "UPDATE address_search_queue SET status = 'running' WHERE aishe_code = ?",
            [(r["aishe_code"],) for r in rows],
        )
        conn.commit()
    return rows


def finish_college(
    conn: sqlite3.Connection,
    aishe_code: str,
    status: str,
    error: Optional[str] = None,
) -> None:
    conn.execute(
        "UPDATE address_search_queue SET status = ?, last_error = ?, "
        "scraped_at = datetime('now') WHERE aishe_code = ?",
        (status, error, aishe_code),
    )


def save_address(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO college_postal_addresses
            (aishe_code, college_name, addressee, street_line, district, state, pin,
             phone, label_text, source_url, status, scraped_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        """,
        (
            row["aishe_code"],
            row["college_name"],
            row.get("addressee") or ADDRESSEE_DEFAULT,
            row.get("street_line") or "",
            row.get("district") or "",
            row.get("state") or "",
            row.get("pin") or "",
            row.get("phone") or "",
            row["label_text"],
            row.get("source_url") or "",
            row.get("status") or "found",
        ),
    )


def address_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    out: dict[str, Any] = {}
    out["queue"] = dict(
        conn.execute(
            "SELECT status, COUNT(*) FROM address_search_queue GROUP BY status"
        ).fetchall()
    )
    out["addresses_saved"] = conn.execute(
        "SELECT COUNT(*) FROM college_postal_addresses"
    ).fetchone()[0]
    out["with_pin"] = conn.execute(
        "SELECT COUNT(*) FROM college_postal_addresses WHERE pin IS NOT NULL AND TRIM(pin) != ''"
    ).fetchone()[0]
    out["with_phone"] = conn.execute(
        "SELECT COUNT(*) FROM college_postal_addresses WHERE phone IS NOT NULL AND TRIM(phone) != ''"
    ).fetchone()[0]
    return out
