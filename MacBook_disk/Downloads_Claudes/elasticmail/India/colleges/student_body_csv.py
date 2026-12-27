"""CSV snapshot for student-body campaign sends (avoids locking faculty_emails.db).

Export while scrape runs → send/update CSV → later import tracking back into SQLite.
"""

from __future__ import annotations

import csv
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Optional

CSV_FIELDS = [
    "aishe_code",
    "college_name",
    "email",
    "role_tag",
    "source_row_id",
    "entity_key",
    "status",
    "error_message",
    "message_id",
    "sent_at",
    "subject",
    "from_profile",
]

DEFAULT_ROLES = (
    "student_council",
    "students_union",
    "sac",
    "e_cell",
    "placement_cell",
)

DONE_STATUSES = frozenset({"sent", "invalid"})


def _connect(db_path: Path, timeout: float = 60.0) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=timeout)
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA busy_timeout = {int(timeout * 1000)}")
    return conn


def export_student_body_csv(
    db_path: Path,
    csv_path: Path,
    role_tags: Iterable[str] = DEFAULT_ROLES,
) -> int:
    """Snapshot current student_body_emails rows into CSV (preserves existing tracking)."""
    roles = [r.strip() for r in role_tags if str(r).strip()]
    conn = _connect(db_path)
    try:
        if roles:
            marks = ",".join("?" * len(roles))
            rows = conn.execute(
                f"""
                SELECT id, aishe_code, college_name, email, role_tag
                FROM student_body_emails
                WHERE email IS NOT NULL AND TRIM(email) != ''
                  AND role_tag IN ({marks})
                ORDER BY id ASC
                """,
                roles,
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, aishe_code, college_name, email, role_tag
                FROM student_body_emails
                WHERE email IS NOT NULL AND TRIM(email) != ''
                ORDER BY id ASC
                """
            ).fetchall()
    finally:
        conn.close()

    prior: dict[str, dict[str, str]] = {}
    if csv_path.is_file():
        with csv_path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                key = (row.get("entity_key") or "").strip()
                if key:
                    prior[key] = row

    out_rows: list[dict[str, str]] = []
    for r in rows:
        aishe = (r["aishe_code"] or "").strip()
        entity_key = f"{aishe}:sb:{r['id']}"
        old = prior.get(entity_key) or {}
        out_rows.append({
            "aishe_code": aishe,
            "college_name": (r["college_name"] or "").strip(),
            "email": (r["email"] or "").strip().lower(),
            "role_tag": (r["role_tag"] or "").strip(),
            "source_row_id": str(r["id"]),
            "entity_key": entity_key,
            "status": (old.get("status") or "").strip(),
            "error_message": (old.get("error_message") or "").strip(),
            "message_id": (old.get("message_id") or "").strip(),
            "sent_at": (old.get("sent_at") or "").strip(),
            "subject": (old.get("subject") or "").strip(),
            "from_profile": (old.get("from_profile") or "").strip(),
        })

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = csv_path.with_suffix(csv_path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(out_rows)
    tmp.replace(csv_path)
    return len(out_rows)


def load_csv_rows(csv_path: Path) -> list[dict[str, str]]:
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save_csv_rows(csv_path: Path, rows: list[dict[str, str]]) -> None:
    tmp = csv_path.with_suffix(csv_path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") or "" for k in CSV_FIELDS})
    tmp.replace(csv_path)


def dedupe_campaign_csv(
    csv_path: Path,
    *,
    max_email_college_count: int = 8,
    dry_run: bool = False,
) -> dict[str, int]:
    """Rewrite CSV to one row per email; drop junk multi-college addresses.

    Prefer a row already marked sent/invalid when collapsing duplicates.
    """
    rows = load_csv_rows(csv_path)
    by_email_colleges: dict[str, set[str]] = {}
    for row in rows:
        email = (row.get("email") or "").strip().lower()
        if not email:
            continue
        aishe = (row.get("aishe_code") or "").strip() or (row.get("college_name") or "").strip()
        by_email_colleges.setdefault(email, set()).add(aishe)

    junk = {
        email for email, colleges in by_email_colleges.items()
        if max_email_college_count > 0 and len(colleges) > int(max_email_college_count)
    }

    # email -> best row (prefer done statuses)
    best: dict[str, dict[str, str]] = {}
    skipped_blank = 0
    skipped_junk = 0
    for row in rows:
        email = (row.get("email") or "").strip().lower()
        if not email:
            skipped_blank += 1
            continue
        if email in junk:
            skipped_junk += 1
            continue
        row = {k: (row.get(k, "") or "") for k in CSV_FIELDS}
        row["email"] = email
        prev = best.get(email)
        if prev is None:
            best[email] = row
            continue
        prev_done = (prev.get("status") or "").strip().lower() in DONE_STATUSES
        cur_done = (row.get("status") or "").strip().lower() in DONE_STATUSES
        if cur_done and not prev_done:
            best[email] = row

    kept = list(best.values())
    # Stable-ish order: sent first, then blank, by entity_key
    def _sort_key(r: dict[str, str]):
        st = (r.get("status") or "").strip().lower()
        rank = 0 if st in DONE_STATUSES else 1
        return (rank, r.get("entity_key") or "", r.get("email") or "")

    kept.sort(key=_sort_key)
    stats = {
        "input_rows": len(rows),
        "kept_rows": len(kept),
        "dropped_duplicate": max(0, len(rows) - skipped_blank - skipped_junk - len(kept)),
        "dropped_blank": skipped_blank,
        "dropped_junk": skipped_junk,
        "junk_emails": len(junk),
        "already_sent": sum(
            1 for r in kept if (r.get("status") or "").strip().lower() in DONE_STATUSES
        ),
        "unsent": sum(
            1 for r in kept if (r.get("status") or "").strip().lower() not in DONE_STATUSES
        ),
    }
    if not dry_run:
        save_csv_rows(csv_path, kept)
    return stats


def get_csv_candidates(
    csv_path: Path,
    run_limit: int,
    already_blocked: set[str],
    gmail_only: bool = False,
    clean_email=None,
    is_gmail=None,
) -> list[dict[str, Any]]:
    rows = load_csv_rows(csv_path)
    candidates = []
    seen = set()
    for row in rows:
        status = (row.get("status") or "").strip().lower()
        if status in DONE_STATUSES:
            continue
        email_raw = (row.get("email") or "").strip()
        email = clean_email(email_raw) if clean_email else email_raw.lower()
        if not email or email in already_blocked or email in seen:
            continue
        if gmail_only and is_gmail and not is_gmail(email):
            continue
        seen.add(email)
        candidates.append({
            "email": email,
            "company_name": (row.get("college_name") or "").strip() or "your college",
            "entity_key": (row.get("entity_key") or "").strip(),
            "website": "",
            "_csv_entity_key": (row.get("entity_key") or "").strip(),
        })
        if len(candidates) >= max(1, int(run_limit)):
            break
    return candidates


class CsvStatusStore:
    """In-memory CSV tracking — flush to disk every N updates (avoids rewrite per send)."""

    def __init__(self, csv_path: Path, flush_every: int = 25):
        self.csv_path = Path(csv_path)
        self.flush_every = max(1, int(flush_every))
        self.rows = load_csv_rows(self.csv_path)
        self._dirty = 0

    def update(
        self,
        entity_key: str,
        email: str,
        status: str,
        *,
        subject: str = "",
        error_message: str = "",
        message_id: str = "",
        from_profile: str = "",
        force_flush: bool = False,
    ) -> None:
        key = (entity_key or "").strip()
        email_l = (email or "").strip().lower()
        updated = False
        for row in self.rows:
            match = (
                (key and (row.get("entity_key") or "").strip() == key)
                or ((row.get("email") or "").strip().lower() == email_l)
            )
            if not match:
                continue
            row["status"] = status
            row["error_message"] = error_message or ""
            row["message_id"] = message_id or ""
            row["subject"] = subject or row.get("subject") or ""
            row["from_profile"] = from_profile or row.get("from_profile") or ""
            if status in DONE_STATUSES or status == "failed":
                row["sent_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            updated = True
            break
        if not updated:
            self.rows.append({
                "aishe_code": "",
                "college_name": "",
                "email": email_l,
                "role_tag": "",
                "source_row_id": "",
                "entity_key": key or f"email:{email_l}",
                "status": status,
                "error_message": error_message or "",
                "message_id": message_id or "",
                "sent_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "subject": subject or "",
                "from_profile": from_profile or "",
            })
        self._dirty += 1
        if force_flush or self._dirty >= self.flush_every:
            self.flush()

    def flush(self) -> None:
        if self._dirty <= 0:
            return
        last_err: Optional[Exception] = None
        for attempt in range(1, 6):
            try:
                save_csv_rows(self.csv_path, self.rows)
                self._dirty = 0
                return
            except OSError as e:
                last_err = e
                time.sleep(min(0.5 * attempt, 3))
        if last_err:
            raise last_err


def update_csv_status(
    csv_path: Path,
    entity_key: str,
    email: str,
    status: str,
    *,
    subject: str = "",
    error_message: str = "",
    message_id: str = "",
    from_profile: str = "",
    store: Optional[CsvStatusStore] = None,
) -> None:
    """Update one row by entity_key (fallback: email). Prefer CsvStatusStore for speed."""
    if store is not None:
        store.update(
            entity_key,
            email,
            status,
            subject=subject,
            error_message=error_message,
            message_id=message_id,
            from_profile=from_profile,
        )
        return
    store = CsvStatusStore(Path(csv_path), flush_every=1)
    store.update(
        entity_key,
        email,
        status,
        subject=subject,
        error_message=error_message,
        message_id=message_id,
        from_profile=from_profile,
        force_flush=True,
    )


def import_csv_tracking_to_db(
    csv_path: Path,
    db_path: Path,
    tracking_table: str = "email_sent_campaign_5",
) -> dict[str, int]:
    """Write CSV status rows into the SQLite tracking table after scrape finishes."""
    rows = load_csv_rows(csv_path)
    conn = _connect(db_path)
    try:
        conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {tracking_table} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE,
                company_name TEXT,
                from_profile TEXT,
                subject TEXT,
                status TEXT,
                error_message TEXT,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                message_id TEXT,
                entity_key TEXT
            )
        """)
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({tracking_table})")}
        if "entity_key" not in cols:
            conn.execute(f"ALTER TABLE {tracking_table} ADD COLUMN entity_key TEXT")
        inserted = updated = skipped = 0
        for row in rows:
            status = (row.get("status") or "").strip().lower()
            if status not in {"sent", "failed", "invalid"}:
                skipped += 1
                continue
            email = (row.get("email") or "").strip().lower()
            if not email:
                skipped += 1
                continue
            cur = conn.execute(
                f"SELECT id FROM {tracking_table} WHERE LOWER(TRIM(email)) = ?",
                (email,),
            ).fetchone()
            vals = (
                email,
                (row.get("college_name") or "").strip(),
                (row.get("from_profile") or "").strip(),
                (row.get("subject") or "").strip(),
                status,
                (row.get("error_message") or "").strip() or None,
                (row.get("message_id") or "").strip() or None,
                (row.get("entity_key") or "").strip() or None,
                (row.get("sent_at") or "").strip() or None,
            )
            if cur:
                conn.execute(
                    f"""
                    UPDATE {tracking_table}
                    SET company_name=?, from_profile=?, subject=?, status=?,
                        error_message=?, message_id=?, entity_key=?,
                        sent_at=COALESCE(?, sent_at)
                    WHERE id=?
                    """,
                    (*vals[1:8], vals[8], cur[0]),
                )
                updated += 1
            else:
                conn.execute(
                    f"""
                    INSERT INTO {tracking_table}
                        (email, company_name, from_profile, subject, status,
                         error_message, message_id, entity_key, sent_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP))
                    """,
                    vals,
                )
                inserted += 1
        conn.commit()
        return {"inserted": inserted, "updated": updated, "skipped": skipped}
    finally:
        conn.close()
