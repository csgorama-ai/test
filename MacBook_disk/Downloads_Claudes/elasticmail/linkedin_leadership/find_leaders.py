#!/usr/bin/env python3
"""Find LinkedIn leaders for international employer companies → 4 email columns.

Builds the same query you would paste in a browser:

  site:linkedin.com/in/ "Microsoft" ("CEO" OR "Managing Director" OR ...)

Reads company name + domain from europe_company_scrape country DBs.
Writes people + four guessed emails to data/leadership.db.

    python3 find_leaders.py --country United_States --limit 20
    python3 find_leaders.py --all --limit 100
    python3 find_leaders.py --print-queries --country Germany --limit 10
    python3 find_leaders.py --export-csv out.csv --country United_States
    python3 find_leaders.py --status
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
ELASTICMAIL_ROOT = PROJECT_DIR.parent
LI_INTL = ELASTICMAIL_ROOT / "linkedin_international"
for p in (str(LI_INTL), str(ELASTICMAIL_ROOT), str(PROJECT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from email_guess import (  # noqa: E402
    DEFAULT_FORMATS,
    build_email,
    clean_domain,
    split_name,
)

TITLE_SEP = re.compile(r"\s*[\|\-–—•·]\s*")
LINKEDIN_IN = re.compile(
    r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/in/([A-Za-z0-9\-_%]+)/?",
    re.I,
)
SLUG_NAME = re.compile(r"^[a-z0-9\-]+$", re.I)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def load_config(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def connect(db: Path) -> sqlite3.Connection:
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db), timeout=60)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=60000")
    return conn


def init_output_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS people (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            country TEXT,
            company_id INTEGER,
            company_name TEXT NOT NULL,
            company_domain TEXT,
            person_name TEXT,
            job_title TEXT,
            profile_url TEXT,
            email_firstname TEXT,
            email_firstname_lastname TEXT,
            email_firstinitial_lastname TEXT,
            email_firstnamelastname TEXT,
            query_used TEXT,
            source_title TEXT,
            scraped_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(profile_url, company_name)
        );
        CREATE INDEX IF NOT EXISTS idx_people_company
            ON people(country, company_id);
        CREATE INDEX IF NOT EXISTS idx_people_domain ON people(company_domain);

        CREATE TABLE IF NOT EXISTS company_progress (
            country TEXT NOT NULL,
            company_id INTEGER NOT NULL,
            company_name TEXT,
            company_domain TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            people_found INTEGER DEFAULT 0,
            last_error TEXT,
            updated_at TEXT,
            PRIMARY KEY (country, company_id)
        );

        CREATE TABLE IF NOT EXISTS api_key_usage (
            key_label TEXT PRIMARY KEY,
            calls_used INTEGER NOT NULL DEFAULT 0,
            calls_cap INTEGER NOT NULL DEFAULT 4500,
            exhausted INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT
        );
        """
    )
    conn.commit()


class SearchBlocked(Exception):
    """Search backend unavailable / all keys exhausted / engines cooling down."""


def load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def read_api_key_file(path: Path) -> str:
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return ""
    if raw.startswith("{"):
        try:
            data = json.loads(raw)
            return (
                (data.get("api_key") or data.get("token") or data.get("key") or "")
                .strip()
            )
        except json.JSONDecodeError:
            return ""
    return raw.splitlines()[0].strip()


@dataclass
class BrightDataKeys:
    """Rotate Bright Data API keys after calls_per_key (default 4500)."""

    key_paths: list[Path]
    calls_per_key: int = 4500
    zone: str = "cli_unlocker"
    engine: str = "bing"
    engines: list[str] = field(default_factory=lambda: ["bing", "yandex"])
    country: str = "us"
    _index: int = 0
    _calls_this_key: int = 0
    _conn: sqlite3.Connection | None = None

    def _label(self, path: Path) -> str:
        return path.name

    def attach_db(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        for p in self.key_paths:
            if not p.is_file():
                continue
            label = self._label(p)
            conn.execute(
                """
                INSERT INTO api_key_usage (key_label, calls_used, calls_cap, exhausted, updated_at)
                VALUES (?, 0, ?, 0, ?)
                ON CONFLICT(key_label) DO UPDATE SET
                    calls_cap = excluded.calls_cap
                """,
                (label, self.calls_per_key, utc_now()),
            )
        conn.commit()
        self._restore_position()

    def _restore_position(self) -> None:
        if not self._conn:
            return
        for i, p in enumerate(self.key_paths):
            if not p.is_file():
                continue
            row = self._conn.execute(
                "SELECT calls_used, exhausted FROM api_key_usage WHERE key_label = ?",
                (self._label(p),),
            ).fetchone()
            if not row:
                self._index = i
                self._calls_this_key = 0
                return
            if int(row["exhausted"] or 0) == 1:
                continue
            used = int(row["calls_used"] or 0)
            if used < self.calls_per_key:
                self._index = i
                self._calls_this_key = used
                return
        # all exhausted or missing
        self._index = max(0, len(self.key_paths) - 1)
        self._calls_this_key = self.calls_per_key

    def current_path(self) -> Path | None:
        while self._index < len(self.key_paths):
            p = self.key_paths[self._index]
            if p.is_file():
                return p
            self._index += 1
            self._calls_this_key = 0
        return None

    def current_key(self) -> str:
        p = self.current_path()
        if not p:
            raise SearchBlocked(
                "No Bright Data API key file available. "
                "Add brightdataapicsgorama.json and/or brightdata_api_key_2.json"
            )
        key = read_api_key_file(p)
        if not key:
            raise SearchBlocked(f"Empty API key file: {p.name}")
        return key

    def current_label(self) -> str:
        p = self.current_path()
        return p.name if p else "(none)"

    def remaining(self) -> int:
        return max(0, self.calls_per_key - self._calls_this_key)

    def record_call(self) -> None:
        self._calls_this_key += 1
        p = self.current_path()
        if self._conn and p:
            exhausted = 1 if self._calls_this_key >= self.calls_per_key else 0
            self._conn.execute(
                """
                INSERT INTO api_key_usage (key_label, calls_used, calls_cap, exhausted, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(key_label) DO UPDATE SET
                    calls_used = excluded.calls_used,
                    exhausted = excluded.exhausted,
                    updated_at = excluded.updated_at
                """,
                (
                    self._label(p),
                    self._calls_this_key,
                    self.calls_per_key,
                    exhausted,
                    utc_now(),
                ),
            )
            self._conn.commit()
        if self._calls_this_key >= self.calls_per_key:
            self._advance()

    def _advance(self) -> bool:
        """Move to next key file. Return True if another key is ready."""
        old = self.current_label()
        self._index += 1
        self._calls_this_key = 0
        while self._index < len(self.key_paths):
            p = self.key_paths[self._index]
            if not p.is_file():
                print(f"  [Bright Data] key slot {p.name} missing — skipping")
                self._index += 1
                continue
            # restore usage if partially used before
            if self._conn:
                row = self._conn.execute(
                    "SELECT calls_used, exhausted FROM api_key_usage WHERE key_label = ?",
                    (self._label(p),),
                ).fetchone()
                if row and int(row["exhausted"] or 0) == 1:
                    self._index += 1
                    continue
                if row:
                    self._calls_this_key = int(row["calls_used"] or 0)
                    if self._calls_this_key >= self.calls_per_key:
                        self._index += 1
                        self._calls_this_key = 0
                        continue
            print(
                f"  [Bright Data] switched API key {old} → {p.name} "
                f"(cap {self.calls_per_key}/key)"
            )
            return True
        print(
            f"  [Bright Data] all API keys exhausted at {self.calls_per_key} calls each. "
            "Add brightdata_api_key_2.json (second Google account) and re-run."
        )
        return False

    def force_advance_on_quota(self) -> bool:
        """Mark current key exhausted and try the next one."""
        p = self.current_path()
        if self._conn and p:
            self._conn.execute(
                """
                UPDATE api_key_usage
                SET exhausted = 1,
                    calls_used = CASE
                        WHEN calls_used > ? THEN calls_used ELSE ?
                    END,
                    updated_at = ?
                WHERE key_label = ?
                """,
                (
                    self.calls_per_key,
                    self.calls_per_key,
                    utc_now(),
                    self._label(p),
                ),
            )
            self._conn.commit()
        self._calls_this_key = self.calls_per_key
        return self._advance()


def country_db_path(scrape_root: Path, country: str) -> Path:
    # Folder United_States → companies_united_states.db
    key = country.strip().replace(" ", "_")
    db_name = f"companies_{key.lower()}.db"
    return scrape_root / key / "data" / db_name


def build_query(company_name: str, title_terms: list[str]) -> str:
    name = (company_name or "").strip().replace('"', "")
    titles = " OR ".join(f'"{t}"' for t in title_terms if t.strip())
    return f'site:linkedin.com/in/ "{name}" ({titles})'


def browser_search_url(query: str) -> str:
    """Google web search URL for pasting / opening in a browser."""
    return "https://www.google.com/search?q=" + urllib.parse.quote_plus(query)


def normalize_profile_url(url: str) -> str:
    m = LINKEDIN_IN.search(url or "")
    if not m:
        return ""
    slug = urllib.parse.unquote(m.group(1)).strip().strip("/")
    if not slug:
        return ""
    return f"https://www.linkedin.com/in/{slug.lower()}"


def name_from_slug(url: str) -> str:
    m = LINKEDIN_IN.search(url or "")
    if not m:
        return ""
    slug = urllib.parse.unquote(m.group(1)).split("?")[0]
    # john-smith-12345 → John Smith (drop trailing id-ish tokens)
    parts = [p for p in slug.split("-") if p and not p.isdigit()]
    # drop trailing hex-ish fragments often used by LinkedIn
    while parts and (len(parts[-1]) >= 5 and parts[-1].isalnum() and any(c.isdigit() for c in parts[-1])):
        parts.pop()
    if len(parts) < 2:
        return " ".join(p.title() for p in parts)
    return " ".join(p.title() for p in parts[:3])


def parse_person_from_hit(title: str, url: str, company_name: str) -> dict | None:
    profile = normalize_profile_url(url)
    if not profile:
        return None
    raw_title = (title or "").strip()
    # Strip trailing "| LinkedIn" / "- LinkedIn"
    cleaned = re.sub(r"\s*[\|\-–—]\s*LinkedIn\s*$", "", raw_title, flags=re.I).strip()
    parts = [p.strip() for p in TITLE_SEP.split(cleaned) if p.strip()]
    person = ""
    job = ""
    if parts:
        person = parts[0]
        if len(parts) >= 2:
            job = parts[1]
            # Sometimes "Title at Company"
            job = re.sub(
                r"\s+at\s+" + re.escape(company_name) + r".*$",
                "",
                job,
                flags=re.I,
            ).strip()
    if not person or len(person) < 2:
        person = name_from_slug(profile)
    # Reject obvious non-person titles
    low = person.lower()
    if low in {"linkedin", "login", "sign up", "home"}:
        return None
    if company_name and person.lower() == company_name.lower():
        person = name_from_slug(profile)
    first, last = split_name(person)
    if not first:
        return None
    return {
        "person_name": (first + (" " + last if last else "")).title()
        if first
        else person,
        "job_title": job[:200],
        "profile_url": profile,
        "source_title": raw_title[:300],
    }


def email_columns(person_name: str, domain: str, formats: list[str]) -> dict:
    first, last = split_name(person_name)
    cols = {
        "email_firstname": None,
        "email_firstname_lastname": None,
        "email_firstinitial_lastname": None,
        "email_firstnamelastname": None,
    }
    mapping = {
        "firstname": "email_firstname",
        "firstname.lastname": "email_firstname_lastname",
        "firstinitial.lastname": "email_firstinitial_lastname",
        "firstnamelastname": "email_firstnamelastname",
    }
    for fmt in formats or DEFAULT_FORMATS:
        key = mapping.get(fmt)
        if not key:
            continue
        cols[key] = build_email(first, last, domain, fmt)
    return cols


def load_companies(
    scrape_root: Path,
    country: str,
    *,
    limit: int | None,
    only_with_domain: bool = True,
) -> list[dict]:
    db = country_db_path(scrape_root, country)
    if not db.is_file():
        return []
    conn = connect(db)
    sql = """
        SELECT id AS company_id, name AS company_name, domain, website
        FROM companies
        WHERE name IS NOT NULL AND TRIM(name) != ''
    """
    if only_with_domain:
        sql += """
          AND (
                (domain IS NOT NULL AND TRIM(domain) != '')
             OR (website IS NOT NULL AND TRIM(website) != '')
          )
        """
    sql += " ORDER BY id"
    if limit:
        sql += f" LIMIT {int(limit)}"
    rows = []
    for r in conn.execute(sql):
        domain = clean_domain(r["domain"] or r["website"] or "")
        rows.append(
            {
                "company_id": int(r["company_id"]),
                "company_name": (r["company_name"] or "").strip(),
                "company_domain": domain,
                "country": country,
            }
        )
    conn.close()
    return rows


_BLOCK_MARKERS = (
    "ratelimit",
    "rate limit",
    "too many requests",
    "429",
    "403",
    "blocked",
    "captcha",
    "unusual traffic",
    "throttle",
    "temporar",
)
_TRANSIENT_MARKERS = (
    "connecterror",
    "connecttimeout",
    "readtimeout",
    "timed out",
    "timeout",
    "network is unreachable",
    "connection refused",
    "no route to host",
)


@dataclass
class _EngineState:
    next_ok: float = 0.0
    cooldown_until: float = 0.0
    empty_streak: int = 0
    blocks_in_row: int = 0


@dataclass
class EngineGate:
    """Per-engine pacing + exponential cooldown (same idea as Jobs/multi_search)."""

    engines: list[str] = field(default_factory=lambda: ["bing", "brave", "duckduckgo", "mojeek", "yahoo"])
    min_interval: float = 10.0
    cooldown_base: float = 300.0
    cooldown_max: float = 3600.0
    transient_cooldown: float = 60.0
    empty_streak_block: int = 12  # site:linkedin empties are often real
    max_wait: float = 1200.0
    _state: dict[str, _EngineState] = field(default_factory=dict)
    _rotate: int = 0

    def _st(self, engine: str) -> _EngineState:
        if engine not in self._state:
            self._state[engine] = _EngineState()
        return self._state[engine]

    def _cool(self, engine: str, *, transient: bool = False) -> float:
        st = self._st(engine)
        if transient:
            secs = self.transient_cooldown
            st.cooldown_until = time.time() + secs
            return secs
        secs = min(self.cooldown_base * (2 ** st.blocks_in_row), self.cooldown_max)
        st.blocks_in_row += 1
        st.cooldown_until = time.time() + secs
        st.empty_streak = 0
        return secs

    def _record(self, engine: str, found: bool) -> float | None:
        """Update empty streak; return cooldown secs if engine should cool."""
        st = self._st(engine)
        if found:
            st.empty_streak = 0
            st.blocks_in_row = 0
            return None
        st.empty_streak += 1
        if st.empty_streak >= self.empty_streak_block:
            return self._cool(engine)
        return None

    def wait_for_engine(self) -> str:
        """Pick next available engine; sleep through cooldowns if needed."""
        deadline = time.time() + self.max_wait
        while time.time() < deadline:
            now = time.time()
            n = len(self.engines)
            for offset in range(n):
                engine = self.engines[(self._rotate + offset) % n]
                st = self._st(engine)
                if now < st.cooldown_until:
                    continue
                wait = max(0.0, st.next_ok - now)
                if wait > 0:
                    time.sleep(wait)
                st.next_ok = time.time() + self.min_interval
                self._rotate = (self.engines.index(engine) + 1) % n
                return engine
            # All cooling — sleep until the soonest opens
            waits = [max(0.0, self._st(e).cooldown_until - now) for e in self.engines]
            sleep_for = min(waits) if waits else 30.0
            sleep_for = max(1.0, min(sleep_for, 60.0))
            print(f"  [cooldown] all engines busy — sleeping {sleep_for:.0f}s...")
            time.sleep(sleep_for)
        raise SearchBlocked(f"No search engine available after {self.max_wait:.0f}s")

    def status_line(self) -> str:
        now = time.time()
        parts = []
        for e in self.engines:
            left = max(0.0, self._st(e).cooldown_until - now)
            parts.append(f"{e}:{left:.0f}s" if left else f"{e}:ok")
        return ", ".join(parts)


def _filter_linkedin_hits(raw: list, max_results: int) -> list[dict]:
    hits = []
    for item in raw or []:
        url = (item.get("href") or item.get("link") or item.get("url") or "").strip()
        title = (item.get("title") or "").strip()
        body = (
            item.get("body")
            or item.get("snippet")
            or item.get("description")
            or ""
        ).strip()
        if "linkedin.com/in/" not in url.lower():
            continue
        hits.append({"url": url, "title": title or body, "snippet": body})
        if len(hits) >= max_results:
            break
    return hits


_QUOTA_MARKERS = (
    "quota",
    "limit exceeded",
    "usage limit",
    "no more requests",
    "payment required",
    "402",
    "out of credit",
    "insufficient",
)
# Google SERP often returns these via Unlocker — retry another engine, don't stop the run.
_TRANSIENT_SERP_MARKERS = (
    "captcha",
    "protection page",
    "redirect location was rejected",
    "unusual traffic",
    "sorry/index",
    "timeout",
    "temporar",
    "502",
    "503",
    "504",
)


# CLI --engine supports only these three; others need REST + engine search URL.
_CLI_ENGINES = frozenset({"bing", "yandex", "google"})
_REST_ENGINES = frozenset({"duckduckgo", "yahoo", "baidu", "naver"})


def _parse_bdata_organic(out: str) -> list[dict]:
    data = json.loads(out) if out else {}
    organic = []
    if isinstance(data, dict):
        organic = data.get("organic") or data.get("organic_results") or []
        # Bing parsed_bing_api shape
        if not organic and isinstance(data.get("webPages"), dict):
            organic = data["webPages"].get("value") or []
    elif isinstance(data, list):
        organic = data
    raw = []
    for item in organic:
        if not isinstance(item, dict):
            continue
        raw.append(
            {
                "link": item.get("link") or item.get("url") or item.get("href") or "",
                "title": item.get("title") or item.get("name") or "",
                "description": item.get("description")
                or item.get("snippet")
                or item.get("body")
                or "",
            }
        )
    return raw


def _linkedin_hits_from_html(html: str, max_results: int) -> list[dict]:
    """Pull linkedin.com/in links out of raw HTML / markdown SERP pages."""
    hits = []
    seen = set()
    for m in LINKEDIN_IN.finditer(html or ""):
        url = normalize_profile_url(m.group(0))
        if not url or url in seen:
            continue
        seen.add(url)
        # Nearby title guess: preceding text up to 80 chars, stripped of tags
        start = max(0, m.start() - 120)
        window = re.sub(r"<[^>]+>", " ", (html or "")[start:m.start()])
        window = re.sub(r"\s+", " ", window).strip()
        title = window[-80:] if window else name_from_slug(url)
        hits.append({"url": url, "title": title, "snippet": ""})
        if len(hits) >= max_results:
            break
    return hits


def _rest_search_url(engine: str, query: str, country: str = "us") -> str:
    q = urllib.parse.quote_plus(query)
    cc = (country or "us").lower()
    if engine == "duckduckgo":
        return f"https://html.duckduckgo.com/html/?q={q}"
    if engine == "yahoo":
        return f"https://search.yahoo.com/search?p={q}&ylt=0"
    if engine == "baidu":
        return f"https://www.baidu.com/s?wd={q}"
    if engine == "naver":
        return f"https://search.naver.com/search.naver?query={q}"
    if engine == "bing":
        return f"https://www.bing.com/search?q={q}&cc={cc}&setLang=en&brd_json=1"
    if engine == "yandex":
        return f"https://yandex.com/search/?text={q}"
    # google only if explicitly allowed
    return f"https://www.google.com/search?q={q}&hl=en&gl={cc}&brd_json=1"


def _brightdata_rest_search(
    *,
    api_key: str,
    zone: str,
    engine: str,
    query: str,
    country: str,
    max_results: int,
) -> list[dict]:
    """REST Unlocker/SERP for engines the CLI does not parse (DDG, Yahoo, …)."""
    import urllib.request

    url = _rest_search_url(engine, query, country)
    body: dict = {"zone": zone, "url": url, "format": "raw"}
    # Prefer parsed Bing when using REST for bing
    if engine == "bing":
        body = {
            "zone": zone,
            "format": "json",
            "data_format": "parsed_bing_api",
            "search_engine": "bing",
            "query": query,
        }
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        "https://api.brightdata.com/request",
        data=data,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw_bytes = resp.read()
        ctype = (resp.headers.get("Content-Type") or "").lower()
    text = raw_bytes.decode("utf-8", errors="replace")
    # JSON (parsed SERP / bing api)
    if "json" in ctype or text.lstrip().startswith("{") or text.lstrip().startswith("["):
        try:
            organic = _parse_bdata_organic(text)
            hits = _filter_linkedin_hits(organic, max_results)
            if hits:
                return hits
        except json.JSONDecodeError:
            pass
    return _linkedin_hits_from_html(text, max_results)


def search_via_brightdata(
    query: str,
    keys: BrightDataKeys,
    max_results: int = 15,
) -> list[dict]:
    """SERP via Bright Data: CLI (bing/yandex) then REST (DDG/Yahoo/Baidu/Naver)."""
    bdata = shutil.which("bdata") or shutil.which("brightdata")
    if not bdata:
        cand = Path("/opt/homebrew/bin/bdata")
        bdata = str(cand) if cand.is_file() else ""

    engines = []
    for e in list(keys.engines or []) + [keys.engine]:
        e = (e or "").strip().lower()
        if e and e not in engines and e != "google":
            engines.append(e)
    if not engines:
        engines = ["bing", "yandex", "duckduckgo", "yahoo", "baidu", "naver"]

    last_err = ""
    key_switches = 0
    max_key_switches = max(2, len(keys.key_paths))

    while key_switches < max_key_switches:
        if keys.remaining() <= 0 and not keys.force_advance_on_quota():
            raise SearchBlocked("Bright Data free-tier cap reached on all API keys")
        api_key = keys.current_key()
        label = keys.current_label()
        env = os.environ.copy()
        env["BRIGHTDATA_API_KEY"] = api_key

        for engine in engines:
            try:
                if engine in _CLI_ENGINES and bdata:
                    cmd = [
                        bdata,
                        "search",
                        "--json",
                        "--zone",
                        keys.zone,
                        "--engine",
                        engine,
                        "--country",
                        keys.country,
                        query,
                    ]
                    proc = subprocess.run(
                        cmd,
                        capture_output=True,
                        text=True,
                        timeout=120,
                        env=env,
                    )
                    keys.record_call()
                    out = (proc.stdout or "").strip()
                    err = (proc.stderr or "").strip()
                    if proc.returncode != 0:
                        blob = f"{err}\n{out}".lower()
                        last_err = err or out or f"exit {proc.returncode}"
                        if any(m in blob for m in _QUOTA_MARKERS):
                            print(f"  [Bright Data] quota on {label} — switching key")
                            if keys.force_advance_on_quota():
                                key_switches += 1
                                break
                            raise SearchBlocked(f"Bright Data quota: {last_err}")
                        print(
                            f"  [Bright Data] {engine} blocked "
                            f"({last_err.splitlines()[-1][:80]}) — next engine"
                        )
                        time.sleep(random.uniform(1.5, 3.5))
                        continue
                    try:
                        raw = _parse_bdata_organic(out)
                    except json.JSONDecodeError:
                        # Yandex often returns HTML even with --json
                        hits = _linkedin_hits_from_html(out, max_results)
                        if hits:
                            print(
                                f"  [Bright Data/{label}/{engine}] {len(hits)} "
                                f"linkedin hits (html) | left≈{keys.remaining()}"
                            )
                            return hits
                        last_err = f"{engine}: non-JSON"
                        print(f"  [Bright Data] {engine} non-JSON — next engine")
                        continue
                    hits = _filter_linkedin_hits(raw, max_results)
                    # If parsed JSON had no linkedin links, also try HTML scrape of body
                    if not hits and out:
                        hits = _linkedin_hits_from_html(out, max_results)
                    print(
                        f"  [Bright Data/{label}/{engine}] {len(hits)} linkedin hits "
                        f"({len(raw)} organic) | key calls left≈{keys.remaining()}"
                    )
                    return hits

                # REST path: duckduckgo / yahoo / baidu / naver (+ bing fallback)
                if engine in _REST_ENGINES or (engine == "bing" and not bdata):
                    hits = _brightdata_rest_search(
                        api_key=api_key,
                        zone=keys.zone,
                        engine=engine,
                        query=query,
                        country=keys.country,
                        max_results=max_results,
                    )
                    keys.record_call()
                    print(
                        f"  [Bright Data/{label}/{engine}/rest] {len(hits)} "
                        f"linkedin hits | key calls left≈{keys.remaining()}"
                    )
                    return hits

                print(f"  [Bright Data] skip unknown engine {engine}")
            except SearchBlocked:
                raise
            except Exception as exc:
                last_err = str(exc)
                blob = last_err.lower()
                if any(m in blob for m in _QUOTA_MARKERS):
                    print(f"  [Bright Data] quota on {label} — switching key")
                    if keys.force_advance_on_quota():
                        key_switches += 1
                        break
                    raise SearchBlocked(f"Bright Data quota: {last_err}")
                print(f"  [Bright Data] {engine} error — next: {last_err[:120]}")
                time.sleep(random.uniform(1.5, 3.5))
                continue
        else:
            print(
                f"  [Bright Data] all engines blocked for this query "
                f"({(last_err or 'unknown').splitlines()[-1][:100]}) "
                "— treating as no_results"
            )
            return []

        continue

    raise SearchBlocked(f"Bright Data search failed after key switches: {last_err}")


def search_linkedin_profiles(
    query: str,
    max_results: int = 15,
    gate: EngineGate | None = None,
    bd_keys: BrightDataKeys | None = None,
    fallback_to_ddgs: bool = False,
) -> list[dict]:
    """Web search keeping linkedin.com/in hits (Bright Data first, optional ddgs)."""
    if bd_keys is not None:
        try:
            return search_via_brightdata(query, bd_keys, max_results=max_results)
        except SearchBlocked:
            if not fallback_to_ddgs:
                raise
            print("  [Bright Data] blocked — falling back to local ddgs engines")

    try:
        from ddgs import DDGS
    except ImportError:
        from duckduckgo_search import DDGS  # type: ignore

    gate = gate or EngineGate()
    last_err: Exception | None = None
    engines_tried = 0

    while engines_tried < max(3, len(gate.engines)):
        engine = gate.wait_for_engine()
        engines_tried += 1
        try:
            with DDGS() as ddgs:
                raw = list(
                    ddgs.text(
                        query,
                        max_results=max(max_results * 2, 20),
                        backend=engine,
                    )
                )
            hits = _filter_linkedin_hits(raw, max_results)
            cool = gate._record(engine, found=bool(raw))
            if cool:
                print(f"  [cooldown] {engine} empty streak — paused {cool:.0f}s")
            else:
                print(f"  [engine] {engine} → {len(hits)} linkedin hits ({len(raw)} raw)")
            return hits
        except SearchBlocked:
            raise
        except Exception as exc:
            last_err = exc
            msg = str(exc).lower()
            transient = any(m in msg for m in _TRANSIENT_MARKERS)
            blocked = any(m in msg for m in _BLOCK_MARKERS) or not transient
            secs = gate._cool(engine, transient=transient or not blocked)
            kind = "network" if transient else "block"
            print(f"  [cooldown] {engine} {kind}: {exc} — paused {secs:.0f}s")
            continue

    if last_err:
        raise SearchBlocked(str(last_err)) from last_err
    raise SearchBlocked("search failed on all engines")


def save_person(conn: sqlite3.Connection, row: dict) -> bool:
    try:
        conn.execute(
            """
            INSERT OR IGNORE INTO people (
                country, company_id, company_name, company_domain,
                person_name, job_title, profile_url,
                email_firstname, email_firstname_lastname,
                email_firstinitial_lastname, email_firstnamelastname,
                query_used, source_title, scraped_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["country"],
                row["company_id"],
                row["company_name"],
                row["company_domain"],
                row["person_name"],
                row["job_title"],
                row["profile_url"],
                row.get("email_firstname"),
                row.get("email_firstname_lastname"),
                row.get("email_firstinitial_lastname"),
                row.get("email_firstnamelastname"),
                row.get("query_used"),
                row.get("source_title"),
                utc_now(),
            ),
        )
        conn.commit()
        return True
    except sqlite3.Error:
        return False


def mark_progress(
    conn: sqlite3.Connection,
    *,
    country: str,
    company_id: int,
    company_name: str,
    company_domain: str,
    status: str,
    people_found: int = 0,
    last_error: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO company_progress (
            country, company_id, company_name, company_domain,
            status, people_found, last_error, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(country, company_id) DO UPDATE SET
            status = excluded.status,
            people_found = excluded.people_found,
            last_error = excluded.last_error,
            updated_at = excluded.updated_at
        """,
        (
            country,
            company_id,
            company_name,
            company_domain,
            status,
            people_found,
            (last_error or "")[:400] or None,
            utc_now(),
        ),
    )
    conn.commit()


def already_done(conn: sqlite3.Connection, country: str, company_id: int) -> bool:
    row = conn.execute(
        """
        SELECT status FROM company_progress
        WHERE country = ? AND company_id = ?
        """,
        (country, company_id),
    ).fetchone()
    # deferred/failed are retried on the next run
    return bool(row and row["status"] in {"done", "no_results"})


def print_status(out_db: Path, scrape_root: Path, countries: list[str]) -> None:
    out = connect(out_db)
    init_output_db(out)
    people = out.execute("SELECT COUNT(*) FROM people").fetchone()[0]
    by_status = out.execute(
        "SELECT status, COUNT(*) FROM company_progress GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall()
    print(f"Output DB: {out_db}")
    print(f"  people rows : {people}")
    if by_status:
        print("  company progress:")
        for s, n in by_status:
            print(f"    {s:12} {n}")
    try:
        key_rows = out.execute(
            "SELECT key_label, calls_used, calls_cap, exhausted FROM api_key_usage ORDER BY 1"
        ).fetchall()
    except sqlite3.Error:
        key_rows = []
    if key_rows:
        print("  Bright Data API keys:")
        for r in key_rows:
            flag = "EXHAUSTED" if int(r["exhausted"] or 0) else "active"
            print(
                f"    {r['key_label']}: {r['calls_used']}/{r['calls_cap']} ({flag})"
            )
    print("  source company counts (with domain):")
    for c in countries:
        n = len(load_companies(scrape_root, c, limit=None))
        if n:
            print(f"    {c:20} {n}")
    out.close()


def export_csv(out_db: Path, csv_path: Path, country: str | None = None) -> int:
    conn = connect(out_db)
    init_output_db(conn)
    sql = """
        SELECT country, company_name, company_domain, person_name, job_title,
               profile_url,
               email_firstname, email_firstname_lastname,
               email_firstinitial_lastname, email_firstnamelastname
        FROM people
    """
    params: list = []
    if country:
        sql += " WHERE country = ?"
        params.append(country)
    sql += " ORDER BY country, company_name, person_name"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "country",
                "company_name",
                "company_domain",
                "person_name",
                "job_title",
                "profile_url",
                "email_firstname",
                "email_firstname_lastname",
                "email_firstinitial_lastname",
                "email_firstnamelastname",
            ]
        )
        for r in rows:
            w.writerow([r[k] for k in r.keys()])
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--config", type=Path, default=PROJECT_DIR / "config.json")
    parser.add_argument("--country", action="append", default=None,
                        help="Repeatable, e.g. --country United_States")
    parser.add_argument("--all", action="store_true", help="All countries in config")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max companies per country this run (default: config default_company_limit or 4500)",
    )
    parser.add_argument("--print-queries", action="store_true",
                        help="Only print browser queries + Google URLs (no search)")
    parser.add_argument("--open-browser", action="store_true",
                        help="With --print-queries, open first N Google tabs")
    parser.add_argument("--export-csv", type=Path, default=None)
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--force", action="store_true",
                        help="Re-query companies already marked done")
    args = parser.parse_args()

    load_dotenv(PROJECT_DIR / ".env")
    cfg = load_config(args.config)
    scrape_root = Path(cfg["scrape_root"])
    out_db = PROJECT_DIR / cfg.get("output_db", "data/leadership.db")
    title_terms = list(cfg.get("title_terms") or [])
    formats = list(cfg.get("email_formats") or DEFAULT_FORMATS)
    max_results = int(cfg.get("max_results_per_company") or 15)
    pause = cfg.get("pause_seconds") or [8, 14]
    if isinstance(pause, (int, float)):
        pause = [float(pause), float(pause)]
    if args.limit is None:
        args.limit = int(cfg.get("default_company_limit") or 4500)

    bd_cfg = cfg.get("brightdata") or {}
    bd_keys: BrightDataKeys | None = None
    if bd_cfg.get("enabled", True):
        key_files = [
            (PROJECT_DIR / name) if not Path(name).is_absolute() else Path(name)
            for name in (bd_cfg.get("api_key_files") or ["brightdataapicsgorama.json"])
        ]
        bd_engines = [
            (e or "").strip().lower()
            for e in (bd_cfg.get("engines") or [])
            if (e or "").strip()
        ]
        if not bd_engines:
            bd_engines = ["bing", "yandex", "duckduckgo", "yahoo", "baidu", "naver"]
        if not bd_cfg.get("allow_google"):
            bd_engines = [e for e in bd_engines if e != "google"]
        bd_keys = BrightDataKeys(
            key_paths=key_files,
            calls_per_key=int(bd_cfg.get("calls_per_key") or 4500),
            zone=(bd_cfg.get("zone") or os.environ.get("BRIGHTDATA_UNLOCKER_ZONE") or "cli_unlocker"),
            engine=(bd_engines[0] if bd_engines else "bing"),
            engines=bd_engines
            or ["bing", "yandex", "duckduckgo", "yahoo", "baidu", "naver"],
            country=(bd_cfg.get("country") or "us"),
        )
    fallback_ddgs = bool(bd_cfg.get("fallback_to_ddgs", False))

    cool_cfg = cfg.get("engine_cooldown") or {}
    gate = EngineGate(
        engines=list(cool_cfg.get("engines") or ["bing", "brave", "duckduckgo", "mojeek", "yahoo"]),
        min_interval=float(cool_cfg.get("min_interval_seconds") or 10),
        cooldown_base=float(cool_cfg.get("cooldown_base_seconds") or 300),
        cooldown_max=float(cool_cfg.get("cooldown_max_seconds") or 3600),
        transient_cooldown=float(cool_cfg.get("transient_cooldown_seconds") or 60),
        empty_streak_block=int(cool_cfg.get("empty_streak_block") or 12),
        max_wait=float(cool_cfg.get("max_wait_seconds") or 1200),
    )

    countries = list(args.country or [])
    if args.all or not countries:
        if args.all or args.status or args.export_csv:
            countries = list(cfg.get("countries") or [])
        elif not countries:
            print("Pass --country United_States or --all")
            return 2

    if args.status:
        print_status(out_db, scrape_root, countries)
        return 0

    if args.export_csv:
        n = export_csv(out_db, args.export_csv, country=(countries[0] if len(countries) == 1 else None))
        print(f"Exported {n} rows → {args.export_csv}")
        return 0

    if args.print_queries:
        opened = 0
        for country in countries:
            companies = load_companies(scrape_root, country, limit=args.limit)
            print(f"\n# {country} ({len(companies)} companies)")
            for co in companies:
                q = build_query(co["company_name"], title_terms)
                url = browser_search_url(q)
                print(q)
                print(f"  {url}")
                if args.open_browser and opened < (args.limit or 5):
                    import webbrowser

                    webbrowser.open_new_tab(url)
                    opened += 1
                    time.sleep(0.4)
        return 0

    out = connect(out_db)
    init_output_db(out)
    if bd_keys is not None:
        bd_keys.attach_db(out)
        print(
            f"[Bright Data] key={bd_keys.current_label()} "
            f"remaining≈{bd_keys.remaining()}/{bd_keys.calls_per_key} "
            f"zone={bd_keys.zone}"
        )

    total_people = 0
    total_companies = 0
    for country in countries:
        companies = load_companies(scrape_root, country, limit=args.limit)
        if not companies:
            print(f"[{country}] no company DB or empty: {country_db_path(scrape_root, country)}")
            continue
        print("=" * 64)
        print(f"[{country}] {len(companies)} companies | formats={formats}")
        if bd_keys is not None:
            print(f"Search: Bright Data (cap {bd_keys.calls_per_key}/key, auto-switch)")
        print("=" * 64)

        for i, co in enumerate(companies, 1):
            cid = co["company_id"]
            name = co["company_name"]
            domain = co["company_domain"]
            if not args.force and already_done(out, country, cid):
                continue
            if not domain:
                mark_progress(
                    out, country=country, company_id=cid, company_name=name,
                    company_domain="", status="no_domain",
                )
                continue

            query = build_query(name, title_terms)
            print(f"[{i}/{len(companies)}] {name} ({domain})")
            print(f"  Q: {query}")
            if bd_keys is not None:
                print(
                    f"  Bright Data key={bd_keys.current_label()} "
                    f"left≈{bd_keys.remaining()}"
                )
            else:
                print(f"  engines: {gate.status_line()}")

            try:
                hits = search_linkedin_profiles(
                    query,
                    max_results=max_results,
                    gate=gate,
                    bd_keys=bd_keys,
                    fallback_to_ddgs=fallback_ddgs,
                )
            except SearchBlocked as exc:
                msg = str(exc)
                print(f"  SEARCH BLOCKED: {msg}")
                mark_progress(
                    out, country=country, company_id=cid, company_name=name,
                    company_domain=domain, status="deferred",
                    last_error=msg,
                )
                # Stop run when free-tier keys are used up — wait for key 2.
                if (
                    "all API keys" in msg
                    or "free-tier cap" in msg
                    or "cap reached" in msg
                    or "Bright Data quota" in msg
                ):
                    print("  Stopping this run. Add key 2 and re-run to continue.")
                    out.close()
                    return 3
                # Other hard blocks: brief pause, continue (captcha now retries inside search)
                time.sleep(random.uniform(5, 12))
                continue
            except Exception as exc:
                print(f"  SEARCH FAIL: {exc}")
                mark_progress(
                    out, country=country, company_id=cid, company_name=name,
                    company_domain=domain, status="failed", last_error=str(exc),
                )
                time.sleep(random.uniform(pause[0], pause[-1]))
                continue

            found = 0
            seen_urls: set[str] = set()
            for hit in hits:
                person = parse_person_from_hit(hit["title"], hit["url"], name)
                if not person:
                    continue
                if person["profile_url"] in seen_urls:
                    continue
                seen_urls.add(person["profile_url"])
                emails = email_columns(person["person_name"], domain, formats)
                row = {
                    "country": country,
                    "company_id": cid,
                    "company_name": name,
                    "company_domain": domain,
                    "query_used": query,
                    **person,
                    **emails,
                }
                if save_person(out, row):
                    found += 1
                    total_people += 1
                    print(
                        f"  + {row['person_name']} | {row.get('job_title') or '-'} | "
                        f"{row.get('email_firstname_lastname') or row.get('email_firstname')}"
                    )

            status = "done" if found else "no_results"
            mark_progress(
                out, country=country, company_id=cid, company_name=name,
                company_domain=domain, status=status, people_found=found,
            )
            total_companies += 1
            print(f"  → {found} people")
            time.sleep(random.uniform(pause[0], pause[-1]))

    out.close()
    print("=" * 64)
    print(f"Finished | companies={total_companies} people_added≈{total_people}")
    print(f"DB: {out_db}")
    print("Export: python3 find_leaders.py --export-csv data/leadership.csv --all")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
