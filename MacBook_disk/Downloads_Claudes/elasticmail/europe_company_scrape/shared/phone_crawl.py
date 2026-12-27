"""Crawl a company website for Indian phone numbers (homepage + contact/about).

Uses CollegePhoneNumbers/phone_extract.py for mobile / landline / toll_free labels.
No search engine — only the company's own site.
"""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse, urlunparse

import requests
from bs4 import BeautifulSoup

_PHONE_DIR = Path("/Users/sandeepjain/Downloads/Claudes/CollegePhoneNumbers")
if str(_PHONE_DIR) not in sys.path:
    sys.path.insert(0, str(_PHONE_DIR))
from phone_extract import extract_phones  # noqa: E402

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
_TYPE_ORDER = {"landline": 0, "mobile": 1, "toll_free": 2}
_CONTACT_PATHS = (
    "/contact", "/contact-us", "/contactus", "/contact-us.html",
    "/contact.html", "/contact.php", "/get-in-touch", "/reach-us",
)


def _normalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    if not url.startswith("http"):
        url = "https://" + url
    return url


def _other_scheme(url: str) -> str:
    parsed = urlparse(url)
    return urlunparse(parsed._replace(scheme="https" if parsed.scheme == "http" else "http"))


def _same_host(a: str, b: str) -> bool:
    try:
        ha = urlparse(a).netloc.lower().removeprefix("www.")
        hb = urlparse(b).netloc.lower().removeprefix("www.")
        return bool(ha) and ha == hb
    except Exception:
        return False


def _fetch(url: str, *, timeout: float) -> tuple[str | None, int | None, str | None]:
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            allow_redirects=True,
        )
        ctype = (resp.headers.get("content-type") or "").lower()
        if ctype and "html" not in ctype and "text/" not in ctype:
            return None, resp.status_code, str(resp.url)
        text = resp.text or ""
        if len(text) > 400_000:
            text = text[:400_000]
        return text, resp.status_code, str(resp.url)
    except Exception as exc:
        return None, None, f"{type(exc).__name__}: {exc}"


def _contact_pages(html: str, base_url: str) -> list[str]:
    out: list[str] = []
    try:
        soup = BeautifulSoup(html, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            low = href.lower()
            if any(k in low for k in ("contact", "about", "reach-us", "get-in-touch", "support")):
                full = urljoin(base_url, href)
                if full.startswith("http") and _same_host(base_url, full):
                    out.append(full)
    except Exception:
        pass
    if not any("contact" in u.lower() for u in out):
        root = urlunparse(urlparse(base_url)._replace(path="/", params="", query="", fragment=""))
        out.extend(urljoin(root, p.lstrip("/")) for p in _CONTACT_PATHS)
    # unique, homepage last-skip later
    return list(dict.fromkeys(out))


def crawl_site_for_phones(
    start_url: str,
    *,
    max_pages: int = 4,
    max_phones: int = 10,
    timeout: float = 12.0,
) -> tuple[list[dict], int, str | None]:
    """Return (phone records, pages_fetched, error_or_None).

    Each record: phone, display, type, whatsapp, source, source_url, context.
    """
    start_url = _normalize_url(start_url)
    if not start_url:
        return [], 0, "no_website"

    html, code, final = _fetch(start_url, timeout=timeout)
    if html is None or (code or 0) >= 400:
        html, code, final = _fetch(_other_scheme(start_url), timeout=timeout)
    if html is None or (code or 0) >= 400:
        return [], 0, (final if code is None else f"HTTP {code} {final}")

    base = final or start_url
    phones: dict[str, dict] = {}

    def add_page(page_html: str, page_url: str) -> None:
        for rec in extract_phones(page_html):
            key = rec["phone"]
            old = phones.get(key)
            if old is None:
                phones[key] = {**rec, "source_url": page_url}
            elif rec.get("whatsapp") and not old.get("whatsapp"):
                old.update(whatsapp=1, type="mobile")

    add_page(html, base)
    pages, misses = 1, 0
    for page_url in _contact_pages(html, base):
        if pages >= max_pages or misses >= 3:
            break
        if page_url.rstrip("/") == base.rstrip("/"):
            continue
        if not _same_host(base, page_url):
            continue
        page_html, page_code, page_final = _fetch(page_url, timeout=timeout)
        if page_html is None or (page_code or 0) >= 400:
            misses += 1
            continue
        pages += 1
        add_page(page_html, page_final or page_url)

    keep = sorted(
        phones.values(),
        key=lambda p: (_TYPE_ORDER.get(p.get("type") or "", 9), p.get("source") != "tel_link"),
    )[: max(1, int(max_phones))]
    return keep, pages, None
