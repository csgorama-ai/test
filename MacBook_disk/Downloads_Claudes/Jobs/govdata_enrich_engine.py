"""Shared parallel website + email enrichment for GovData_* scrapers.

Mirrors India FacultyScraper concurrency: many employers at once (Playwright
pages + asyncio semaphore), instead of one sequential browser tab.
Also queues rows that already have a website but still lack emails.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import socket
import sqlite3
import sys
import threading
import time
import urllib.parse
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any, Optional

import requests

import multi_search

try:
    from email_validator_helper import is_valid_contact_email, normalize_scraped_email
except ImportError:
    def normalize_scraped_email(email: str) -> str:  # type: ignore
        import urllib.parse

        return re.sub(r"\s+", "", urllib.parse.unquote(str(email or "")).strip().lower())

    def is_valid_contact_email(email: str) -> bool:  # type: ignore
        e = normalize_scraped_email(email)
        if not e or "%" in e or "@" not in e:
            return False
        local, _, domain = e.partition("@")
        if not local or "." not in domain:
            return False
        if domain in {"email.com", "example.com", "domain.com", "test.com", "xxx.com"}:
            return False
        return True

# DNS / connect ceiling (seconds). Prevents indefinite socket hangs.
socket.setdefaulttimeout(2.0)

SKIP_SEARCH_DOMAINS = (
    "bing.com",
    "microsoft.com",
    "msn.com",
    "live.com",
    "gov",
    "wikipedia.org",
    "facebook.com",
    "linkedin.com",
    "twitter.com",
    "instagram.com",
    "youtube.com",
    "glassdoor.com",
    "indeed.com",
    "yelp.com",
    "bloomberg.com",
    "dnb.com",
    "opencorporates.com",
    "healthgrades.com",
    "google.com",
    "merriam-webster.com",
    "clevelandclinic.org",
    "mayoclinic.org",
    "nih.gov",
    "cdc.gov",
    "justia.com",
    "yahoo.com",
    "yandex.com",
    "duckduckgo.com",
    "rocketreach.co",
    "signalhire.com",
    "zoominfo.com",
    "manta.com",
    "yellowpages.com",
    "bbb.org",
    "crunchbase.com",
    "ziprecruiter.com",
    "netflix.com",
    "github.com",
)

CAREER_KEYWORDS = (
    "career",
    "job",
    "vacanc",
    "apply",
    "work with us",
    "join our",
    "karriere",
    "stellen",
    "emplois",
    "trabajo",
    "opportunit",
)

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    "Connection": "close",
}

# Thread-local sessions — a shared requests.Session is not safe under ThreadPool
# and can contribute to multi-worker freezes.
_thread_local = threading.local()

DEFAULT_WORKERS = 15
DEFAULT_LIMIT = 0  # 0 = process all pending (no batch cap)
# Clear Terminal after this many console lines (was every 100 companies → often <10 lines)
DEFAULT_TERMINAL_REFRESH = 50
AUDIO_EVERY = 500  # speak pending % every N console lines
BEEP_EVERY = 20  # short system beep every N records while pending remains
# Cap page size: uncapped HTML + email regex held the GIL ~1h and froze all workers
MAX_HTML_BYTES = 250_000
MAX_DNS_CANDIDATES = 12
REQUEST_TIMEOUT = (3.0, 8.0)  # (connect, read) seconds
COMPANY_BUDGET_SEC = 40  # soft wall-clock budget per employer
STALL_WARN_SEC = 90  # no progress → audible warning
STALL_FATAL_SEC = 240  # no progress → abandon pool and continue remaining work
SEARCH_MAX_WAIT_SEC = 60  # wait for a paused search engine at most this long per company
EMAIL_REGEX = re.compile(
    r"[a-zA-Z0-9._%+-]{1,64}@[a-zA-Z0-9.-]{1,255}\.[a-zA-Z]{2,24}"
)
HREF_REGEX = re.compile(r'(?i)href=["\']([^"\']{1,400})["\']')


def _http() -> requests.Session:
    sess = getattr(_thread_local, "session", None)
    if sess is None:
        sess = requests.Session()
        sess.headers.update(HTTP_HEADERS)
        _thread_local.session = sess
    return sess


def play_system_beep() -> None:
    """Short system beep (no speech) — Mac osascript / Windows Beep / terminal bell."""
    try:
        if sys.platform == "win32":
            import winsound

            winsound.Beep(1000, 120)
        elif sys.platform == "darwin":
            import subprocess

            subprocess.Popen(
                ["osascript", "-e", "beep"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            sys.stdout.write("\a")
            sys.stdout.flush()
    except Exception:
        pass


def clear_terminal() -> None:
    """Clear visible screen and scrollback (macOS Terminal / iTerm RAM fix)."""
    try:
        if not sys.stdout.isatty():
            return
        # ESC[3J = scrollback, ESC[H = home, ESC[2J = clear screen
        sys.stdout.write("\033[3J\033[H\033[2J")
        sys.stdout.flush()
    except Exception:
        pass


class _ConsoleRefreshHandler(logging.Handler):
    """Clear Terminal every N lines; speak pending % every audio_every lines."""

    def __init__(
        self,
        every: int,
        label: str,
        *,
        audio_every: int,
        total: int,
        progress_state: dict,
    ):
        super().__init__(level=logging.INFO)
        self.every = max(0, int(every))
        self.audio_every = max(0, int(audio_every))
        self.label = label
        self.total = max(0, int(total))
        self.progress_state = progress_state
        self._lines_since_clear = 0
        self._lines_since_audio = 0
        self._lock = threading.Lock()
        self.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            with self._lock:
                if self.every and self._lines_since_clear >= self.every:
                    clear_terminal()
                    done = int(self.progress_state.get("done", 0))
                    banner = (
                        f"{time.strftime('%Y-%m-%d %H:%M:%S')} [INFO] "
                        f"=== {self.label} Enricher | console refreshed "
                        f"(every {self.every} lines) | {done}/{self.total} ===\n"
                    )
                    sys.stdout.write(banner)
                    sys.stdout.flush()
                    self._lines_since_clear = 0
                sys.stdout.write(msg + "\n")
                sys.stdout.flush()
                add = 1 + msg.count("\n")
                self._lines_since_clear += add
                self._lines_since_audio += add
                if (
                    self.audio_every
                    and self.total > 0
                    and self._lines_since_audio >= self.audio_every
                ):
                    done = int(self.progress_state.get("done", 0))
                    pending_pct = 100.0 * max(0, self.total - done) / self.total
                    sys.stdout.write(
                        f"{time.strftime('%Y-%m-%d %H:%M:%S')} [INFO] "
                        f"  [Audio] Milestone: {pending_pct:.2f}% pending "
                        f"({done}/{self.total})\n"
                    )
                    sys.stdout.flush()
                    play_progress_audio(
                        done, label=f"{self.label} Enricher", total=self.total
                    )
                    self._lines_since_audio = 0
                    self._lines_since_clear += 1
        except Exception:
            self.handleError(record)


def start_prevent_sleep():
    """Keep Mac awake while enriching (no keyboard/mouse needed)."""
    import subprocess

    if sys.platform != "darwin":
        return None
    try:
        return subprocess.Popen(
            ["caffeinate", "-dims", "-w", str(os.getpid())],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return None


def stop_prevent_sleep(proc) -> None:
    if proc is None:
        return
    try:
        proc.terminate()
    except Exception:
        pass


def play_progress_audio(
    companies_in_cycle: int,
    label: str = "Sponsor Enricher",
    *,
    total: int = 0,
) -> None:
    """Audible cue: speak pending % only (2 decimal places)."""
    import subprocess

    if total > 0:
        pending_pct = 100.0 * max(0, total - companies_in_cycle) / total
        msg = f"{label}, {pending_pct:.2f} percent pending"
    else:
        msg = f"{label}, {companies_in_cycle} companies processed"
    if sys.platform == "win32":
        try:
            import winsound

            winsound.Beep(880, 180)
            winsound.Beep(1175, 220)
        except Exception:
            pass
        try:
            safe = msg.replace("'", "''")
            subprocess.Popen(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "Add-Type -AssemblyName System.Speech; "
                    f"(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{safe}')",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
        return

    try:
        subprocess.Popen(
            ["say", msg] if sys.platform == "darwin" else ["espeak", msg],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def play_status_audio(message: str) -> None:
    """Short spoken status (start / finished)."""
    import subprocess

    if sys.platform == "win32":
        try:
            safe = message.replace("'", "''")
            subprocess.Popen(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "Add-Type -AssemblyName System.Speech; "
                    f"(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{safe}')",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
        return
    try:
        subprocess.Popen(
            ["say", message] if sys.platform == "darwin" else ["espeak", message],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def clean_company_query(name: str) -> str:
    cleaned = re.sub(
        r"\b(Inc\.|Inc|LLC|LLP|Corp\.|Corp|Corporation|P\.C\.|PLLC|PC|Ltd\.|Ltd|"
        r"Co\.|Co|Company|Group|Holdings|Services|Systems|Technologies|Solutions|"
        r"Infotech|Consultants|Engineering|AG|GmbH|B\.V\.|BV|SA|SAS|S.A.|S.L.|SL|"
        r"S.R.L.|SRL|Sp\.\ z\ o\.o\.|S\.A\.)\b",
        "",
        name,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"[^a-zA-Z0-9]", "", cleaned).lower().strip()
    return (
        cleaned
        if len(cleaned) >= 3
        else re.sub(r"[^a-zA-Z0-9]", "", name).lower().strip()
    )


def check_domain_dns(domain: str) -> Optional[str]:
    try:
        ip = socket.gethostbyname(domain)
        if ip:
            return (
                f"https://www.{domain}"
                if not domain.startswith("www.")
                else f"https://{domain}"
            )
    except Exception:
        pass
    return None


def resolve_domain_direct(company_name: str, country_tlds: list[str]) -> Optional[str]:
    company_name = re.sub(r"^\d+\.\s+", "", company_name)
    cleaned = clean_company_query(company_name)
    raw = re.sub(r"[^a-zA-Z0-9]", "", company_name).lower()

    candidates: list[str] = []
    stop = {
        "inc",
        "llc",
        "corp",
        "corporation",
        "llp",
        "ltd",
        "co",
        "company",
        "group",
        "holdings",
        "services",
        "systems",
        "gmbh",
        "bv",
        "sa",
        "sl",
        "srl",
        "ag",
    }
    for base in list(dict.fromkeys([cleaned, raw])):
        if base and len(base) >= 3:
            for tld in country_tlds:
                candidates.extend([f"{base}{tld}", f"www.{base}{tld}"])
            words = [
                w
                for w in re.split(r"[^a-zA-Z0-9]", company_name)
                if len(w) >= 3 and w.lower() not in stop
            ]
            if len(words) >= 2:
                joined = "".join(words).lower()
                for tld in country_tlds[:2]:
                    candidates.extend([f"{joined}{tld}", f"www.{joined}{tld}"])

    candidates = list(dict.fromkeys(candidates))
    # Sequential DNS with early exit — nesting ThreadPools per worker blew RAM
    for domain in candidates[:MAX_DNS_CANDIDATES]:
        res = check_domain_dns(domain)
        if res:
            return res
    return None


def extract_emails(html: str) -> list[str]:
    """Extract emails from a bounded slice, in chunks, so regex cannot monopolize the GIL."""
    text = html[:MAX_HTML_BYTES]
    valid: list[str] = []
    chunk = 40_000
    for i in range(0, len(text), chunk):
        for e in EMAIL_REGEX.findall(text[i : i + chunk]):
            # Decode %20… then validate; keep only cleaned real addresses
            clean = normalize_scraped_email(e)
            if is_valid_contact_email(clean) and clean not in valid:
                valid.append(clean)
                if len(valid) >= 25:
                    return valid
    return valid


def _usable_website(website: Optional[str]) -> Optional[str]:
    if not website:
        return None
    w = website.strip()
    if not w:
        return None
    # Reject sentinels and "https://NONE_FOUND" left by older runs that prepended a scheme
    bare = w
    if "://" in bare:
        bare = bare.split("://", 1)[1]
    bare = bare.strip("/").upper()
    if bare in {"NOT_FOUND", "NONE_FOUND", "NONE", "N/A", "NULL"} or w.upper() in {
        "NOT_FOUND",
        "NONE_FOUND",
        "NONE",
        "N/A",
    }:
        return None
    if not w.startswith("http"):
        w = "https://" + w
    return w


def _normalize_dead_websites(cur: sqlite3.Cursor, table: str) -> int:
    """Fix legacy sentinels so they leave the pending queue (e.g. https://NONE_FOUND)."""
    cur.execute(
        f"""
        UPDATE {table}
        SET website = 'NOT_FOUND'
        WHERE UPPER(TRIM(COALESCE(website, ''))) IN (
            'NONE_FOUND', 'HTTPS://NONE_FOUND', 'HTTP://NONE_FOUND',
            'HTTPS://NONE_FOUND/', 'HTTP://NONE_FOUND/'
        )
        """
    )
    return cur.rowcount


PENDING_WHERE = """
(
    website IS NULL OR TRIM(COALESCE(website, '')) = ''
    OR email IS NULL OR TRIM(COALESCE(email, '')) = ''
)
AND COALESCE(website, '') NOT IN ('NOT_FOUND', 'NONE_FOUND')
AND UPPER(TRIM(COALESCE(website, ''))) NOT IN (
    'HTTPS://NONE_FOUND', 'HTTP://NONE_FOUND',
    'HTTPS://NONE_FOUND/', 'HTTP://NONE_FOUND/'
)
AND UPPER(TRIM(COALESCE(email, ''))) NOT IN ('NONE_FOUND', 'NOT_FOUND')
"""


def search_website_http(
    org_name: str,
    city: Optional[str],
    search_hint: str,
    country_tlds: Optional[list[str]] = None,
) -> Optional[str]:
    """Multi-engine search (Seznam / Brave / Mojeek — no Google, Bing, DuckDuckGo).

    Only a result whose domain matches the company name is accepted; the first
    hit alone gave wrong companies (e.g. cleartax.in for '12B Solicitors').
    Raises multi_search.SearchBlocked when every engine is paused, so the row
    stays pending instead of being marked NOT_FOUND.
    """
    name = re.sub(r"\s+", " ", re.sub(r"^\d+\.\s+", "", org_name)).strip()
    query = f"{multi_search.company_query(name, search_hint)} {city or ''}".strip()
    try:
        # Short wait: STALL_FATAL_SEC abandons the pool if workers block for minutes
        return multi_search.find_company_website(
            name, query, country_tlds, max_wait=SEARCH_MAX_WAIT_SEC
        )
    except multi_search.SearchBlocked:
        raise
    except Exception:
        return None


WIKIDATA_SPARQL_URL = "https://query.wikidata.org/sparql"
WIKIDATA_HEADERS = {
    "User-Agent": "GovDataEnricher/1.0 (csgorama@gmail.com)",
    "Accept": "application/sparql-results+json",
}
WIKIDATA_TIMEOUT = (10.0, 120.0)
# Label languages for name matching; all-language label dumps get truncated by WDQS (UK ~90 MB)
WIKIDATA_LABEL_LANGS = {
    "Q35": ("da",),  # Denmark
    "Q55": ("nl",),  # Netherlands
    "Q20": ("nb", "nn", "no"),  # Norway
    "Q34": ("sv",),  # Sweden
    "Q33": ("fi", "sv"),  # Finland
    "Q142": ("fr",),  # France
    "Q31": ("nl", "fr", "de"),  # Belgium
    "Q38": ("it",),  # Italy
    "Q29": ("es", "ca"),  # Spain
    "Q45": ("pt",),  # Portugal
    "Q36": ("pl",),  # Poland
    "Q218": ("ro",),  # Romania
    "Q213": ("cs",),  # Czechia
    "Q183": ("de",),  # Germany
    "Q40": ("de",),  # Austria
    "Q39": ("de", "fr", "it"),  # Switzerland
    "Q27": ("ga",),  # Ireland
    "Q145": (),  # United Kingdom
}
_ORG_SUFFIX_RE = re.compile(
    r"\b(a/s|aps|p/s|i/s|k/s|amba|a\.m\.b\.a\.|smba|fmba|ivs|holding|danmark|denmark|"
    r"as|asa|ab|oy|oyj|bv|b\.v\.|nv|n\.v\.|gmbh|ag|ltd|limited|plc|llc|llp|inc|"
    r"sa|sas|srl|spa|s\.p\.a\.|sl)\b",
    re.IGNORECASE,
)


def normalize_org_name(name: str) -> str:
    n = _ORG_SUFFIX_RE.sub(" ", str(name or "").lower())
    return re.sub(r"[^a-z0-9æøåäöüéèàç]", "", n)


def normalize_registry_id(value: Any) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def registry_id_keys(value: Any) -> list[str]:
    """Alnum key plus digits-only key (matches 'BE 0425.290.662' to '0425290662')."""
    key = normalize_registry_id(value)
    keys = [key] if key else []
    digits = re.sub(r"\D", "", key)
    if len(digits) >= 6 and digits != key:
        keys.append(digits)
    return keys


def site_host(url: Optional[str]) -> str:
    u = str(url or "").strip()
    if not u:
        return ""
    host = urllib.parse.urlparse(u if "://" in u else "https://" + u).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def _wikidata_query(query: str) -> list[dict]:
    resp = requests.get(
        WIKIDATA_SPARQL_URL,
        params={"query": query, "format": "json"},
        headers=WIKIDATA_HEADERS,
        timeout=WIKIDATA_TIMEOUT,
    )
    resp.raise_for_status()
    # strict=False: some Wikidata labels contain raw control characters
    return json.loads(resp.text, strict=False).get("results", {}).get("bindings", [])


def load_wikidata_websites(
    id_prop: Optional[str],
    country_qid: Optional[str],
    logger: logging.Logger,
    *,
    id_same_country: bool = False,
) -> tuple[dict[str, str], dict[str, str]]:
    """Official websites (P856) keyed by registry ID and by unique normalized label."""
    by_id: dict[str, str] = {}
    by_name: dict[str, str] = {}
    if id_prop:
        # Shared IDs like EU VAT (P3608) need the country filter to avoid cross-country clashes
        country_filter = (
            f"?c wdt:P17 wd:{country_qid} ." if id_same_country and country_qid else ""
        )
        try:
            for b in _wikidata_query(
                f"SELECT ?id ?w WHERE {{ ?c wdt:{id_prop} ?id; wdt:P856 ?w . {country_filter} }}"
            ):
                for key in registry_id_keys(b["id"]["value"]):
                    by_id.setdefault(key, b["w"]["value"])
        except Exception as e:
            logger.warning("Wikidata ID lookup (%s) failed: %s", id_prop, e)
    if country_qid:
        names: dict[str, set[str]] = {}
        langs = ("en", "mul") + tuple(WIKIDATA_LABEL_LANGS.get(country_qid, ()))
        # One query per language keeps each response small enough for WDQS (Germany/UK)
        for lang in dict.fromkeys(langs):
            rows: list[dict] = []
            for attempt in range(4):
                try:
                    rows = _wikidata_query(
                        f"SELECT ?label ?w WHERE {{ ?c wdt:P17 wd:{country_qid}; wdt:P856 ?w; "
                        f'rdfs:label ?label . FILTER(LANG(?label) = "{lang}") }}'
                    )
                    break
                except Exception as e:
                    if attempt == 3:
                        logger.warning(
                            "Wikidata name lookup (%s, %s) failed: %s", country_qid, lang, e
                        )
                    else:
                        time.sleep(10 * (attempt + 1))
            for b in rows:
                key = normalize_org_name(b["label"]["value"])
                if len(key) >= 3:
                    names.setdefault(key, set()).add(b["w"]["value"])
        # Drop ambiguous labels (same name -> different websites)
        by_name = {k: next(iter(v)) for k, v in names.items() if len(v) == 1}
    return by_id, by_name


def resolve_website_sync(
    org_name: str,
    city: Optional[str],
    *,
    country_tlds: list[str],
    search_hint: str,
    use_search: bool = True,
) -> Optional[str]:
    direct = resolve_domain_direct(org_name, country_tlds)
    if direct:
        return direct
    if not use_search:
        return None
    return search_website_http(org_name, city, search_hint, country_tlds)


def fetch_html_http(url: str, timeout: tuple[float, float] = REQUEST_TIMEOUT) -> str:
    try:
        with _http().get(
            url,
            timeout=timeout,
            allow_redirects=True,
            stream=True,
        ) as resp:
            if resp.status_code >= 400:
                return ""
            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_content(chunk_size=16_384):
                if not chunk:
                    continue
                chunks.append(chunk)
                total += len(chunk)
                if total >= MAX_HTML_BYTES:
                    break
            # Drop body early so Connection: close reclaims the socket
            try:
                resp.close()
            except Exception:
                pass
            raw = b"".join(chunks)[:MAX_HTML_BYTES]
            return raw.decode(resp.encoding or "utf-8", errors="ignore")
    except Exception:
        pass
    return ""


def _find_careers_url(website: str, html: str) -> str:
    """Find a careers/jobs link without nested regex (avoids catastrophic backtracking)."""
    from urllib.parse import urljoin

    snippet = html[: min(len(html), 120_000)]
    checked = 0
    for m in HREF_REGEX.finditer(snippet):
        checked += 1
        if checked > 1500:
            break
        href = m.group(1).strip()
        href_l = href.lower()
        if any(kw in href_l for kw in CAREER_KEYWORDS):
            if href.startswith("http"):
                return href
            return urljoin(website, href)
    # Fallback: keyword near href in a small window (bounded scans)
    lower = snippet.lower()
    for kw in CAREER_KEYWORDS:
        pos = 0
        hits = 0
        while hits < 20:
            idx = lower.find(kw, pos)
            if idx < 0:
                break
            hits += 1
            window = snippet[max(0, idx - 160) : idx + 160]
            hm = HREF_REGEX.search(window)
            if hm:
                href = hm.group(1).strip()
                if href.startswith("http"):
                    return href
                return urljoin(website, href)
            pos = idx + len(kw)
    return ""


def _save_result(
    db_path: Path,
    db_lock: threading.Lock,
    *,
    table: str,
    has_status: bool,
    org_id: int,
    org_name: str,
    website: Optional[str],
    email_str: str,
    careers_url: str,
    emails: list[str],
    email_source: str,
    found_site: bool,
) -> None:
    with db_lock:
        conn = sqlite3.connect(str(db_path), timeout=60.0)
        cur = conn.cursor()
        try:
            if found_site and website:
                status = "enriched" if emails else "no_email"
                try:
                    if has_status:
                        cur.execute(
                            f"UPDATE {table} SET website = ?, email = ?, careers_url = ?, "
                            f"status = ?, scraped_at = datetime('now') WHERE id = ?",
                            (website, email_str, careers_url or None, status, org_id),
                        )
                    else:
                        cur.execute(
                            f"UPDATE {table} SET website = ?, email = ?, careers_url = ? WHERE id = ?",
                            (website, email_str, careers_url or None, org_id),
                        )
                except Exception:
                    if has_status:
                        cur.execute(
                            f"UPDATE {table} SET website = ?, email = ?, status = ? WHERE id = ?",
                            (website, email_str, status, org_id),
                        )
                    else:
                        cur.execute(
                            f"UPDATE {table} SET website = ?, email = ? WHERE id = ?",
                            (website, email_str, org_id),
                        )
                for em in emails:
                    try:
                        cur.execute(
                            "INSERT OR IGNORE INTO company_emails "
                            "(company_id, company_name, website, email, source) "
                            "VALUES (?, ?, ?, ?, ?)",
                            (org_id, org_name, website, em, email_source),
                        )
                    except Exception:
                        try:
                            cur.execute(
                                "INSERT OR IGNORE INTO company_emails "
                                "(company_id, company_name, website, email) "
                                "VALUES (?, ?, ?, ?)",
                                (org_id, org_name, website, em),
                            )
                        except Exception:
                            pass
            else:
                try:
                    if has_status:
                        cur.execute(
                            f"UPDATE {table} SET website = 'NOT_FOUND', status = 'no_website', "
                            f"scraped_at = datetime('now') WHERE id = ?",
                            (org_id,),
                        )
                    else:
                        cur.execute(
                            f"UPDATE {table} SET website = 'NOT_FOUND' WHERE id = ?",
                            (org_id,),
                        )
                except Exception:
                    pass
            conn.commit()
        finally:
            conn.close()


def process_employer_sync(
    org_id: int,
    org_name: str,
    city: Optional[str],
    existing_website: Optional[str],
    *,
    db_path: Path,
    db_lock: threading.Lock,
    table: str,
    has_status: bool,
    country_tlds: list[str],
    search_hint: str,
    email_source: str,
    logger: logging.Logger,
    wikidata_site: Optional[str] = None,
    use_search: bool = True,
) -> None:
    deadline = time.monotonic() + COMPANY_BUDGET_SEC

    def _over_budget() -> bool:
        return time.monotonic() >= deadline

    website = _usable_website(existing_website)
    emails: list[str] = []
    careers_url = ""

    if not website and wikidata_site:
        website = wikidata_site
        logger.debug("  [+] WIKIDATA (%s): %s", org_name, website)

    if not website and not _over_budget():
        try:
            website = resolve_website_sync(
                org_name,
                city,
                country_tlds=country_tlds,
                search_hint=search_hint,
                use_search=use_search,
            )
        except multi_search.SearchBlocked:
            logger.info("  [!] All search engines paused — %s left pending for next run", org_name)
            return

    if website:
        logger.debug("  [+] WEBSITE: %s", website)
        html = "" if _over_budget() else fetch_html_http(website)
        if html and not _over_budget():
            careers_url = _find_careers_url(website, html)
            if careers_url:
                logger.debug("  [+] CAREERS: %s", careers_url)
            emails = extract_emails(html)
            if not emails and not _over_budget():
                contact_html = fetch_html_http(website.rstrip("/") + "/contact")
                if contact_html:
                    emails = extract_emails(contact_html)

        email_str = ", ".join(emails) if emails else "NONE_FOUND"
        if emails:
            logger.info("  [+] EMAILS (%s): %s", org_name, email_str[:120])
        else:
            logger.debug("  [-] No emails for %s — marking NONE_FOUND", org_name)
        _save_result(
            db_path,
            db_lock,
            table=table,
            has_status=has_status,
            org_id=org_id,
            org_name=org_name,
            website=website,
            email_str=email_str,
            careers_url=careers_url,
            emails=emails,
            email_source=email_source,
            found_site=True,
        )
    else:
        logger.debug("  [-] Could not resolve website: %s", org_name)
        _save_result(
            db_path,
            db_lock,
            table=table,
            has_status=has_status,
            org_id=org_id,
            org_name=org_name,
            website=None,
            email_str="",
            careers_url="",
            emails=[],
            email_source=email_source,
            found_site=False,
        )


def run_enrichment(
    *,
    db_path: Path,
    table: str,
    name_col: str,
    city_col: Optional[str],
    country_tlds: list[str],
    search_hint: str,
    email_source: str,
    label: str,
    workers: int = DEFAULT_WORKERS,
    limit: int = DEFAULT_LIMIT,
    terminal_refresh: int = DEFAULT_TERMINAL_REFRESH,
    wikidata_id_col: Optional[str] = None,
    wikidata_id_prop: Optional[str] = None,
    wikidata_country: Optional[str] = None,
    use_search: bool = True,
    wikidata_reseed: bool = False,
    wikidata_id_same_country: bool = False,
    retry_not_found: bool = False,
) -> None:
    logger = logging.getLogger(f"{label}_enricher")
    # Replace any prior handlers so console uses line-based refresh
    logger.handlers.clear()
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if not db_path.exists():
        logging.basicConfig(level=logging.INFO)
        logger.error("Database file not found: %s", db_path)
        return

    workers = max(1, workers)
    limit = max(0, int(limit))  # 0 = no batch cap (all pending)

    conn = sqlite3.connect(str(db_path), timeout=60.0)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=60000")
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS company_emails (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER,
            company_name TEXT,
            website TEXT,
            email TEXT UNIQUE,
            source TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()

    cols = {c[1] for c in cur.execute(f"PRAGMA table_info({table})")}
    has_status = "status" in cols
    if city_col and city_col not in cols:
        logger.warning(
            "Column %s missing on %s — continuing without city", city_col, table
        )
        city_col = None

    fixed = _normalize_dead_websites(cur, table)
    if fixed:
        conn.commit()

    retried = 0
    if retry_not_found:
        # Earlier searches (DuckDuckGo, often blocked) stamped these NOT_FOUND
        status_sql = ", status = 'pending'" if has_status else ""
        cur.execute(
            f"UPDATE {table} SET website = NULL, email = CASE WHEN UPPER(TRIM(COALESCE(email, ''))) "
            f"IN ('NONE_FOUND', 'NOT_FOUND') THEN NULL ELSE email END{status_sql} "
            f"WHERE website = 'NOT_FOUND'"
        )
        retried = cur.rowcount
        conn.commit()

    if wikidata_id_col and wikidata_id_col not in cols:
        logger.warning(
            "Column %s missing on %s — Wikidata ID match disabled", wikidata_id_col, table
        )
        wikidata_id_col = None

    wd_by_id: dict[str, str] = {}
    wd_by_name: dict[str, str] = {}
    if wikidata_id_prop or wikidata_country:
        wd_by_id, wd_by_name = load_wikidata_websites(
            wikidata_id_prop if wikidata_id_col else None,
            wikidata_country,
            logger,
            id_same_country=wikidata_id_same_country,
        )
    wd_hits = {"id": 0, "name": 0}
    wd_hits_lock = threading.Lock()

    def _wikidata_site_for(
        org_name: str, registry_id: Any, *, count: bool = True
    ) -> Optional[str]:
        for key in registry_id_keys(registry_id):
            if key in wd_by_id:
                if count:
                    with wd_hits_lock:
                        wd_hits["id"] += 1
                return wd_by_id[key]
        site = wd_by_name.get(normalize_org_name(org_name))
        if site and count:
            with wd_hits_lock:
                wd_hits["name"] += 1
        return site

    reseeded = 0
    if wikidata_reseed and (wd_by_id or wd_by_name):
        # Rows with no usable email: point them at the Wikidata website and re-queue.
        wd_id_sel = wikidata_id_col if wikidata_id_col else "NULL"
        candidates = cur.execute(
            f"""
            SELECT id, {name_col}, website, {wd_id_sel}
            FROM {table}
            WHERE email IS NULL OR TRIM(COALESCE(email, '')) = ''
               OR UPPER(TRIM(email)) IN ('NONE_FOUND', 'NOT_FOUND')
            """
        ).fetchall()
        updates = []
        for rid, rname, rweb, rreg in candidates:
            wd_site = _wikidata_site_for(rname, rreg, count=False)
            if wd_site and site_host(wd_site) != site_host(rweb):
                updates.append((wd_site, rid))
        if updates:
            status_sql = ", status = 'pending'" if has_status else ""
            cur.executemany(
                f"UPDATE {table} SET website = ?, email = NULL{status_sql} WHERE id = ?",
                updates,
            )
            conn.commit()
        reseeded = len(updates)

    city_expr = city_col if city_col else "NULL"
    wd_id_expr = wikidata_id_col if wikidata_id_col else "NULL"
    sql = f"""
        SELECT id, {name_col}, {city_expr}, website, email, {wd_id_expr}
        FROM {table}
        WHERE {PENDING_WHERE}
        ORDER BY
            CASE WHEN website IS NULL OR TRIM(COALESCE(website, '')) = '' THEN 0 ELSE 1 END,
            id
    """
    if limit > 0:
        sql += "\n        LIMIT ?"
        pending = cur.execute(sql, (limit,)).fetchall()
    else:
        pending = cur.execute(sql).fetchall()
    conn.close()

    total = len(pending)
    progress_state = {"done": 0}
    refresh_every = max(0, int(terminal_refresh))
    console_handler = _ConsoleRefreshHandler(
        every=refresh_every,
        label=label,
        audio_every=AUDIO_EVERY,
        total=total,
        progress_state=progress_state,
    )
    logger.addHandler(console_handler)

    if fixed:
        logger.info("Normalized %s dead website sentinels -> NOT_FOUND", fixed)
    if wikidata_id_prop or wikidata_country:
        logger.info(
            "Wikidata websites loaded: %s by registry ID (%s), %s by name (%s)",
            len(wd_by_id),
            wikidata_id_prop or "-",
            len(wd_by_name),
            wikidata_country or "-",
        )
    if wikidata_reseed:
        logger.info("Wikidata reseed: %s rows without email re-queued with Wikidata website", reseeded)
    if retry_not_found:
        logger.info("Retry NOT_FOUND: %s rows re-queued for website search", retried)
    logger.info(
        "Loaded %s pending %s sponsors | PARALLEL workers=%s limit=%s db=%s | "
        "beep/%s records, clear/%s lines, speak/%s lines",
        total,
        label,
        workers,
        "all" if limit <= 0 else limit,
        db_path,
        BEEP_EVERY,
        refresh_every,
        AUDIO_EVERY,
    )
    if not pending:
        logger.info("All %s companies enriched (no pending website/email gaps).", label)
        play_status_audio(f"{label} enricher, nothing pending")
        return

    if not use_search:
        logger.info("Web search disabled (--no-search): Wikidata + domain guess only")
    else:
        logger.info(
            "Web search: %s (rotating; no Google/Bing/DuckDuckGo)",
            ", ".join(multi_search.DEFAULT_ENGINES),
        )

    play_status_audio(f"{label} enricher starting, {total} companies, {workers} workers")
    caffeinate_proc = start_prevent_sleep()
    if caffeinate_proc is not None:
        logger.info("macOS sleep prevention active (caffeinate -dims -w %s)", os.getpid())
    db_lock = threading.Lock()
    done = 0
    done_lock = threading.Lock()
    last_progress_at = time.monotonic()
    stop_watchdog = threading.Event()

    def _mark_progress() -> None:
        nonlocal done, last_progress_at
        done += 1
        progress_state["done"] = done
        last_progress_at = time.monotonic()
        if done % 25 == 0 or done == total:
            logger.info("Progress %s/%s (workers=%s)", done, total, workers)
        # Beep every 20 records while still pending
        if done < total and done % BEEP_EVERY == 0:
            play_system_beep()

    def one(idx_row: tuple[int, tuple[Any, ...]]) -> str:
        idx, row = idx_row
        org_id, org_name, city, existing_web, _existing_email, registry_id = row
        logger.debug("[%s/%s] START %s (%s)", idx, total, org_name, city or "")
        try:
            wikidata_site = None
            if not _usable_website(existing_web) and (wd_by_id or wd_by_name):
                wikidata_site = _wikidata_site_for(org_name, registry_id)
            process_employer_sync(
                org_id,
                org_name,
                city,
                existing_web,
                db_path=db_path,
                db_lock=db_lock,
                table=table,
                has_status=has_status,
                country_tlds=country_tlds,
                search_hint=search_hint,
                email_source=email_source,
                logger=logger,
                wikidata_site=wikidata_site,
                use_search=use_search,
            )
            return "ok"
        except Exception as e:
            logger.error("  FAILED %s: %s", org_name, e)
            return "fail"
        finally:
            with done_lock:
                _mark_progress()

    def watchdog() -> None:
        """Alert (and eventually recycle the pool) if progress stalls."""
        warned = False
        while not stop_watchdog.wait(15.0):
            with done_lock:
                idle = time.monotonic() - last_progress_at
                cur_done = done
            if cur_done >= total:
                return
            if idle >= STALL_WARN_SEC and not warned:
                warned = True
                logger.warning(
                    "No progress for %.0fs (at %s/%s) — possible stuck worker; "
                    "will recycle pool if still stalled at %ss",
                    idle,
                    cur_done,
                    total,
                    STALL_FATAL_SEC,
                )
                play_status_audio(
                    f"{label} enricher stalled at {cur_done} of {total}, checking"
                )
            if idle >= STALL_FATAL_SEC:
                logger.error(
                    "STALL FATAL: no progress for %.0fs at %s/%s — recycling worker pool",
                    idle,
                    cur_done,
                    total,
                )
                play_status_audio(
                    f"{label} enricher recovering from stall at {cur_done} of {total}"
                )
                return

    indexed = list(enumerate(pending, 1))
    # File log keeps full history; console clears every refresh_every lines
    log_dir = db_path.parent.parent / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / f"enrich_{label.lower()}_{os.getpid()}.log"
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(fh)
        logger.info(
            "Detailed log -> %s (console clear every %s lines, speak every %s lines)",
            log_file,
            refresh_every or "off",
            AUDIO_EVERY,
        )
    except Exception:
        pass

    logger.info(
        "Launching workers=%s | html_cap=%s | company_budget=%ss | "
        "stall_warn=%ss stall_recycle=%ss",
        workers,
        MAX_HTML_BYTES,
        COMPANY_BUDGET_SEC,
        STALL_WARN_SEC,
        STALL_FATAL_SEC,
    )

    def _wait_for_search_engine() -> None:
        """All engines paused: hold the queue (instead of skipping every company)."""
        nonlocal last_progress_at
        wait_s = multi_search.seconds_until_available()
        if wait_s <= 0:
            return
        logger.info(
            "All search engines paused — waiting %.0f min before the next company (%s)",
            wait_s / 60,
            ", ".join(f"{e} {s / 60:.0f}m" for e, s in multi_search.engine_status().items()),
        )
        while wait_s > 0:
            time.sleep(min(wait_s, 10.0))
            with done_lock:
                last_progress_at = time.monotonic()  # waiting on purpose, not stalled
            wait_s = multi_search.seconds_until_available()

    wd = threading.Thread(target=watchdog, name=f"{label}-stall-watchdog", daemon=True)
    wd.start()

    remaining = deque(indexed)
    try:
        while remaining:
            with done_lock:
                last_progress_at = time.monotonic()
            abandoned_stall = False
            pool = ThreadPoolExecutor(max_workers=workers)
            in_flight: dict = {}
            try:

                def _fill() -> None:
                    while remaining and len(in_flight) < workers:
                        if use_search:
                            _wait_for_search_engine()
                        item = remaining.popleft()
                        fut = pool.submit(one, item)
                        in_flight[fut] = item

                _fill()
                while in_flight:
                    done_futs, _ = wait(
                        set(in_flight.keys()),
                        timeout=15.0,
                        return_when=FIRST_COMPLETED,
                    )
                    for fut in done_futs:
                        in_flight.pop(fut, None)
                        try:
                            fut.result()
                        except Exception as e:
                            logger.error("  FUTURE FAILED: %s", e)
                    _fill()
                    with done_lock:
                        idle = time.monotonic() - last_progress_at
                    if in_flight and idle >= STALL_FATAL_SEC:
                        stuck_n = len(in_flight)
                        logger.error(
                            "Recycling pool: abandoning %s in-flight companies; "
                            "%s still queued for this run",
                            stuck_n,
                            len(remaining),
                        )
                        for fut in list(in_flight.keys()):
                            fut.cancel()
                        in_flight.clear()
                        abandoned_stall = True
                        try:
                            pool.shutdown(wait=False, cancel_futures=True)
                        except TypeError:
                            pool.shutdown(wait=False)
                        pool = None
                        break
            finally:
                if pool is not None:
                    pool.shutdown(wait=True)

            if abandoned_stall and remaining:
                logger.info(
                    "Resuming after stall recycle with %s companies still queued",
                    len(remaining),
                )
                play_status_audio(
                    f"{label} enricher resumed, {len(remaining)} still pending"
                )
                continue
            if abandoned_stall and not remaining:
                logger.error(
                    "Stall with empty queue at %s/%s — restart launcher to resume DB gaps",
                    done,
                    total,
                )
                break
    finally:
        stop_watchdog.set()
        stop_prevent_sleep(caffeinate_proc)

    logger.info("Finished: %s/%s processed with %s workers", done, total, workers)
    if wd_by_id or wd_by_name:
        logger.info(
            "Wikidata websites used: %s by registry ID, %s by name",
            wd_hits["id"],
            wd_hits["name"],
        )
    # Re-count true remaining gaps (post-sentinel) so the finish message is honest
    try:
        conn = sqlite3.connect(str(db_path), timeout=60.0)
        left = conn.execute(
            f"SELECT COUNT(*) FROM {table} WHERE {PENDING_WHERE}"
        ).fetchone()[0]
        conn.close()
        if left == 0:
            logger.info("Queue empty — all %s website/email gaps resolved.", label)
            play_status_audio(f"{label} enricher finished, nothing pending")
        else:
            logger.info(
                "Still %s pending after this pass (will need another run or were abandoned).",
                left,
            )
            play_status_audio(
                f"{label} enricher finished this pass, {left} still pending"
            )
    except Exception:
        play_status_audio(f"{label} enricher finished, {done} companies")


def parse_args(default_workers: int = DEFAULT_WORKERS) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Parallel GovData website/email enricher")
    parser.add_argument(
        "--workers",
        type=int,
        default=default_workers,
        help=f"Parallel workers (default {default_workers})",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        help="Max employers this run (default 0 = all pending; no batch cap)",
    )
    parser.add_argument(
        "--terminal-refresh",
        type=int,
        default=DEFAULT_TERMINAL_REFRESH,
        help=(
            "Clear Terminal after N console lines "
            f"(default {DEFAULT_TERMINAL_REFRESH}; 0=never)"
        ),
    )
    parser.add_argument(
        "--no-search",
        action="store_true",
        help="Skip web search (Seznam/Brave/Mojeek); use Wikidata + domain guess only",
    )
    parser.add_argument(
        "--wikidata-reseed",
        action="store_true",
        help="Re-queue rows without email using their Wikidata website (needs wikidata_* config)",
    )
    parser.add_argument(
        "--retry-not-found",
        action="store_true",
        help="Re-queue rows earlier marked website NOT_FOUND so web search tries them again",
    )
    return parser.parse_args()


def main_for_country(config: dict[str, Any]) -> None:
    """Entry used by thin country wrappers."""
    args = parse_args(int(config.get("workers", DEFAULT_WORKERS)))
    run_enrichment(
        db_path=Path(config["db_path"]),
        table=config["table"],
        name_col=config["name_col"],
        city_col=config.get("city_col"),
        country_tlds=list(config["country_tlds"]),
        search_hint=config.get("search_hint", ""),
        email_source=config.get("email_source", "govdata_scraper"),
        label=config.get("label", config["table"]),
        workers=args.workers,
        limit=args.limit,
        terminal_refresh=args.terminal_refresh,
        wikidata_id_col=config.get("wikidata_id_col"),
        wikidata_id_prop=config.get("wikidata_id_prop"),
        wikidata_country=config.get("wikidata_country"),
        use_search=not args.no_search and config.get("use_search", True),
        wikidata_reseed=args.wikidata_reseed,
        wikidata_id_same_country=bool(config.get("wikidata_id_same_country", False)),
        retry_not_found=args.retry_not_found,
    )
