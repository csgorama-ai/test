"""Collect X handles published on official MP and MLA pages.

Lok Sabha member profiles have a Twitter field. Rajya Sabha biodata and the
NeVA assembly directories are read the same way. A handle is kept only when
the page itself shows an x.com or twitter.com address, or an @handle in that
Twitter field. Handles are not guessed from names.

    python3 scrape_x_handles.py
    python3 scrape_x_handles.py --status
"""

from __future__ import annotations

import logging
import re
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from urllib.parse import urljoin

import httpx

import project_paths  # noqa: F401
from project_paths import DATA_DIR, LOGS_DIR
from scrape_mp_mla import HOUSES, LS_API, RS_API, USER_AGENT, clean_name, current_term

DB_PATH = DATA_DIR / "mp_mla_contacts.db"
RS_BIO = "https://sansad.in/api_rs/member/bio-data"
RESERVED = {
    "share", "intent", "home", "search", "explore", "hashtag", "privacy",
    "tos", "login", "signup", "settings", "compose", "jobs", "i", "status",
}
HANDLE_URL = re.compile(
    r"(?:https?://)?(?:www\.)?(?:mobile\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})",
    re.I,
)
HANDLE_AT = re.compile(r"@([A-Za-z0-9_]{1,15})")
CARD_RE = re.compile(r'<a class="card" href="([^"]*)"(.*?)</a>', re.S)

SCHEMA = """
CREATE TABLE IF NOT EXISTS social_handles (
    name TEXT NOT NULL,
    designation TEXT NOT NULL,
    house TEXT NOT NULL,
    state TEXT,
    constituency TEXT,
    handle TEXT NOT NULL,
    profile_url TEXT,
    source_url TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (house, name, handle)
);
"""


def setup_logging() -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    path = LOGS_DIR / f"x_handles_{stamp}.log"
    logger = logging.getLogger("x_handles")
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
        timeout=40,
        verify=False,
    )


def keep_handle(raw: str) -> str:
    handle = (raw or "").strip().lstrip("@")
    if not re.fullmatch(r"[A-Za-z0-9_]{1,15}", handle):
        return ""
    if handle.lower() in RESERVED:
        return ""
    return handle


def handles_in(text: str, allow_at: bool) -> list[str]:
    found = []
    seen = set()
    for match in HANDLE_URL.finditer(text or ""):
        handle = keep_handle(match.group(1))
        key = handle.lower()
        if handle and key not in seen:
            seen.add(key)
            found.append(handle)
    if found or not allow_at:
        return found
    for match in HANDLE_AT.finditer(text or ""):
        handle = keep_handle(match.group(1))
        key = handle.lower()
        if handle and key not in seen:
            seen.add(key)
            found.append(handle)
    return found


def person(name: str, designation: str, house: str, state: str, constituency: str,
           handle: str, source: str) -> dict:
    return {
        "name": clean_name(name) or "Unknown",
        "designation": designation,
        "house": house,
        "state": state or "",
        "constituency": constituency or "",
        "handle": handle,
        "profile_url": f"https://x.com/{handle}",
        "source_url": source,
    }


def save_people(conn: sqlite3.Connection, people: list[dict]) -> int:
    added = 0
    for item in people:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO social_handles
                (name, designation, house, state, constituency, handle, profile_url, source_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item["name"], item["designation"], item["house"], item["state"],
                item["constituency"], item["handle"], item["profile_url"], item["source_url"],
            ),
        )
        added += cur.rowcount
    return added


def lok_sabha_members(http: httpx.Client, logger: logging.Logger) -> list[dict]:
    members = []
    page = 1
    while True:
        resp = http.get(LS_API, params={
            "loksabha": 18, "sitting": 1, "locale": "en", "page": page, "size": 100,
        })
        data = resp.json()
        batch = data.get("membersDtoList") or []
        meta = data.get("metaDatasDto") or {}
        members.extend(batch)
        total = int(meta.get("totalPages") or 1)
        logger.info("Lok Sabha page %s/%s -> %s members", page, total, len(batch))
        if page >= total or not batch:
            break
        page += 1
        time.sleep(0.2)
    return members


def lok_sabha_handles(member: dict) -> list[dict]:
    mpsno = member.get("mpsno")
    source = f"https://sansad.in/ls/members/biography/{mpsno}"
    with client() as http:
        try:
            data = http.get(f"https://sansad.in/api_ls/member/{mpsno}", params={"locale": "en"}).json()
        except Exception:
            return []
    handles = handles_in(data.get("twitter") or "", allow_at=True)
    for field in ("facebook", "instagram", "linkedIn", "social"):
        for handle in handles_in(data.get(field) or "", allow_at=False):
            if handle not in handles:
                handles.append(handle)
    name = data.get("fullName") or member.get("mpFirstLastName") or ""
    return [
        person(
            name, "MP", "Lok Sabha",
            data.get("stateName") or member.get("stateName") or "",
            data.get("constituency") or member.get("constName") or "",
            handle, source,
        )
        for handle in handles
    ]


def rajya_sabha_members(http: httpx.Client, logger: logging.Logger) -> list[dict]:
    resp = http.get(RS_API, params={
        "state": "", "party": "", "page": 1, "size": 500, "search": "",
        "locale": "en", "mpFlag": 1,
    })
    records = resp.json().get("records") or []
    logger.info("Rajya Sabha -> %s members", len(records))
    return records


def rajya_sabha_handles(member: dict) -> list[dict]:
    code = str(member.get("mpsno") or "").strip()
    source = f"https://sansad.in/rs/members/biography/{code}"
    with client() as http:
        try:
            data = http.get(RS_BIO, params={"mpCode": code, "locale": "en"}).json()
        except Exception:
            return []
    if not isinstance(data, dict):
        return []
    blob = " ".join(str(value) for value in data.values() if isinstance(value, str))
    state = re.sub(r"\s+", " ", str(data.get("state") or member.get("state") or "")).strip()
    return [
        person(data.get("name") or member.get("name") or "", "MP", "Rajya Sabha", state, "", handle, source)
        for handle in handles_in(blob, allow_at=False)
    ]


def assembly_handles(state: str, base: str, logger: logging.Logger) -> list[dict]:
    people = []
    with client() as http:
        try:
            http.get(base + "/")
            menu = http.get(base + "/ContactDirectory/MenuContactDirec", params={"MLT": 4, "MSLT": 1})
        except Exception as exc:
            logger.info("%s assembly unreachable (%s)", state, exc)
            return []
        term = current_term(menu.text)
        if not term:
            logger.info("%s assembly has no current-term member list", state)
            return []
        listing = http.get(
            base + "/ContactDirectory/FetchMembersList",
            params={"MLT": 16, "MSLT": term, "Assemblyid": term},
            headers={"X-Requested-With": "XMLHttpRequest", "Referer": str(menu.url)},
        )
        cards = CARD_RE.findall(listing.text)
        detail_urls = []
        for href, block in cards:
            page = urljoin(base + "/", href) if href else ""
            alt = re.search(r'alt="([^"]+)"', block)
            heading = re.search(r"<h3>(.*?)</h3>", block, re.S)
            if alt and re.search(r"[A-Za-z]{4}", alt.group(1)):
                name = alt.group(1)
            else:
                name = heading.group(1) if heading else ""
            cells = re.findall(r"<td>(.*?)</td>", block, re.S)
            constituency = cells[0] if cells else ""
            source = page or f"{base}/ContactDirectory/FetchMembersList?MLT=16&MSLT={term}"
            for handle in handles_in(block, allow_at=False):
                people.append(person(name, "MLA", f"{state} Legislative Assembly", state, constituency, handle, source))
            if page:
                detail_urls.append((page, name, constituency))
        if people or not detail_urls:
            logger.info("%s assembly term %s -> %s cards, %s handles on the list", state, term, len(cards), len(people))
            return people
        sample = http.get(detail_urls[0][0])
        if not HANDLE_URL.search(sample.text):
            logger.info("%s assembly term %s -> %s cards, directory does not publish X handles", state, term, len(cards))
            return []
        logger.info("%s assembly publishes handles on member pages (%s)", state, len(detail_urls))
        for url, name, constituency in detail_urls:
            try:
                page = http.get(url)
            except Exception:
                continue
            for handle in handles_in(page.text, allow_at=False):
                people.append(person(name, "MLA", f"{state} Legislative Assembly", state, constituency, handle, str(page.url)))
            time.sleep(0.15)
    logger.info("%s assembly -> %s handles", state, len(people))
    return people


def print_status(conn: sqlite3.Connection) -> None:
    total = conn.execute("SELECT COUNT(*) FROM social_handles").fetchone()[0]
    people = conn.execute("SELECT COUNT(DISTINCT name || house) FROM social_handles").fetchone()[0]
    print(f"X handles: {total} rows, {people} members")
    for designation, count in conn.execute(
        "SELECT designation, COUNT(*) FROM social_handles GROUP BY 1 ORDER BY 1"
    ):
        print(f"  {designation:6} {count}")


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Scrape published X handles of MPs and MLAs")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()
    conn = connect()
    if args.status:
        print_status(conn)
        return 0

    logger = setup_logging()
    saved = 0
    with client() as http:
        ls_members = lok_sabha_members(http, logger)
        rs_members = rajya_sabha_members(http, logger)

    done = 0
    futures_n = len(ls_members) + len(rs_members)
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(lok_sabha_handles, member) for member in ls_members]
        futures += [pool.submit(rajya_sabha_handles, member) for member in rs_members]
        for future in as_completed(futures):
            done += 1
            try:
                batch = future.result()
            except Exception as exc:
                logger.info("Member profile failed (%s)", exc)
                continue
            added = save_people(conn, batch)
            if added:
                conn.commit()
            saved += added
            if done % 100 == 0:
                logger.info("Parliament profiles %s/%s, new handles %s", done, futures_n, saved)
    logger.info("Parliament profiles done, %s new handles", saved)

    for state, _house_name, designation, base in HOUSES:
        if designation != "MLA":
            continue
        try:
            batch = assembly_handles(state, base, logger)
        except Exception as exc:
            logger.info("%s assembly failed (%s)", state, exc)
            continue
        added = save_people(conn, batch)
        conn.commit()
        saved += added
        time.sleep(0.3)

    print_status(conn)
    logger.info("Saved %s new X handles", saved)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
