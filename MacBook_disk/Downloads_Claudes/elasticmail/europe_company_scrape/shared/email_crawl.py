"""Crawl a company website for contact emails (homepage + contact/about)."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

EMAIL_REGEX = re.compile(
    r"[a-zA-Z0-9._%+-]{1,64}@[a-zA-Z0-9.-]{1,255}\.[a-zA-Z]{2,10}"
)
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

# Optional CRM email intelligence if present
_CRM_ROOT = Path("/Users/sandeepjain/Downloads/Claudes/CRM")
if str(_CRM_ROOT) not in sys.path:
    sys.path.append(str(_CRM_ROOT))
try:
    from email_intelligence import is_valid_real_email  # type: ignore
except Exception:
    def is_valid_real_email(email: str) -> bool:  # type: ignore
        if not email or "@" not in email:
            return False
        e = email.lower()
        if e.endswith((".png", ".jpg", ".jpeg", ".gif", ".css", ".js", ".svg")):
            return False
        if any(x in e for x in ("example.com", "sentry", "wixpress", "noreply")):
            return False
        return True


def _deobfuscate(text: str) -> str:
    text = re.sub(r"\s*\[\s*at\s*\]\s*", "@", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*\(\s*at\s*\)\s*", "@", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*\[\s*dot\s*\]\s*", ".", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*\(\s*dot\s*\)\s*", ".", text, flags=re.IGNORECASE)
    return text


def extract_emails_from_html(html: str) -> set[str]:
    text = _deobfuscate(html)
    found = set()
    for email in EMAIL_REGEX.findall(text):
        if is_valid_real_email(email):
            found.add(email.lower())
    return found


def crawl_site_for_emails(
    start_url: str,
    *,
    max_pages: int = 3,
    timeout: float = 12.0,
) -> set[str]:
    if not start_url.startswith("http"):
        start_url = "https://" + start_url
    headers = {"User-Agent": USER_AGENT}
    emails: set[str] = set()
    visited: set[str] = set()
    to_visit = [start_url]
    pages = 0

    while to_visit and pages < max_pages:
        url = to_visit.pop(0)
        if url in visited:
            continue
        visited.add(url)
        pages += 1
        try:
            resp = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
            if resp.status_code >= 400 or not resp.text:
                continue
            html = resp.text[:500_000]
            emails |= extract_emails_from_html(html)
            if pages == 1:
                soup = BeautifulSoup(html, "html.parser")
                for a in soup.find_all("a", href=True):
                    href = a["href"]
                    low = href.lower()
                    if any(k in low for k in ("contact", "about", "impressum", "kontakt")):
                        full = urljoin(start_url, href)
                        if full.startswith("http") and full not in visited:
                            to_visit.append(full)
        except Exception:
            continue

    return emails


# Links on list pages that are never companies (sharing, forms, media, public bodies)
_NON_COMPANY_HOSTS = (
    "whatsapp.com", "wa.link", "wa.me", "t.me", "telegram.", "spotify.com", "twitch.tv",
    "tumblr.com", "forms.gle", "jotform.com", "typeform.com", "eventbrite.", "meetup.com",
    "teams.live.com", "zoom.us", "calendly.com", "cookiedatabase.org", "addtoany.com",
    "sharethis.com", "mailchimp.com", "list-manage.com", "wordpress.org", "wordpress.com",
    "gravatar.com", "vimeo.com", "soundcloud.com", "flickr.com", "issuu.com", "slideshare.net",
    "clutch.co", "goodfirms.co", "builtin.com", "f6s.com", "tracxn.com", "dealroom.co",
    "pitchbook.com", "cbinsights.com", "techcrunch.com", "europa.eu", "oecd.org", "unesco.org",
    "un.org", "worldbank.org", "coursera.org", "udemy.com", "spotify.link", "bit.ly", "goo.gl",
    "tinyurl.com", "linktr.ee", "w3.org", "schema.org", "cloudflare.com", "googleapis.com",
    "gstatic.com", "doubleclick.net", "hubspot.com", "substack.com", "podcasts.apple.com",
    "statcounter.com", "zohopublic.", "forms.monday.com", "b2clogin.com", "forms.office.com",
    "revenue.ie", "cro.ie", "centralbank.ie", "seai.ie", "eircode.ie", "marine.ie",
    "citizensinformation.ie", "enterprise-ireland.com", "localenterprise.ie", "investni.com",
    "scottish-enterprise.com", "investeurope.eu", "lawsociety.ie", "dentalcouncil.ie",
    # search portals (profiles behind search / rate limits), never a company site
    "wellfound.com", "angel.co", "crunchbase.com", "linkedin.com", "owler.com",
    "zoominfo.com", "apollo.io", "glassdoor.", "indeed.", "g2.com", "capterra.",
    "seedtable.com", "vcbacked.co", "semrush.com", "similarweb.com", "producthunt.com",
    # file / CDN hosts linked from list pages
    "website-files.com", "cloudfront.net", "amazonaws.com", "azureedge.net",
    "wixstatic.com", "squarespace-cdn.com", "googleusercontent.com",
)

# Short repeated headings on a list article ("&Open", "3. Assiduous") = company names
_NAME_NUMBER_RE = re.compile(r"^\s*#?\d{1,3}\s*[.):\-–]?\s+")
_NON_COMPANY_SUFFIXES = (".gov", ".edu", ".int", ".gov.ie", ".gov.uk", ".ac.uk", ".mil",
                         ".gov.scot", ".gov.wales")


def _is_non_company_host(host: str) -> bool:
    host = host.lower()
    return any(s in host for s in _NON_COMPANY_HOSTS) or host.endswith(_NON_COMPANY_SUFFIXES)


def _listed_names(soup: BeautifulSoup, min_items: int = 8) -> list[str]:
    """Company names written as repeated short headings / bold items (no links)."""
    best: list[str] = []
    for tag in ("h2", "h3", "h4", "strong"):
        items = []
        for el in soup.find_all(tag):
            t = _NAME_NUMBER_RE.sub("", el.get_text(" ", strip=True)).strip(" :-–—|")
            if 2 <= len(t) <= 40 and len(t.split()) <= 5:
                items.append(t)
        if len(items) >= min_items and len(items) > len(best):
            best = items
    return list(dict.fromkeys(best))


def _site_key(host: str) -> str:
    """Registrable part of a host: www.blog.example.co.uk -> example.co.uk"""
    parts = host.lower().split(":")[0].split(".")
    keep = 3 if len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net", "ac", "gov"} and len(parts[-1]) == 2 else 2
    return ".".join(parts[-keep:])


# Web addresses printed as plain text in lists ("www.acme.ie", "acme.com")
_TEXT_DOMAIN_RE = re.compile(
    r"(?<![@\w.-])(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+(?:ie|com|io|co|ai|app|tech|school|eu|net|org|co\.uk))(?![\w-])",
    re.IGNORECASE,
)


def _pdf_text_and_links(data: bytes) -> tuple[str, list[tuple[str, str]]]:
    """Text + link URIs of a PDF list (exhibitor / member / cohort PDFs)."""
    try:
        import pymupdf  # optional: only needed for PDF lists
    except Exception:
        return "", []
    text_parts, links = [], []
    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            for page in doc:
                text_parts.append(page.get_text())
                for ln in page.get_links():
                    if ln.get("uri"):
                        links.append((ln["uri"], ""))
    except Exception:
        return "", []
    return "\n".join(text_parts), links


def extract_company_links(
    page_url: str,
    *,
    timeout: float = 12.0,
    max_links: int = 150,
    must_mention: list[str] | None = None,
    min_mentions: int = 2,
    names_below: int = 10,
) -> list[dict]:
    """Company sites named on a list / directory page (HTML or PDF)
    -> [{url (homepage), title (anchor text)}].

    Uses outbound links plus web addresses printed as text. One entry per site;
    links back to the list site itself are dropped. With must_mention, pages whose
    text names none of those words at least min_mentions times return [].
    When fewer than names_below sites are found, company names written as list
    headings are added as {url: "", title: name} for the caller to look up.
    """
    names: list[str] = []
    headers = {"User-Agent": USER_AGENT}
    try:
        resp = requests.get(page_url, headers=headers, timeout=timeout, allow_redirects=True)
        if resp.status_code >= 400 or not resp.content:
            return []
    except Exception:
        return []
    own = _site_key(urlparse(resp.url).netloc)
    ctype = (resp.headers.get("Content-Type") or "").lower()
    if "pdf" in ctype or urlparse(resp.url).path.lower().endswith(".pdf"):
        text, hrefs = _pdf_text_and_links(resp.content[:20_000_000])
    else:
        soup = BeautifulSoup(resp.text[:1_500_000], "html.parser")
        # site chrome links (social, partners, sponsors) are not the list itself
        for tag in soup.find_all(["header", "footer", "nav", "aside", "script", "style", "form"]):
            tag.decompose()
        # blog comment sections carry spam links, not listed companies
        for tag in soup.select("#comments, #respond, .comments-area, .comment-list, .commentlist"):
            tag.decompose()
        text = soup.get_text(" ", strip=True)
        hrefs = [(urljoin(resp.url, a["href"]), a.get_text(" ", strip=True))
                 for a in soup.find_all("a", href=True)]
        names = _listed_names(soup)
    if must_mention:
        low = text.lower()
        if sum(low.count(w.lower()) for w in must_mention) < min_mentions:
            return []
    hrefs += [(m.group(0) if "://" in m.group(0) else f"https://{m.group(1)}", "")
              for m in _TEXT_DOMAIN_RE.finditer(text)]

    out: list[dict] = []
    seen: set[str] = set()
    for href, anchor in hrefs:
        p = urlparse(href)
        if p.scheme not in ("http", "https") or not p.netloc:
            continue
        key = _site_key(p.netloc)
        if key == own or key in seen or _is_non_company_host(p.netloc):
            continue
        seen.add(key)
        host = p.netloc.lower().split(":")[0]
        out.append({"url": f"{p.scheme}://{host}/", "title": anchor[:120]})
        if len(out) >= max_links:
            break
    if len(out) < names_below:
        out += [{"url": "", "title": n} for n in names[: max_links - len(out)]]
    return out
