"""DuckDuckGo search: prefer ddgs package; HTML fallback with pagination."""

from __future__ import annotations

import random
import re
import time
import urllib.parse
from typing import Callable

import requests

SKIP_DOMAINS = (
    "duckduckgo.com",
    "wikipedia.org",
    "linkedin.com",
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "pinterest.com",
    "glassdoor.",
    "crunchbase.com",
    "zoominfo.com",
    "apollo.io",
    "yelp.com",
    "yellowpages",
    "bloomberg.com",
    "reuters.com",
    "forbes.com",
    "medium.com",
    "reddit.com",
    "quora.com",
    "tripadvisor.",
    "booking.com",
    "airbnb.",
    "amazon.",
    "ebay.",
    "allegro.pl",
    "olx.",
    "pracuj.pl",
    "indeed.",
    "google.com",
    "maps.google",
    "play.google",
    "apple.com",
    "microsoft.com",
    "github.com",
    "archive.org",
)

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def _is_skip_url(url: str) -> bool:
    low = (url or "").lower()
    if not low.startswith("http"):
        return True
    return any(s in low for s in SKIP_DOMAINS)


def _title_from_url(url: str) -> str:
    try:
        host = urllib.parse.urlparse(url).netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        return host.split(".")[0].replace("-", " ").title() if host else url
    except Exception:
        return url


class SearchBlocked(Exception):
    """Search engine errored/timed out (not a genuine empty result)."""


def search_ddgs(
    query: str,
    max_results: int,
    *,
    backend: str = "auto",
    region: str | None = None,
    raise_errors: bool = False,
) -> list[dict]:
    """Use ddgs if installed (same as CRM naukri_website_resolver).

    backend="auto" lets ddgs silently switch to other engines when DuckDuckGo
    fails; those ignore city/country. backend="duckduckgo" avoids that.
    raise_errors=True raises SearchBlocked on errors instead of returning [].
    """
    try:
        from ddgs import DDGS
    except ImportError:
        try:
            from duckduckgo_search import DDGS  # older package name
        except ImportError:
            return []

    kwargs = {"max_results": max_results}
    if backend and backend != "auto":
        kwargs["backend"] = backend
    if region:
        kwargs["region"] = region

    out: list[dict] = []
    try:
        with DDGS() as ddgs:
            for r in ddgs.text(query, **kwargs) or []:
                href = (r.get("href") or r.get("link") or "").strip()
                title = (r.get("title") or "").strip()
                if href and not _is_skip_url(href):
                    out.append({"url": href, "title": title or _title_from_url(href)})
    except Exception as exc:
        if "no results" in str(exc).lower():
            return []
        if raise_errors:
            raise SearchBlocked(f"{type(exc).__name__}: {exc}") from exc
        return []
    return out


def _parse_html_results(html: str) -> list[dict]:
    out: list[dict] = []
    seen = set()
    # uddg redirect links
    for m in re.finditer(r'uddg=([^&"\']+)', html):
        url = urllib.parse.unquote(m.group(1))
        if url in seen or _is_skip_url(url):
            continue
        seen.add(url)
        out.append({"url": url, "title": _title_from_url(url)})
    # result__a / result-link
    for m in re.finditer(
        r'(?i)(?:class="result__a"|class="result-link")[^>]*href="(https?://[^"]+)"[^>]*>(.*?)</a>',
        html,
        flags=re.DOTALL,
    ):
        url = m.group(1)
        title = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        if url in seen or _is_skip_url(url):
            continue
        seen.add(url)
        out.append({"url": url, "title": title or _title_from_url(url)})
    # lite result-url text
    for m in re.finditer(r'(?i)class="result-url"[^>]*>([^<]+)<', html):
        text = m.group(1).strip()
        if not text:
            continue
        url = text if text.startswith("http") else f"https://{text}"
        if url in seen or _is_skip_url(url):
            continue
        seen.add(url)
        out.append({"url": url, "title": _title_from_url(url)})
    return out


def search_html_paginated(
    query: str,
    max_pages: int,
    results_per_page: int,
    pause_bounds: tuple[float, float],
) -> list[dict]:
    """DuckDuckGo HTML/Lite paginated search (no Playwright)."""
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"})
    collected: list[dict] = []
    seen = set()

    for page in range(max_pages):
        offset = page * results_per_page
        data = {"q": query}
        if page > 0:
            data["s"] = str(offset)
            data["dc"] = str(offset)
            data["v"] = "l"
            data["api"] = "/d.js"
            data["o"] = "json"

        html = ""
        for url in (
            "https://html.duckduckgo.com/html/",
            "https://lite.duckduckgo.com/lite/",
        ):
            try:
                resp = session.post(url, data=data, timeout=25)
                if resp.status_code < 400 and len(resp.text) > 2000:
                    # Skip bot-challenge shells
                    if "anomaly" in resp.text.lower() and "challenge" in resp.text.lower():
                        continue
                    html = resp.text
                    break
            except Exception:
                continue

        if not html:
            break

        page_hits = _parse_html_results(html)
        new = 0
        for hit in page_hits:
            u = hit["url"]
            if u in seen:
                continue
            seen.add(u)
            collected.append(hit)
            new += 1
            if len(collected) >= max_pages * results_per_page:
                return collected

        if new == 0 and page > 0:
            break

        lo, hi = pause_bounds
        time.sleep(random.uniform(lo, hi))

    return collected


def search_companies(
    query: str,
    *,
    max_pages: int = 5,
    results_per_page: int = 10,
    pause_between_pages: tuple[float, float] = (1.5, 3.0),
    log: Callable[[str], None] | None = None,
    retry_pause: tuple[float, float] = (8.0, 15.0),
    html_fallback: bool = False,
    backend: str = "auto",
    region: str | None = None,
    strict: bool = False,
    fallback_backend: str | None = "auto",
) -> list[dict]:
    """
    Return up to max_pages * results_per_page company-like results:
    [{url, title}, ...]

    Empty ddgs results are usually throttling, so retry ddgs once after a short
    pause. If still empty and fallback_backend differs from backend, try that
    once (site:.tld queries stay local via filter_local_tld in the engine).

    The HTML endpoint returned 0 results on 25,691 of 25,691 attempts, so it
    is off unless html_fallback=True.

    strict=True: raise SearchBlocked when both attempts error, so the caller
    can requeue the query instead of marking it done with 0 results.
    """
    _log = log or (lambda *_a, **_k: None)
    target = max(1, int(max_pages) * int(results_per_page))
    opts = {"backend": backend, "region": region, "raise_errors": strict}

    try:
        hits = search_ddgs(query, max_results=target, **opts)
    except SearchBlocked as exc:
        hits = []
        first_error = exc
    else:
        first_error = None
    if hits:
        _log(f"[DDG] ddgs package returned {len(hits)} results")
        return hits[:target]

    lo, hi = retry_pause
    wait_s = random.uniform(lo, hi)
    _log(f"[DDG] ddgs empty — retrying once in {wait_s:.0f}s")
    time.sleep(wait_s)
    try:
        hits = search_ddgs(query, max_results=target, **opts)
    except SearchBlocked:
        if first_error is not None and not fallback_backend:
            raise
        hits = []
    if hits:
        _log(f"[DDG] ddgs retry returned {len(hits)} results")
        return hits[:target]

    fb = (fallback_backend or "").strip()
    if fb and fb != (backend or "").strip():
        _log(f"[DDG] primary empty — trying fallback backend={fb}")
        try:
            hits = search_ddgs(
                query,
                max_results=target,
                backend=fb,
                region=region,
                raise_errors=strict,
            )
        except SearchBlocked as exc:
            if first_error is not None:
                raise first_error from exc
            raise
        if hits:
            _log(f"[DDG] fallback {fb} returned {len(hits)} results")
            return hits[:target]

    if not html_fallback:
        _log("[DDG] all search attempts empty — skipping HTML fallback")
        return []

    _log("[DDG] ddgs unavailable/empty — trying HTML pagination")
    hits = search_html_paginated(
        query, max_pages, results_per_page, pause_between_pages
    )
    _log(f"[DDG] HTML returned {len(hits)} results")
    return hits[:target]
