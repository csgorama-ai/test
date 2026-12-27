"""Collect published emails and phone numbers of MPs, MLAs and MLCs.

Lok Sabha and Rajya Sabha cover every state and Union Territory that has
members of Parliament. Each legislative assembly and legislative council on
the National e-Vidhan Application is read for its current house. A row is
kept only when a page lists an email or a phone number. Addresses are not
guessed.

    python3 scrape_mp_mla.py
    python3 scrape_mp_mla.py --status
    python3 scrape_mp_mla.py --export data/mp_mla_contacts.csv
"""

from __future__ import annotations

import argparse
import csv
import logging
import re
import sqlite3
import sys
import time
from datetime import datetime
from html import unescape
from pathlib import Path
from urllib.parse import urljoin

import httpx

import project_paths  # noqa: F401
from project_paths import DATA_DIR, LOGS_DIR

DB_PATH = DATA_DIR / "mp_mla_contacts.db"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
LS_API = "https://sansad.in/api_ls/member"
RS_API = "https://sansad.in/api_rs/member/sitting-members"
NEVA_MEMBERS = "https://www.loksabha.neva.gov.in/Home/FetchContactDataList"

# Assemblies, then the six Legislative Councils. Union Territories without a
# legislature are covered by their Lok Sabha and Rajya Sabha members.
HOUSES = (
    ("Andhra Pradesh", "Legislative Assembly", "MLA", "https://apa.neva.gov.in"),
    ("Arunachal Pradesh", "Legislative Assembly", "MLA", "https://arla.neva.gov.in"),
    ("Assam", "Legislative Assembly", "MLA", "https://asla.neva.gov.in"),
    ("Bihar", "Legislative Assembly", "MLA", "https://bla.neva.gov.in"),
    ("Chhattisgarh", "Legislative Assembly", "MLA", "https://chg.neva.gov.in"),
    ("Delhi", "Legislative Assembly", "MLA", "https://dla.neva.gov.in"),
    ("Goa", "Legislative Assembly", "MLA", "https://goa.neva.gov.in"),
    ("Gujarat", "Legislative Assembly", "MLA", "https://gujarat.neva.gov.in"),
    ("Haryana", "Legislative Assembly", "MLA", "https://hrla.neva.gov.in"),
    ("Himachal Pradesh", "Legislative Assembly", "MLA", "https://hpvs.neva.gov.in"),
    ("Jammu and Kashmir", "Legislative Assembly", "MLA", "https://jkla.neva.gov.in"),
    ("Jharkhand", "Legislative Assembly", "MLA", "https://jhla.neva.gov.in"),
    ("Karnataka", "Legislative Assembly", "MLA", "https://kla.neva.gov.in"),
    ("Kerala", "Legislative Assembly", "MLA", "https://kerala.neva.gov.in"),
    ("Madhya Pradesh", "Legislative Assembly", "MLA", "https://mpla.neva.gov.in"),
    ("Maharashtra", "Legislative Assembly", "MLA", "https://mhla.neva.gov.in"),
    ("Manipur", "Legislative Assembly", "MLA", "https://manipur.neva.gov.in"),
    ("Meghalaya", "Legislative Assembly", "MLA", "https://mgla.neva.gov.in"),
    ("Mizoram", "Legislative Assembly", "MLA", "https://mizo.neva.gov.in"),
    ("Nagaland", "Legislative Assembly", "MLA", "https://nagaland.neva.gov.in"),
    ("Odisha", "Legislative Assembly", "MLA", "https://odisha.neva.gov.in"),
    ("Puducherry", "Legislative Assembly", "MLA", "https://puddu.neva.gov.in"),
    ("Punjab", "Legislative Assembly", "MLA", "https://pvs.neva.gov.in"),
    ("Rajasthan", "Legislative Assembly", "MLA", "https://raj.neva.gov.in"),
    ("Sikkim", "Legislative Assembly", "MLA", "https://sikkim.neva.gov.in"),
    ("Tamil Nadu", "Legislative Assembly", "MLA", "https://tnla.neva.gov.in"),
    ("Telangana", "Legislative Assembly", "MLA", "https://tsla.neva.gov.in"),
    ("Tripura", "Legislative Assembly", "MLA", "https://tripura.neva.gov.in"),
    ("Uttar Pradesh", "Legislative Assembly", "MLA", "https://upvs.neva.gov.in"),
    ("Uttarakhand", "Legislative Assembly", "MLA", "https://utkh.neva.gov.in"),
    ("West Bengal", "Legislative Assembly", "MLA", "https://wbla.neva.gov.in"),
    ("Andhra Pradesh", "Legislative Council", "MLC", "https://apc.neva.gov.in"),
    ("Bihar", "Legislative Council", "MLC", "https://blc.neva.gov.in"),
    ("Karnataka", "Legislative Council", "MLC", "https://klc.neva.gov.in"),
    ("Maharashtra", "Legislative Council", "MLC", "https://mhlc.neva.gov.in"),
    ("Telangana", "Legislative Council", "MLC", "https://tslc.neva.gov.in"),
    ("Uttar Pradesh", "Legislative Council", "MLC", "https://uplc.neva.gov.in"),
)

EMAIL_RE = re.compile(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", re.I)
MOBILE_RE = re.compile(r"(?<!\d)(?:\+91[\s\-]?|91[\s\-]|0)?([6-9]\d{9})(?!\d)")
LAND_RE = re.compile(r"(?<!\d)(0\d{2,4}[\s\-]?\d{6,8})(?!\d)")
CARD_RE = re.compile(r"FetchMemberList\(\s*16\s*,\s*(\d+)\s*\)")

SCHEMA = """
CREATE TABLE IF NOT EXISTS legislators (
    name TEXT NOT NULL,
    designation TEXT NOT NULL,
    house TEXT NOT NULL,
    state TEXT,
    constituency TEXT,
    email TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    source_url TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (house, email, phone, name)
);
"""


def setup_logging() -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    path = LOGS_DIR / f"mp_mla_{stamp}.log"
    logger = logging.getLogger("mp_mla")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    for handler in (logging.FileHandler(path, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.info("Log file: %s", path)
    return logger


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=60)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        timeout=45,
        verify=False,
    )


def deobfuscate(text: str) -> str:
    text = unescape(text or "")
    text = re.sub(r"\[\s*at\s*\]|\(\s*at\s*\)|\{\s*at\s*\}", "@", text, flags=re.I)
    text = re.sub(r"\[\s*dot\s*\]|\(\s*dot\s*\)|\{\s*dot\s*\}", ".", text, flags=re.I)
    return text


def clean_email(raw: str) -> str:
    match = EMAIL_RE.search(deobfuscate(raw))
    if not match:
        return ""
    email = match.group(0).lower().rstrip(".")
    if any(bad in email for bad in ("example.com", "sentry.io", "wixpress.com")):
        return ""
    return email


def phones_in(text: str) -> list[str]:
    found = []
    seen = set()
    plain = deobfuscate(text)
    for match in MOBILE_RE.finditer(plain):
        number = match.group(1)
        if number not in seen:
            seen.add(number)
            found.append(number)
    for match in LAND_RE.finditer(plain):
        number = re.sub(r"[\s\-]", "", match.group(1))
        if number not in seen:
            seen.add(number)
            found.append(number)
    return found


def clean_name(raw: str) -> str:
    text = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", raw or ""))).strip(" -")
    text = re.sub(r"\s*\(\d+\)\s*$", "", text).strip()
    return text[:180]


def latin_name(text: str) -> bool:
    letters = re.findall(r"[A-Za-z]", text)
    return len(letters) >= 4


def save_person(conn: sqlite3.Connection, person: dict) -> int:
    emails = [clean_email(item) for item in person.get("emails") or []]
    emails = [item for item in dict.fromkeys(emails) if item]
    phones = []
    for item in person.get("phones") or []:
        phones.extend(phones_in(str(item)))
    phones = list(dict.fromkeys(phones))
    if not emails and not phones:
        return 0
    name = clean_name(person.get("name") or "") or "Unknown"
    house = person.get("house") or ""
    designation = person.get("designation") or ""
    state = person.get("state") or ""
    constituency = person.get("constituency") or ""
    source = person.get("source_url") or ""
    rows = []
    if emails:
        for index, email in enumerate(emails):
            rows.append((name, designation, house, state, constituency, email, phones[0] if index == 0 and phones else "", source))
        for extra in phones[1:]:
            rows.append((name, designation, house, state, constituency, "", extra, source))
    else:
        for phone in phones:
            rows.append((name, designation, house, state, constituency, "", phone, source))
    added = 0
    for row in rows:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO legislators
                (name, designation, house, state, constituency, email, phone, source_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            row,
        )
        added += cur.rowcount
    return added


def fetch_lok_sabha(http: httpx.Client, logger: logging.Logger) -> list[dict]:
    people = []
    page = 1
    while True:
        resp = http.get(LS_API, params={
            "loksabha": 18, "sitting": 1, "locale": "en", "page": page, "size": 100,
        })
        data = resp.json()
        batch = data.get("membersDtoList") or []
        meta = data.get("metaDatasDto") or {}
        for member in batch:
            emails = member.get("email") or []
            if isinstance(emails, str):
                emails = [emails]
            name = member.get("mpFirstLastName") or member.get("mpLastFirstName") or ""
            people.append({
                "name": name,
                "designation": "MP",
                "house": "Lok Sabha",
                "state": (member.get("stateName") or "").strip(),
                "constituency": (member.get("constName") or "").strip(),
                "emails": emails,
                "phones": [member.get("personalPhone"), member.get("phone"), member.get("delhiPhone")],
                "source_url": f"https://sansad.in/ls/members/biography/{member.get('mpsno')}",
            })
        total_pages = int(meta.get("totalPages") or 1)
        logger.info("Lok Sabha page %s/%s -> %s members", page, total_pages, len(batch))
        if page >= total_pages or not batch:
            break
        page += 1
        time.sleep(0.3)
    return people


def fetch_rajya_sabha(http: httpx.Client, logger: logging.Logger) -> list[dict]:
    resp = http.get(RS_API, params={
        "state": "", "party": "", "page": 1, "size": 500, "search": "",
        "locale": "en", "mpFlag": 1,
    })
    data = resp.json()
    records = data.get("records") or []
    logger.info("Rajya Sabha -> %s members", len(records))
    people = []
    for member in records:
        people.append({
            "name": member.get("name") or "",
            "designation": "MP",
            "house": "Rajya Sabha",
            "state": re.sub(r"\s+", " ", member.get("state") or "").strip(),
            "constituency": "",
            "emails": [member.get("emailID") or ""],
            "phones": [member.get("localTele"), member.get("permanentTele")],
            "source_url": "https://sansad.in/rs/members",
        })
    return people


def current_term(menu_html: str) -> int | None:
    terms = [int(item) for item in CARD_RE.findall(menu_html)]
    return max(terms) if terms else None


def parse_state_cards(html: str, state: str, house_name: str, designation: str, source: str) -> list[dict]:
    people = []
    blocks = re.findall(r'<a class="card" href="([^"]*)"(.*?)</a>', html, re.S)
    for href, block in blocks:
        alt = re.search(r'alt="([^"]+)"', block)
        heading = re.search(r"<h3>(.*?)</h3>", block, re.S)
        alt_name = clean_name(alt.group(1) if alt else "")
        heading_name = clean_name(heading.group(1) if heading else "")
        name = alt_name if latin_name(alt_name) else (heading_name or alt_name)
        cells = re.findall(r"<td>(.*?)</td>", block, re.S)
        constituency = clean_name(cells[0]) if cells else ""
        envelope = re.search(r"fa-envelope\"?></i>(.*?)</li>", block, re.S)
        phone = re.search(r"fa-phone\"?></i>(.*?)</li>", block, re.S)
        page = urljoin(source, href) if href else source
        people.append({
            "name": name,
            "designation": designation,
            "house": f"{state} {house_name}",
            "state": state,
            "constituency": constituency,
            "emails": [envelope.group(1) if envelope else ""],
            "phones": [phone.group(1) if phone else ""],
            "source_url": page,
        })
    return people


def fetch_house(http: httpx.Client, logger: logging.Logger, state: str, house_name: str,
                designation: str, base: str) -> list[dict]:
    home = http.get(base + "/")
    if home.status_code >= 400:
        logger.info("%s %s unreachable (%s)", state, house_name, home.status_code)
        return []
    menu = http.get(base + "/ContactDirectory/MenuContactDirec", params={"MLT": 4, "MSLT": 1})
    term = current_term(menu.text)
    if not term:
        logger.info("%s %s has no current-term member list", state, house_name)
        return []
    listing = http.get(
        base + "/ContactDirectory/FetchMembersList",
        params={"MLT": 16, "MSLT": term, "Assemblyid": term},
        headers={"X-Requested-With": "XMLHttpRequest", "Referer": str(menu.url)},
    )
    source = f"{base}/ContactDirectory/FetchMembersList?MLT=16&MSLT={term}&Assemblyid={term}"
    people = parse_state_cards(listing.text, state, house_name, designation, source)
    logger.info("%s %s term %s -> %s members", state, house_name, term, len(people))
    return people


def parse_national_neva(html: str) -> list[dict]:
    people = []
    for part in re.split(r'<div class="inner-box h-100">', html)[1:]:
        block = part.split("</ul>", 1)[0]
        heading = re.search(r"<h4>(.*?)</h4>", block, re.S)
        house = re.search(r"<span>(.*?)</span>", block, re.S)
        house_name = clean_name(house.group(1) if house else "")
        designation = "MLC" if re.search(r"council", house_name, re.I) else "MLA"
        if re.search(r"parliament|lok sabha|rajya sabha", house_name, re.I):
            designation = "MP"
        state = re.sub(r"\s+Legislative.*$", "", house_name, flags=re.I).strip()
        mobile = re.search(r"fa-mobile-screen\"?></i>(.*?)</li>", block, re.S)
        phone = re.search(r"fa-phone\"?></i>(.*?)</li>", block, re.S)
        email = re.search(r"fa-envelope\"?></i>(.*?)</li>", block, re.S)
        people.append({
            "name": clean_name(heading.group(1) if heading else ""),
            "designation": designation,
            "house": house_name or "NeVA",
            "state": state,
            "constituency": "",
            "emails": [email.group(1) if email else ""],
            "phones": [mobile.group(1) if mobile else "", phone.group(1) if phone else ""],
            "source_url": "https://www.loksabha.neva.gov.in/Home/NevaContactDirectory",
        })
    return people


def fetch_national_neva(http: httpx.Client, logger: logging.Logger) -> list[dict]:
    resp = http.get(NEVA_MEMBERS, params={"CategoryID": 3, "UnitId": 0})
    people = parse_national_neva(resp.text)
    logger.info("NeVA national member directory -> %s cards", len(people))
    return people


def print_status(conn: sqlite3.Connection) -> None:
    print("MP / MLA / MLC contacts:")
    for designation, count in conn.execute(
        "SELECT designation, COUNT(*) FROM legislators GROUP BY 1 ORDER BY 1"
    ):
        print(f"  {designation:6} {count}")
    emails = conn.execute("SELECT COUNT(*) FROM legislators WHERE email != ''").fetchone()[0]
    phones = conn.execute("SELECT COUNT(*) FROM legislators WHERE phone != ''").fetchone()[0]
    houses = conn.execute("SELECT COUNT(DISTINCT house) FROM legislators").fetchone()[0]
    print(f"  rows with email  {emails}")
    print(f"  rows with phone  {phones}")
    print(f"  houses           {houses}")


def export_csv(conn: sqlite3.Connection, path: Path) -> int:
    rows = conn.execute(
        """
        SELECT name, designation, house, state, constituency, email, phone, source_url, found_at
        FROM legislators
        ORDER BY designation, state, house, name
        """
    ).fetchall()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["name", "designation", "house", "state", "constituency", "email", "phone", "source_url", "found_at"])
        writer.writerows(tuple(row) for row in rows)
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Scrape published MP, MLA and MLC emails and phones")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--export", type=Path, default=None)
    args = parser.parse_args()
    conn = connect()
    if args.status:
        print_status(conn)
        return 0
    if args.export:
        count = export_csv(conn, args.export)
        print(f"Exported {count} contacts -> {args.export}")
        return 0

    logger = setup_logging()
    saved = 0
    with client() as http:
        batches = [
            fetch_lok_sabha(http, logger),
            fetch_rajya_sabha(http, logger),
            fetch_national_neva(http, logger),
        ]
        for state, house_name, designation, base in HOUSES:
            try:
                batches.append(fetch_house(http, logger, state, house_name, designation, base))
            except Exception as exc:
                logger.info("%s %s failed (%s)", state, house_name, exc)
            time.sleep(0.4)
    for batch in batches:
        for person in batch:
            saved += save_person(conn, person)
        conn.commit()
    print_status(conn)
    logger.info("Saved %s new contact rows", saved)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
