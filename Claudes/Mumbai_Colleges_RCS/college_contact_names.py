"""Contact names for the college numbers in Google Contacts (user 2026-12-17).
One place that builds the name, so the CSV export (make_google_contacts_csv.py) and the chat cleanup
(delete_campaign_messages.py) always agree. Every name starts with PREFIX, so a campaign contact is easy to tell
from Sandeep's own contacts, in the phone and in the cleanup.
"""
from __future__ import annotations
import re
import sqlite3

PREFIX = "PHC "          # PlacementHub College
MAX_LEN = 60             # long college names are cut, so they stay readable in the chat list


def contact_name(college: str, number10: str) -> str:
    """'PHC <college name> <last 4 digits>' - the digits keep two numbers of the same college apart."""
    name = re.sub(r"\s+", " ", (college or "").replace(",", " ")).strip() or "College"
    tail = f" {number10[-4:]}"
    return (PREFIX + name)[: MAX_LEN - len(tail)].rstrip(" .-(") + tail


def number10(mobile_formatted: str) -> str:
    d = re.sub(r"\D", "", mobile_formatted or "")
    return d[-10:] if len(d) >= 10 else ""


def college_rows(db_file: str):
    """(name, 10-digit number) for every college mobile in the tracker (tests and landlines left out), one per number."""
    c = sqlite3.connect(db_file, timeout=30)
    rows = c.execute("""SELECT COALESCE(NULLIF(TRIM(college_name), ''), name), mobile_formatted FROM candidates
                        WHERE is_test = 0 AND is_landline = 0 AND status <> 'invalid_number'
                        ORDER BY id""").fetchall()
    c.close()
    seen, out = set(), []
    for college, mob in rows:
        n = number10(mob)
        if len(n) == 10 and n[0] in "6789" and n not in seen:
            seen.add(n)
            out.append((contact_name(college, n), n))
    return out


def name_to_number(db_file: str) -> dict[str, str]:
    """Contact name -> 10-digit number (used by the cleanup to recognise chats shown by name)."""
    return {name: n for name, n in college_rows(db_file)}
