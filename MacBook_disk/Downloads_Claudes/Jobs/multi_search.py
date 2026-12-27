"""Multi-engine web search for international scraping — no Google, Bing or DuckDuckGo.

Rotates Seznam (HTML results page), Brave and Mojeek (ddgs package). Each engine
has its own pacing and a cooldown after it throttles, so one blocked engine never
stops a run and no single engine sees the whole query volume. Yahoo / Startpage /
Ecosia are left out on purpose: they resell Bing or Google results.

Thread-safe: GovData enrichment and the Europe scrape call it from worker pools.

    hits = search("Van Hessen Holding Netherlands", max_results=10)
    site = pick_company_website("Van Hessen Holding B.V.", hits, [".nl", ".com"])
"""

from __future__ import annotations

import html as html_lib
import json
import os
import re
import threading
import time
import unicodedata
import urllib.parse
from pathlib import Path
from typing import Callable, Optional

import requests

# Official Brave Search API (no captcha / throttling): env BRAVE_SEARCH_API_KEY or
# keysai/brave_search_key.json {"api_key": "..."}; engine skipped while no key is set.
BRAVE_KEY_FILE = Path(__file__).resolve().parents[1] / "keysai" / "brave_search_key.json"
BRAVE_API_URL = "https://api.search.brave.com/res/v1/web/search"


def load_brave_api_key() -> str:
    env_key = (os.environ.get("BRAVE_SEARCH_API_KEY") or "").strip()
    if env_key:
        return env_key
    if not BRAVE_KEY_FILE.is_file():
        return ""
    try:
        with open(BRAVE_KEY_FILE, encoding="utf-8-sig") as f:
            key = (json.load(f).get("api_key") or "").strip()
    except Exception:
        return ""
    return "" if not key or "PASTE_YOUR" in key else key


_BRAVE_API_KEY = load_brave_api_key()

DEFAULT_ENGINES = (("brave_api",) if _BRAVE_API_KEY else ()) + ("seznam", "brave", "mojeek")
# Seconds between two requests to the same engine (shared by all threads).
# 3s held for ~2 hours overnight, then Seznam/Brave throttled for the rest of the night.
# Bing / Yandex are opt-in only (engines=...): low-volume list-page searches, slow pacing.
ENGINE_MIN_INTERVAL = {"seznam": 6.0, "brave": 10.0, "mojeek": 10.0, "bing": 15.0,
                       "yandex": 15.0, "brave_api": 1.1}
# First pause after an engine blocks; doubles on each block in a row, up to MAX_COOLDOWN
ENGINE_COOLDOWN = {"seznam": 600.0, "brave": 300.0, "mojeek": 900.0, "bing": 900.0,
                   "yandex": 900.0, "brave_api": 3600.0}
MAX_COOLDOWN = 7200.0
# Brave/Mojeek answer "No results" when throttled; this many empties in a row = blocked
EMPTY_STREAK_BLOCK = 3
# site:instagram.com "<name>" style lookups are often genuinely empty
SITE_EMPTY_STREAK_BLOCK = 12
# search() waits for a cooled-down engine at most this long before SearchBlocked
MAX_WAIT_FOR_ENGINE = 1200.0
REQUEST_TIMEOUT = 15

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

SKIP_DOMAINS = (
    "wikipedia.org", "wikidata.org", "linkedin.com", "facebook.com", "instagram.com",
    "twitter.com", "x.com", "youtube.com", "tiktok.com", "pinterest.com",
    "glassdoor.", "indeed.", "crunchbase.com", "zoominfo.com", "apollo.io",
    "rocketreach.co", "signalhire.com", "dnb.com", "opencorporates.com",
    "bloomberg.com", "reuters.com", "forbes.com", "medium.com", "reddit.com",
    "quora.com", "yelp.", "yellowpages", "tripadvisor.", "booking.com",
    "amazon.", "ebay.", "alza.cz", "heureka.cz", "firmy.cz", "mapy.",
    "seznam.cz", "szn.cz", "sdn.cz", "brave.com", "mojeek.com",
    "google.", "bing.com", "duckduckgo.com", "yahoo.com", "apple.com",
    "microsoft.com", "github.com", "archive.org", "creditsafe.com",
    "northdata.", "companieshouse.gov.uk", "find-and-update.company-information",
)

_SITE_TOKEN_RE = re.compile(r"\s*\bsite:\S+", re.IGNORECASE)
_SEZNAM_RESULT_RE = re.compile(
    r'data-e-a="heading"\s+href="(https?://[^"]+)"[^>]*>(.*?)</a>', re.DOTALL
)


class SearchBlocked(Exception):
    """Every engine is cooling down (throttled / blocked) — requeue, don't mark done."""


class _EngineBlocked(Exception):
    """One engine refused or errored; rotate to the next.
    transient=True: the request never reached the engine (network drop), not a block."""

    def __init__(self, message: str, transient: bool = False):
        super().__init__(message)
        self.transient = transient


# Connection-level failures (Wi-Fi drop, DNS) — retry soon instead of the long block pause
_TRANSIENT_ERROR_RE = re.compile(r"ConnectError|ConnectTimeout|ReadTimeout|TimeoutException|timed out|"
                                 r"DNSError|error resolving DNS|"
                                 r"Name or service not known|nodename nor servname|Network is unreachable",
                                 re.IGNORECASE)
TRANSIENT_COOLDOWN = 60.0


class _EngineState:
    def __init__(self) -> None:
        self.next_ok = 0.0
        self.cooldown_until = 0.0
        self.empty_streak = 0
        self.blocks_in_row = 0


_STATE: dict[str, _EngineState] = {}
_LOCK = threading.Lock()
_ROTATION = [0]


def _state(engine: str) -> _EngineState:
    if engine not in _STATE:
        _STATE[engine] = _EngineState()
    return _STATE[engine]


def _reserve_slot(engine: str) -> Optional[float]:
    """Reserve the engine's next request slot; returns seconds to wait, None if cooling."""
    with _LOCK:
        st = _state(engine)
        now = time.time()
        if now < st.cooldown_until:
            return None
        start = max(now, st.next_ok)
        st.next_ok = start + ENGINE_MIN_INTERVAL.get(engine, 4.0)
        return start - now


def _cool_down(engine: str, transient: bool = False) -> float:
    with _LOCK:
        st = _state(engine)
        if transient:
            st.cooldown_until = time.time() + TRANSIENT_COOLDOWN
            return TRANSIENT_COOLDOWN
        secs = min(ENGINE_COOLDOWN.get(engine, 600.0) * (2 ** st.blocks_in_row), MAX_COOLDOWN)
        st.blocks_in_row += 1
        st.cooldown_until = time.time() + secs
        st.empty_streak = 0
        return secs


def _record_result(engine: str, found: bool, limit: int = EMPTY_STREAK_BLOCK) -> bool:
    """Track empty streaks; returns True when the engine should cool down."""
    with _LOCK:
        st = _state(engine)
        if found:
            st.empty_streak = 0
            st.blocks_in_row = 0
        else:
            st.empty_streak += 1
        return st.empty_streak >= limit


def seconds_until_available(engines: Optional[tuple[str, ...]] = None) -> float:
    """0 if any engine can be queried now, else seconds until the first one returns."""
    now = time.time()
    with _LOCK:
        waits = [
            max(0.0, _STATE[e].cooldown_until - now) if e in _STATE else 0.0
            for e in (engines or DEFAULT_ENGINES)
        ]
    return min(waits) if waits else 0.0


def engine_status() -> dict[str, float]:
    """Seconds of cooldown left per engine (0 = available)."""
    now = time.time()
    with _LOCK:
        return {e: max(0.0, s.cooldown_until - now) for e, s in _STATE.items()}


def _is_skip_url(url: str) -> bool:
    low = (url or "").lower()
    if not low.startswith("http"):
        return True
    host = urllib.parse.urlparse(low).netloc
    return any(s in host for s in SKIP_DOMAINS)


def _title_from_url(url: str) -> str:
    host = urllib.parse.urlparse(url).netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    return host.split(".")[0].replace("-", " ").title() if host else url


def _search_seznam(query: str, max_results: int, region: Optional[str]) -> list[dict]:
    # Seznam ignores site: filters (returns nothing); callers filter by TLD afterwards
    q = _SITE_TOKEN_RE.sub("", query).strip()
    params = {"q": q}
    if max_results > 10:
        # Seznam serves at most 20 per request (= top two result pages); higher counts fall back to 10
        params["count"] = str(min(max_results, 20))
    try:
        resp = requests.get(
            "https://search.seznam.cz/",
            params=params,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise _EngineBlocked(f"seznam: {type(exc).__name__}") from exc
    if resp.status_code != 200:
        raise _EngineBlocked(f"seznam: HTTP {resp.status_code}")
    resp.encoding = "utf-8"
    body = resp.text
    if 'id="contentWrapper"' not in body:
        raise _EngineBlocked("seznam: unexpected page (captcha?)")
    out = []
    for m in _SEZNAM_RESULT_RE.finditer(body):
        url = html_lib.unescape(m.group(1))
        title = re.sub(r"<[^>]+>", "", html_lib.unescape(m.group(2))).strip()
        out.append({"url": url, "title": title})
        if len(out) >= max_results:
            break
    return out


def _search_ddgs(engine: str, query: str, max_results: int, region: Optional[str]) -> list[dict]:
    try:
        from ddgs import DDGS
    except ImportError as exc:
        raise _EngineBlocked(f"{engine}: ddgs package not installed") from exc
    kwargs = {"backend": engine, "max_results": max_results}
    if region:
        kwargs["region"] = region
    try:
        rows = list(DDGS(timeout=REQUEST_TIMEOUT).text(query, **kwargs) or [])
    except Exception as exc:
        if "no results" in str(exc).lower():
            return []
        text = f"{type(exc).__name__}: {exc}"
        raise _EngineBlocked(f"{engine}: {text[:240]}", transient=bool(_TRANSIENT_ERROR_RE.search(text))) from exc
    return [
        {"url": (r.get("href") or "").strip(), "title": (r.get("title") or "").strip(),
         "snippet": (r.get("body") or "").strip()}
        for r in rows
    ]


def _search_brave_api(query: str, max_results: int, region: Optional[str]) -> list[dict]:
    params = {"q": query, "count": str(min(max(max_results, 1), 20))}
    if region:
        cc = region.split("-")[0].upper()
        params["country"] = "GB" if cc == "UK" else cc
    headers = {"Accept": "application/json", "X-Subscription-Token": _BRAVE_API_KEY}
    try:
        resp = requests.get(BRAVE_API_URL, params=params, headers=headers, timeout=REQUEST_TIMEOUT)
        if resp.status_code == 422 and "country" in params:
            # country not supported by the API: search worldwide instead
            params.pop("country")
            resp = requests.get(BRAVE_API_URL, params=params, headers=headers, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as exc:
        raise _EngineBlocked(f"brave_api: {type(exc).__name__}") from exc
    if resp.status_code != 200:
        raise _EngineBlocked(f"brave_api: HTTP {resp.status_code} {resp.text[:80]}")
    rows = ((resp.json() or {}).get("web") or {}).get("results") or []
    return [{"url": (r.get("url") or "").strip(), "title": (r.get("title") or "").strip()}
            for r in rows]


def _run_engine(engine: str, query: str, max_results: int, region: Optional[str]) -> list[dict]:
    if engine == "seznam":
        return _search_seznam(query, max_results, region)
    if engine == "brave_api":
        return _search_brave_api(query, max_results, region)
    return _search_ddgs(engine, query, max_results, region)


def _rotated(names: tuple[str, ...]) -> tuple[str, ...]:
    """Engines in round-robin order so no single engine takes every first query."""
    with _LOCK:
        start = _ROTATION[0] % len(names)
        _ROTATION[0] += 1
    return names[start:] + names[:start]


def search(
    query: str,
    max_results: int = 10,
    *,
    region: Optional[str] = None,
    engines: Optional[tuple[str, ...]] = None,
    log: Optional[Callable[[str], None]] = None,
    max_wait: float = MAX_WAIT_FOR_ENGINE,
    rotate: bool = True,
) -> list[dict]:
    """[{url, title, engine}] from the first engine (round-robin start) with results.

    rotate=False keeps the given engine order (first engine preferred, rest fallback).
    Returns [] when every available engine genuinely finds nothing. Raises
    SearchBlocked when all engines stay in cooldown longer than max_wait seconds.
    """
    _log = log or (lambda *_a, **_k: None)
    names = tuple(e for e in (engines or DEFAULT_ENGINES) if e != "brave_api" or _BRAVE_API_KEY)
    order = _rotated(names) if rotate else names
    site = re.search(r"\bsite:(\S+)", query, re.IGNORECASE)
    site_suffix = site.group(1).lower().lstrip("*").split("/", 1)[0] if site else ""
    # site:instagram.com asks for that domain even though SKIP_DOMAINS drops it elsewhere
    # (TLD filters like site:.dk start with a dot and keep the skip list)
    keep_site_domain = bool(site_suffix) and not site_suffix.startswith(".")
    if site_suffix:
        # Seznam ignores site:, so try engines that honour it first
        order = tuple(e for e in order if e != "seznam") + tuple(e for e in order if e == "seznam")
    waited = 0.0

    while True:
        tried = False
        for engine in order:
            wait_s = _reserve_slot(engine)
            if wait_s is None:
                continue
            tried = True
            if wait_s > 0:
                time.sleep(wait_s)
            try:
                raw = _run_engine(engine, query, max_results, region)
            except _EngineBlocked as exc:
                secs = _cool_down(engine, exc.transient)
                note = " (network error)" if exc.transient else ""
                _log(f"[Search] {exc} — {engine} paused {secs / 60:.0f} min{note}")
                continue
            hits, seen = [], set()
            for h in raw:
                url = h["url"]
                host = urllib.parse.urlparse(url).netloc.lower()
                on_site = bool(site_suffix) and host.endswith(site_suffix)
                if url in seen or (_is_skip_url(url) and not (keep_site_domain and on_site)):
                    continue
                if site_suffix and not on_site:
                    continue
                seen.add(url)
                hits.append({"url": url, "title": h["title"] or _title_from_url(url), "engine": engine,
                             "snippet": h.get("snippet", "")})
            streak_limit = SITE_EMPTY_STREAK_BLOCK if keep_site_domain else EMPTY_STREAK_BLOCK
            if _record_result(engine, bool(raw), streak_limit):
                secs = _cool_down(engine)
                _log(f"[Search] {engine}: {streak_limit} empty in a row — paused {secs / 60:.0f} min")
            if hits:
                _log(f"[Search] {engine} returned {len(hits)} results")
                return hits[:max_results]
        if tried:
            return []
        status = engine_status()
        nap = min(max(5.0, min(status.values() or [60.0])), 120.0)
        if waited + nap > max_wait:
            raise SearchBlocked(f"all engines cooling down: {status}")
        _log(f"[Search] all engines cooling down — waiting {nap:.0f}s")
        time.sleep(nap)
        waited += nap


_LEGAL_FORM_RE = re.compile(
    r"\b(unipessoal|lda|sgps|s\.?a\.?|s\.?a\.?s\.?|sarl|s\.?r\.?l\.?|s\.?p\.?a\.?|s\.?l\.?u?|"
    r"b\.?v\.?|n\.?v\.?|gmbh|mbh|ag|kg|ltd|limited|plc|llp|llc|inc|a/s|aps|asa|as|ab|"
    r"oyj?|sp\.? z o\.?o\.?|s\.?r\.?o\.?|kft|zrt)\b\.?",
    re.IGNORECASE,
)


def company_query(company_name: str, hint: str = "") -> str:
    """Search text for a registry name: brand part only, legal forms removed.

    'Barkyn / Canine Nutrition Unipessoal Lda' -> 'Barkyn';
    'AAK FUSION LTD T/A NISA LOCAL' -> 'AAK FUSION'. hint (country) is appended
    unless the name already contains it.
    """
    name = re.split(r"\s+/\s+|\bt/a\b|\btrading as\b", company_name, flags=re.IGNORECASE)[0]
    name = _LEGAL_FORM_RE.sub(" ", name)
    name = re.sub(r"[\s,.\-]+", " ", name).strip() or company_name.strip()
    if hint and hint.lower() not in name.lower():
        name = f"{name} {hint}"
    return name


def find_company_website(
    company_name: str,
    query: str,
    country_tlds: Optional[list[str]] = None,
    *,
    max_wait: float = MAX_WAIT_FOR_ENGINE,
    log: Optional[Callable[[str], None]] = None,
) -> Optional[str]:
    """Ask engines one at a time until one returns a hit matching the company name.

    None = no engine found a matching site. Raises SearchBlocked when every
    engine stays paused longer than max_wait seconds.
    """
    waited = 0.0
    while True:
        attempted = False
        for engine in _rotated(DEFAULT_ENGINES):
            try:
                hits = search(query, engines=(engine,), max_wait=0, log=log)
            except SearchBlocked:
                continue
            attempted = True
            site = pick_company_website(company_name, hits, country_tlds)
            if site:
                return site
        if attempted:
            return None
        status = engine_status()
        nap = min(max(5.0, min(status.values() or [60.0])), 120.0)
        if waited + nap > max_wait:
            raise SearchBlocked(f"all engines cooling down: {status}")
        time.sleep(nap)
        waited += nap


_NAME_STOP = {
    "ltd", "limited", "plc", "llp", "llc", "inc", "corp", "gmbh", "mbh", "ag", "kg",
    "bv", "nv", "sa", "sas", "sarl", "srl", "spa", "sl", "slu", "as", "asa", "ab",
    "oy", "oyj", "aps", "sro", "spzoo", "zoo", "kft", "zrt", "lda", "unipessoal",
    "sgps", "holding", "holdings",
    "group", "company", "the", "and", "for", "van", "von", "der", "den", "het",
    "les", "del", "des", "uk", "international", "europe", "european", "services",
    "solutions", "trading",
}
_LABEL_PREFIXES = {
    "the", "van", "von", "de", "der", "den", "het", "le", "la", "les", "el", "il",
    "my", "get", "go", "try", "team", "we", "ask",
}
_TRANSLIT = str.maketrans({"ø": "o", "æ": "ae", "å": "a", "ß": "ss", "ł": "l", "đ": "d"})


def _ascii(text: str) -> str:
    text = (text or "").lower().translate(_TRANSLIT)
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def _name_tokens(name: str) -> list[str]:
    name = re.split(r"\bt/a\b|\btrading as\b", _ascii(name))[0]
    return [w for w in re.findall(r"[a-z0-9]+", name) if len(w) >= 3 and w not in _NAME_STOP]


def _site_label(url: str) -> str:
    """'https://www.technopolis-group.com/x' -> 'technopolisgroup'; 'x.co.uk' -> 'x'."""
    host = urllib.parse.urlparse(url).netloc.lower().split(":")[0]
    host = host[4:] if host.startswith("www.") else host
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net", "ac", "gov", "or"}:
        parts = parts[:-2]
    elif len(parts) >= 2:
        parts = parts[:-1]
    return re.sub(r"[^a-z0-9]", "", parts[-1] if parts else "")


def is_company_site(company_name: str, url: str) -> bool:
    """Domain must carry the company's first distinctive word, or be its name/initials.
    'Codedlines / SWORD Health' matches either brand."""
    return any(
        _label_matches(part, _site_label(url))
        for part in re.split(r"\s+/\s+", company_name)
    )


def _label_matches(company_name: str, label: str) -> bool:
    tokens = _name_tokens(company_name)
    if not tokens or len(label) < 3:
        return False
    joined = "".join(tokens)
    initials = "".join(t[0] for t in tokens)
    # 3-letter words (DNA, AAK) match inside unrelated domains; require the whole label.
    # Longer words must start the label (or follow van/the/...): 'remote' is not madeiraremote.
    idx = label.find(tokens[0])
    if len(tokens[0]) >= 4:
        first_ok = idx == 0 or (idx > 0 and label[:idx] in _LABEL_PREFIXES)
    else:
        first_ok = label in (tokens[0], joined)
    return (
        first_ok
        or (len(label) >= 4 and joined.startswith(label))
        or (len(tokens) >= 3 and label == initials)
    )


# Country-code TLDs commonly used as generic brand domains
_GENERIC_CC = {"eu", "io", "co", "ai", "me", "tv", "cc"}


def _foreign_cc_tld(url: str, country_tlds: list[str]) -> bool:
    """True for another country's ccTLD, e.g. clara.in for a UK company."""
    last = urllib.parse.urlparse(url).netloc.lower().split(":")[0].rsplit(".", 1)[-1]
    home = {t.lower().rsplit(".", 1)[-1] for t in country_tlds}
    return len(last) == 2 and last not in home and last not in _GENERIC_CC


def _homepage(url: str) -> str:
    """Registrable-domain homepage: support.sentinelone.com/x -> https://sentinelone.com/."""
    p = urllib.parse.urlparse(url)
    host = p.netloc.lower().split(":")[0]
    parts = host.split(".")
    keep = 3 if len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net", "ac", "gov", "or"} and len(parts[-1]) == 2 else 2
    if parts[0] == "www" or len(parts) <= keep:
        return f"{p.scheme}://{host}/"
    return f"{p.scheme}://{'.'.join(parts[-keep:])}/"


def pick_company_website(
    company_name: str,
    hits: list[dict],
    country_tlds: Optional[list[str]] = None,
) -> Optional[str]:
    """Homepage of the first search hit whose domain matches the company name
    (country TLD preferred; other countries' ccTLDs rejected when country_tlds given)."""
    matches = []
    for h in hits:
        if is_company_site(company_name, h["url"]):
            home = _homepage(h["url"])
            if home not in matches:
                matches.append(home)
    if country_tlds:
        matches = [u for u in matches if not _foreign_cc_tld(u, country_tlds)]
    if not matches:
        return None
    tlds = tuple(t.lower() for t in (country_tlds or []))
    for url in matches:
        host = urllib.parse.urlparse(url).netloc.lower()
        if tlds and host.endswith(tlds):
            return url
    return matches[0]
