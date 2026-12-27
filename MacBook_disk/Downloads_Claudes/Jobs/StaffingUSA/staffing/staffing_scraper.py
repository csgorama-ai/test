"""Browser-based discovery of US staffing companies and email extraction."""

from __future__ import annotations

import asyncio
import base64
import logging
import re
from typing import Iterable
from urllib.parse import quote_plus, urlparse

from playwright.async_api import Page, async_playwright

from .browser_utils import dismiss_page_obstructions, launch_context, scrape_complete_beep
from .staffing_db import StaffingDB, clean_domain, SCRAPE_SOURCE_GOOGLE
from .staffing_sender import get_ensure_industry_settings, load_sender_config
from .pipeline_notify import notify_stage
from .industries import (
    default_industry_id,
    default_region,
    google_scrape_industry_ids,
    queries_per_industry,
    seed_queries_for,
)
from .nvidia_llm import classify_website_with_nvidia, generate_queries_for_all_industries, generate_search_queries

logger = logging.getLogger("staffing_scraper")

SITE_HARD_LIMIT_SEC = 180
GOTO_TIMEOUT_MS = 60_000
STEP_LOAD_TIMEOUT_MS = 20_000
PAGE_DEFAULT_TIMEOUT_MS = 45_000
SEARCH_RESULT_LIMIT = 12

EMAIL_RE = re.compile(
    r"[a-zA-Z0-9][a-zA-Z0-9._%+\-]*@[a-zA-Z0-9][a-zA-Z0-9.\-]*\.[a-zA-Z]{2,}"
)

SKIP_DOMAINS = {
    "google.com",
    "google.co.in",
    "google.de",
    "google.co.uk",
    "google.se",
    "google.nl",
    "google.at",
    "google.pl",
    "bing.com",
    "youtube.com",
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "linkedin.com",
    "wikipedia.org",
    "yelp.com",
    "justdial.com",
    "indiamart.com",
    "sulekha.com",
    "quora.com",
    "reddit.com",
    "netflix.com",
    "imdb.com",
    "rottentomatoes.com",
    "metacritic.com",
    "boxofficemojo.com",
    "themoviedb.org",
    "fandango.com",
    "hulu.com",
    "disney.com",
    "primevideo.com",
    "apple.com",
    "appletv.com",
    "spotify.com",
    "tvguide.com",
    "rogerebert.com",
    "vulture.com",
    "variety.com",
    "hollywoodreporter.com",
    "merriam-webster.com",
    "britannica.com",
    "cambridge.org",
    "thefreedictionary.com",
    "dictionary.com",
    "wiktionary.org",
    "collinsdictionary.com",
    "vocabulary.com",
    "yourdictionary.com",
    "urbandictionary.com",
    "wordnik.com",
    "thesaurus.com",
    "dict.cc",
    "linguee.com",
    "bab.la",
    "duden.de",
    "allrecipes.com",
    "foodnetwork.com",
    "tasty.co",
    "food.com",
    "epicurious.com",
    "delish.com",
    "simplyrecipes.com",
    "bonappetit.com",
    "bbcgoodfood.com",
    "tasteofhome.com",
    "thespruceeats.com",
    "seriouseats.com",
    "yummly.com",
    "food52.com",
    "glassdoor.com",
    "indeed.com",
    "ziprecruiter.com",
    "monster.com",
    "careerbuilder.com",
    "g2.com",
    "trustpilot.com",
    "clutch.co",
    "crunchbase.com",
    "bloomberg.com",
    "pitchbook.com",
    "dnb.com",
    "github.com",
    "gitlab.com",
    "stackoverflow.com",
    "medium.com",
    "expedia.com",
    "united.com",
    "kayak.com",
    "manutd.com",
    "mileageplus.com",
    "booking.com",
    "tripadvisor.com",
    "skyscanner.com",
    "cheapoair.com",
}

NOISE_LOCAL_PARTS = frozenset({
    "noreply", "no-reply", "donotreply", "do-not-reply", "mailer-daemon", "postmaster",
    "webmaster", "hostmaster", "abuse", "spam", "dummy", "fake", "example", "sample",
    "demo", "test", "username", "user", "email", "name", "technical", "tech",
    "techsupport", "tech-support", "itsupport", "it-support", "sysadmin", "sys-admin",
    "root", "devops", "developer", "developers", "webadmin", "web-admin", "server",
    "servers", "cdn", "api", "noreply-technical", "transform", "transition", "animation",
    "opacity", "document", "window", "navigator", "function", "return", "typeof",
    "undefined", "null", "true", "false", "const", "var", "let", "default", "class",
    "style", "script", "font", "color", "background"
})

BLOCKED_DOMAINS = frozenset({
    "company.com", "company.org", "company.net", "your-domain.com", "yourdomain.com",
    "yoursite.com", "youremail.com", "test.com", "example.com", "example.org",
    "e-container.site", "e-containers.site", "single-post.site", "hotjar.com", "ic-render.de"
})

BLOCKED_PATTERNS = (
    re.compile(r"^[a-f0-9]{24,}@", re.I),
    re.compile(r"your-?domain", re.I),
    re.compile(r"your-?site", re.I),
    re.compile(r"your-?email", re.I),
    re.compile(r"example\.", re.I),
    re.compile(r"wixst@", re.I),
    re.compile(r"^(static|music|video|staticorigin|locale)[._\-]", re.I),
    re.compile(r"^(you|me|your|name|email|username|user|someone|anybody)@", re.I),
    re.compile(r"@company\.(com|org|net)$", re.I),
    re.compile(r"@ions?\.com$", re.I),
    re.compile(r"@e-containers?\.site$", re.I),
    re.compile(r"@(?:[\w-]+\.)?single-post\.site$", re.I),
)

CONTACT_SELECTORS = [
    'a[href*="contact" i]',
    'a:has-text("Contact")',
    'a:has-text("Contact Us")',
    'a:has-text("Get in touch")',
    'a:has-text("Reach us")',
    'button:has-text("Contact")',
    'nav a[href*="contact" i]',
]


IMAGE_AND_ASSET_EXTS = (
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".css", ".js", 
    ".bmp", ".tif", ".tiff", ".woff", ".woff2", ".ttf", ".eot", ".mp4", ".mp3",
    ".pdf", ".zip", ".tar", ".gz", ".rar", ".7z", ".exe", ".dmv", ".apk"
)

TECHNICAL_PREFIXES_REGEX = re.compile(
    r"(^|[._\-])(tech|technical|techsupport|sysadmin|devops|webmaster|hostmaster|postmaster|noc|system|admin|administrator|itsupport|infrastructure|helpdesk|server|service|no-reply|noreply|donotreply|automail|auto-reply|daemon|root|git|github|bugs|bugreport)([._\-]|$)",
    re.I
)


def is_valid_contact_email(email: str) -> bool:
    email_lower = (email or "").lower().strip()
    if email_lower.count("@") != 1:
        return False
    local, domain = email_lower.split("@", 1)
    if not local or not domain or "." not in domain:
        return False
    
    # 1. Block image asset domains/files (e.g. logo@2x.png, icon@3x.jpg, image.svg)
    if any(domain.endswith(ext) or local.endswith(ext) for ext in IMAGE_AND_ASSET_EXTS):
        return False
    if any(p in domain for p in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js")):
        return False
    if re.search(r"@[0-9]*x\.(png|jpg|jpeg|gif|webp|svg|ico)$", email_lower) or "@2x." in email_lower or "@3x." in email_lower or "@1x." in email_lower or "@x2." in email_lower:
        return False

    # 2. Block unroutable or noise domains
    if domain in BLOCKED_DOMAINS or domain in SKIP_DOMAINS or any(domain.endswith("." + d) for d in BLOCKED_DOMAINS):
        return False

    # 3. Block technical / system / admin emails
    if local in NOISE_LOCAL_PARTS:
        return False
    if any(local.startswith(p) for p in ("static.", "staticorigin.", "wixst", "wix.", "tech.", "technical.", "devops.", "cdn.", "api.", "helpdesk.", "sysadmin.", "admin.")):
        return False
    if TECHNICAL_PREFIXES_REGEX.search(local):
        return False

    if any(p.search(email_lower) for p in BLOCKED_PATTERNS):
        return False
    return True


def normalize_emails(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for match in EMAIL_RE.findall(text or ""):
        email = match.strip().lower().rstrip(".,;)")
        if not is_valid_contact_email(email):
            continue
        if email in seen:
            continue
        seen.add(email)
        found.append(email)
    return found


def clean_company_title(title: str, domain: str) -> str:
    text = (title or "").replace("\u2013", "-").replace("\u2014", "-")
    first = text.split("\n")[0].strip()
    for sep in ("|", " - ", " – "):
        if sep in first:
            first = first.split(sep)[0].strip()
    first = re.sub(r"https?://\S+", "", first).strip(" -")
    if len(first) >= 3:
        return first
    base = domain.split(".")[0] if domain else "Company"
    return base.replace("-", " ").title()


BLOCKED_TLDS = {".in", ".gov.in", ".co.in", ".nic.in", ".ac.in", ".edu.in", ".res.in"}

def should_skip_result_url(url: str) -> bool:
    u_lower = (url or "").lower()
    if any(path in u_lower for path in ("/dictionary/", "/definition/", "/meaning/", "/terms/", "/wiki/")):
        return True
    domain = clean_domain(url)
    if not domain:
        return True
    if any(domain.endswith(tld) for tld in BLOCKED_TLDS):
        return True
    return any(domain == skip or domain.endswith("." + skip) for skip in SKIP_DOMAINS)


async def check_for_captcha(page: Page) -> bool:
    """True if page shows a Google, Cloudflare, or other CAPTCHA / firewall challenge page."""
    try:
        url = page.url.lower()
        if "/sorry/" in url or "recaptcha" in url or "cloudflare" in url or "captcha" in url or "hcaptcha" in url:
            return True

        title = (await page.title() or "").lower()
        if "just a moment..." in title or "attention required" in title or "cloudflare" in title or "recaptcha" in title or "security check" in title:
            return True

        html = (await page.content() or "").lower()
        captcha_indicators = [
            "our systems have detected unusual traffic",
            "g-recaptcha",
            "grecaptcha",
            "recaptcha-submit",
            "cloudflare",
            "cf-cookie-error",
            "ray id:",
            "hcaptcha",
            "challenge-form",
            "please complete the security check",
            "checking your browser",
            "checking if the site connection is secure",
            "enable javascript and cookies",
        ]
        if any(indicator in html for indicator in captcha_indicators):
            return True
    except Exception:
        pass
    return False


def unwrap_bing_url(bing_url: str) -> str:
    try:
        match = re.search(r"[?&]u=a1([^&]+)", bing_url)
        if match:
            b64_str = match.group(1)
            clean_b64 = re.sub(r"[^a-zA-Z0-9_\-+/=]", "", b64_str)
            std_b64 = clean_b64.replace("-", "+").replace("_", "/")
            for trim in range(0, 4):
                s = std_b64[: len(std_b64) - trim] if trim > 0 else std_b64
                pad = (-len(s)) % 4
                s_padded = s + ("=" * pad)
                try:
                    decoded = base64.b64decode(s_padded).decode("utf-8", errors="ignore")
                    if decoded.startswith("http://") or decoded.startswith("https://"):
                        return decoded
                except Exception:
                    pass
    except Exception:
        pass
    return bing_url


def get_region_search_params(query: str) -> tuple[str, str]:
    q_lower = query.lower()
    # North America (Canada)
    if any(k in q_lower for k in ("canada", "toronto", "vancouver", "montreal", "ottawa", "calgary", "edmonton", "quebec", "winnipeg", "halifax", "kitchener", "waterloo")):
        return ("gl=ca&hl=en", "setlang=en-CA&cc=CA")
    # APAC & Oceania (Australia & Singapore)
    elif any(k in q_lower for k in ("australia", "sydney", "melbourne", "brisbane", "perth", "adelaide", "canberra", "gold coast")):
        return ("gl=au&hl=en", "setlang=en-AU&cc=AU")
    elif any(k in q_lower for k in ("singapore",)):
        return ("gl=sg&hl=en", "setlang=en-SG&cc=SG")
    # UK & Ireland
    if any(k in q_lower for k in ("uk", "london", "manchester", "birmingham", "leeds", "bristol", "united kingdom", "edinburgh", "glasgow", "liverpool")):
        return ("gl=uk&hl=en", "setlang=en-GB&cc=GB")
    elif any(k in q_lower for k in ("ireland", "dublin", "cork", "galway", "limerick")):
        return ("gl=ie&hl=en", "setlang=en-IE&cc=IE")
    # Germany & DACH
    elif any(k in q_lower for k in ("germany", "munich", "berlin", "frankfurt", "hamburg", "stuttgart", "düsseldorf", "cologne", "leipzig", "nuremberg")):
        return ("gl=de&hl=de", "setlang=de-DE&cc=DE")
    elif any(k in q_lower for k in ("austria", "vienna", "graz", "linz", "salzburg", "innsbruck")):
        return ("gl=at&hl=de", "setlang=de-AT&cc=AT")
    elif any(k in q_lower for k in ("switzerland", "zurich", "geneva", "basel", "bern", "lausanne")):
        return ("gl=ch&hl=de", "setlang=de-CH&cc=CH")
    # France & Benelux
    elif any(k in q_lower for k in ("france", "paris", "lyon", "marseille", "toulouse", "nice", "nantes", "strasbourg", "lille")):
        return ("gl=fr&hl=fr", "setlang=fr-FR&cc=FR")
    elif any(k in q_lower for k in ("netherlands", "amsterdam", "rotterdam", "utrecht", "eindhoven", "hague")):
        return ("gl=nl&hl=nl", "setlang=nl-NL&cc=NL")
    elif any(k in q_lower for k in ("belgium", "brussels", "antwerp", "ghent", "bruges", "liege")):
        return ("gl=be&hl=en", "setlang=en-BE&cc=BE")
    elif any(k in q_lower for k in ("luxembourg",)):
        return ("gl=lu&hl=fr", "setlang=fr-LU&cc=LU")
    # Nordics
    elif any(k in q_lower for k in ("sweden", "stockholm", "gothenburg", "malmö", "uppsala")):
        return ("gl=se&hl=sv", "setlang=sv-SE&cc=SE")
    elif any(k in q_lower for k in ("denmark", "copenhagen", "aarhus", "odense", "aalborg")):
        return ("gl=dk&hl=da", "setlang=da-DK&cc=DK")
    elif any(k in q_lower for k in ("norway", "oslo", "bergen", "trondheim", "stavanger")):
        return ("gl=no&hl=no", "setlang=no-NO&cc=NO")
    elif any(k in q_lower for k in ("finland", "helsinki", "espoo", "tampere", "vantaa", "oulu")):
        return ("gl=fi&hl=fi", "setlang=fi-FI&cc=FI")
    # Southern Europe
    elif any(k in q_lower for k in ("spain", "madrid", "barcelona", "valencia", "seville", "bilbao", "malaga")):
        return ("gl=es&hl=es", "setlang=es-ES&cc=ES")
    elif any(k in q_lower for k in ("italy", "rome", "milan", "turin", "naples", "bologna", "florence", "venice")):
        return ("gl=it&hl=it", "setlang=it-IT&cc=IT")
    elif any(k in q_lower for k in ("portugal", "lisbon", "porto", "braga", "coimbra")):
        return ("gl=pt&hl=pt", "setlang=pt-PT&cc=PT")
    elif any(k in q_lower for k in ("greece", "athens", "thessaloniki")):
        return ("gl=gr&hl=el", "setlang=el-GR&cc=GR")
    # Central & Eastern Europe (CEE) & Baltics
    elif any(k in q_lower for k in ("poland", "warsaw", "kraków", "wrocław", "gdańsk", "poznań", "katowice")):
        return ("gl=pl&hl=pl", "setlang=pl-PL&cc=PL")
    elif any(k in q_lower for k in ("czech", "czechia", "prague", "brno", "ostrava")):
        return ("gl=cz&hl=cs", "setlang=cs-CZ&cc=CZ")
    elif any(k in q_lower for k in ("romania", "bucharest", "cluj", "timisoara", "iasi")):
        return ("gl=ro&hl=ro", "setlang=ro-RO&cc=RO")
    elif any(k in q_lower for k in ("hungary", "budapest", "debrecen", "szeged")):
        return ("gl=hu&hl=hu", "setlang=hu-HU&cc=HU")
    elif any(k in q_lower for k in ("slovakia", "bratislava", "kosice")):
        return ("gl=sk&hl=sk", "setlang=sk-SK&cc=SK")
    elif any(k in q_lower for k in ("bulgaria", "sofia", "plovdiv", "varna")):
        return ("gl=bg&hl=bg", "setlang=bg-BG&cc=BG")
    elif any(k in q_lower for k in ("croatia", "zagreb", "split", "rijeka")):
        return ("gl=hr&hl=hr", "setlang=hr-HR&cc=HR")
    elif any(k in q_lower for k in ("estonia", "tallinn", "tartu")):
        return ("gl=ee&hl=et", "setlang=et-EE&cc=EE")
    elif any(k in q_lower for k in ("latvia", "riga")):
        return ("gl=lv&hl=lv", "setlang=lv-LV&cc=LV")
    elif any(k in q_lower for k in ("lithuania", "vilnius", "kaunas")):
        return ("gl=lt&hl=lt", "setlang=lt-LT&cc=LT")
    elif any(k in q_lower for k in ("slovenia", "ljubljana")):
        return ("gl=si&hl=sl", "setlang=sl-SI&cc=SI")
    # Gulf
    elif any(k in q_lower for k in ("dubai", "uae", "gulf", "abu dhabi", "saudi", "riyadh", "qatar", "doha", "kuwait", "muscat", "bahrain")):
        return ("gl=ae&hl=en", "setlang=en-US&cc=AE")
    return ("gl=us&hl=en", "setlang=en-US&cc=US")


async def google_search_urls(page: Page, query: str, limit: int = SEARCH_RESULT_LIMIT) -> list[dict]:
    ggl_params, bing_params = get_region_search_params(query)
    url = f"https://www.google.com/search?q={quote_plus(query)}&num={limit}&{ggl_params}"
    logger.info("Google search: %s", query)
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=GOTO_TIMEOUT_MS)
    except Exception as exc:
        logger.warning("Google search navigation aborted/failed (%s). Falling back to Bing...", exc)
        bing_url = f"https://www.bing.com/search?q={quote_plus(query)}&{bing_params}"
        try:
            await page.goto(bing_url, wait_until="domcontentloaded", timeout=GOTO_TIMEOUT_MS)
        except Exception as b_exc:
            logger.warning("Bing fallback navigation also failed (%s). Skipping query.", b_exc)
            return []

    if await check_for_captcha(page) or "google.com/sorry/" in page.url:
        logger.warning("Search page encountered CAPTCHA. Switching to Bing fallback...")
        bing_url = f"https://www.bing.com/search?q={quote_plus(query)}&{bing_params}"
        try:
            await page.goto(bing_url, wait_until="domcontentloaded", timeout=GOTO_TIMEOUT_MS)
        except Exception as b_exc:
            logger.warning("Bing fallback after CAPTCHA failed (%s). Skipping query.", b_exc)
            return []

    await dismiss_page_obstructions(page)
    await page.wait_for_timeout(2000)

    results: list[dict] = []
    anchors = page.locator("#search a[href^='http'], #b_results h2 a, #b_results .b_algo a, .g a[href^='http']")
    count = await anchors.count()
    if count == 0:
        anchors = page.locator("#b_results a, a[href^='http']")
        count = await anchors.count()

    for i in range(count):
        if len(results) >= limit:
            break
        try:
            href = await anchors.nth(i).get_attribute("href")
            title = (await anchors.nth(i).inner_text(timeout=2000) or "").strip()
        except Exception:
            continue
        if not href:
            continue
        if "/ck/a" in href or "bing.com/ck/a" in href:
            if not href.startswith("http"):
                href = "https://www.bing.com" + href
            unwrapped = unwrap_bing_url(href)
            logger.info("Unwrapped Bing URL: %s -> %s", href, unwrapped)
            href = unwrapped
        if should_skip_result_url(href):
            continue
        domain = clean_domain(href)
        if not domain or any(r["domain"] == domain for r in results):
            continue
        results.append(
            {
                "title": clean_company_title(title, domain),
                "url": href,
                "domain": domain,
            }
        )
    logger.info("  Found %s unique result(s).", len(results))
    return results


async def classify_website_type(page: Page, url: str) -> str:
    """Classifies website by inspecting landing page HTML content, metadata, and NVIDIA LLM."""
    u_lower = (url or "").lower()
    if any(p in u_lower for p in ("/dictionary/", "/definition/", "/meaning/", "/wiki/", "/terms/", "/recipe/", "/recipes/", "/cooking/")):
        return "non_company_url_path"
    try:
        title = (await page.title() or "").lower()
        if any(w in title for w in ("dictionary", "definition", "meaning of", "thesaurus", "synonyms", "wiktionary", "recipe", "how to cook", "ingredients")):
            return "non_company_title"

        # Check meta description
        meta_desc = ""
        try:
            desc_el = page.locator("meta[name='description'], meta[property='og:description']").first
            if await desc_el.count() > 0:
                meta_desc = (await desc_el.get_attribute("content") or "").lower()
        except Exception:
            pass

        if any(w in meta_desc for w in ("dictionary", "definition of", "word origin", "synonyms and antonyms", "recipe", "prep time", "cook time", "ingredients")):
            return "non_company_meta"

        body_text = (await page.evaluate("() => document.body ? document.body.innerText : ''") or "").lower()
        content = body_text[:25000]
        if any(w in content for w in ("merriam-webster", "cambridge dictionary", "definition of", "word origin", "etymology", "pronunciation guide")):
            return "dictionary"

        if any(w in content for w in ("prep time:", "cook time:", "servings:", "ingredients:", "recipe:", "preheat oven")):
            return "cooking_recipe"

        if any(w in content for w in ("post a job", "upload resume", "search 10,000+ jobs", "browse jobs by category", "job seeker sign in")):
            return "job_portal"

        if any(w in content for w in ("book a flight", "flight status", "airline tickets", "hotel reservation", "search flights", "flight deals")):
            return "travel_airline"

        # NVIDIA LLM AI classification (max 2s timeout fallback)
        ai_cat = classify_website_with_nvidia(url, title=title, body_snippet=content[:1500])
        if ai_cat:
            return ai_cat
    except Exception:
        pass
    return "company"


async def click_contact_if_needed(page: Page) -> str | None:
    await dismiss_page_obstructions(page, max_rounds=2)
    combined_sel = ", ".join(CONTACT_SELECTORS)
    try:
        loc = page.locator(combined_sel).first
        if await loc.is_visible(timeout=2000):
            await loc.click(timeout=10000)
            await page.wait_for_load_state("domcontentloaded", timeout=GOTO_TIMEOUT_MS)
            await page.wait_for_timeout(1500)
            return page.url
    except Exception:
        pass
    return None


async def extract_emails_from_page(page: Page) -> tuple[list[str], str]:
    html = await page.content()
    body_text = await page.evaluate("() => document.body ? document.body.innerText : ''")
    emails = normalize_emails(html + "\n" + body_text)
    return emails, page.url


async def _abort_slow_page(page: Page) -> None:
    """Navigate away from a hung page so the next site can load."""
    try:
        await page.goto("about:blank", wait_until="commit", timeout=5000)
    except Exception:
        pass


async def _scrape_company_emails_impl(page: Page, website: str) -> tuple[list[str], str, str]:
    notes = ""
    source = website
    try:
        await page.goto(website, wait_until="domcontentloaded", timeout=GOTO_TIMEOUT_MS)
        if await check_for_captcha(page):
            logger.warning("CAPTCHA page detected on company homepage: %s", website)
            return [], website, "captcha_detected"

        site_type = await classify_website_type(page, website)
        if site_type != "company":
            logger.warning("Skipping landing page of type '%s': %s", site_type, website)
            return [], website, f"skipped_site_type_{site_type}"
    except Exception as exc:
        return [], website, f"navigation_failed: {exc}"

    await dismiss_page_obstructions(page)
    try:
        await page.wait_for_load_state("networkidle", timeout=STEP_LOAD_TIMEOUT_MS)
    except Exception:
        await page.wait_for_timeout(3000)
    await dismiss_page_obstructions(page)

    emails, source = await extract_emails_from_page(page)
    if emails:
        return emails, source, notes

    contact_url = await click_contact_if_needed(page)
    if contact_url:
        if await check_for_captcha(page):
            logger.warning("CAPTCHA page detected on company contact page: %s", contact_url)
            return [], contact_url, "captcha_detected"
        await dismiss_page_obstructions(page)
        try:
            await page.wait_for_load_state("networkidle", timeout=STEP_LOAD_TIMEOUT_MS)
        except Exception:
            await page.wait_for_timeout(2000)
        await dismiss_page_obstructions(page)
        emails, source = await extract_emails_from_page(page)
        if emails:
            return emails, source, notes

    if "@" not in (await page.content()):
        notes = "no_at_symbol_on_page"
    else:
        notes = "at_symbol_but_no_valid_email"
    return [], source, notes


async def scrape_company_emails(page: Page, website: str) -> tuple[list[str], str, str]:
    """
    Scrape one company site with a hard wall-clock cap (3 minutes).
    Moves on to the next site if the cap is exceeded.
    """
    try:
        return await asyncio.wait_for(
            _scrape_company_emails_impl(page, website),
            timeout=SITE_HARD_LIMIT_SEC,
        )
    except asyncio.TimeoutError:
        logger.warning(
            "Hard timeout (%ss) — moving on: %s",
            SITE_HARD_LIMIT_SEC,
            website,
        )
        await _abort_slow_page(page)
        return [], website, f"site_timeout_{SITE_HARD_LIMIT_SEC}s"
    except Exception as exc:
        logger.warning("Scrape error for %s: %s", website, exc)
        await _abort_slow_page(page)
        return [], website, f"scrape_error: {exc}"


def _auto_seed_queries(
    db: StaffingDB,
    *,
    region: str,
    industry: str | None,
    use_nvidia: bool,
) -> int:
    added = 0
    google_ids = set(google_scrape_industry_ids())
    if industry:
        if industry not in google_ids:
            return 0
        queries = (
            generate_search_queries(
                count=queries_per_industry(),
                region=region,
                industry_id=industry,
            )
            if use_nvidia
            else seed_queries_for(industry)[: queries_per_industry()]
        )
        if not queries:
            queries = seed_queries_for(industry)
        added += db.add_search_queries(queries, industry=industry, source="nvidia" if use_nvidia else "seed")
        return added

    batch = generate_queries_for_all_industries(
        region=region,
        per_industry=queries_per_industry(),
        use_nvidia=use_nvidia,
    )
    for iid, queries in batch.items():
        if iid not in google_ids:
            continue
        added += db.add_search_queries(
            queries,
            industry=iid,
            source="nvidia" if use_nvidia else "seed",
        )
    return added


def _scrape_targets_met(
    stats: dict,
    *,
    email_target: int,
    ensure_industry: str | None,
    min_ensure_scrape: int,
) -> bool:
    if stats["companies_with_email"] < email_target:
        return False
    if ensure_industry and min_ensure_scrape > 0:
        key = ensure_industry.strip().lower()
        have = int(stats.get("ensure_industry_with_email", 0))
        if have < min_ensure_scrape:
            return False
    return True


async def run_scrape(
    db: StaffingDB,
    *,
    max_companies: int = 50,
    max_queries: int = 20,
    email_target: int = 10,
    browser: str = "auto",
    region: str | None = None,
    industry: str | None = None,
    seed_keywords: bool = True,
    use_nvidia_seed: bool = True,
    dry_run: bool = False,
) -> dict:
    region = region or default_region()
    email_target = max(1, int(email_target or 10))
    cfg = load_sender_config()
    notify_stage(cfg, "scrape_start", dry_run=dry_run)
    ensure_industry, _, min_ensure_scrape = get_ensure_industry_settings()
    apply_ensure_scrape = bool(not industry and ensure_industry and min_ensure_scrape > 0)

    stats = {
        "queries_run": 0,
        "companies_scraped": 0,
        "companies_with_email": 0,
        "emails_found": 0,
        "email_target": email_target,
        "max_companies": max_companies,
        "browser_used": "",
        "industry_filter": industry or "all",
        "ensure_industry_scrape": ensure_industry if apply_ensure_scrape else "",
        "ensure_industry_scrape_target": min_ensure_scrape if apply_ensure_scrape else 0,
        "ensure_industry_with_email": 0,
    }

    notify_stage(cfg, "google_scrape_start", dry_run=dry_run)

    if apply_ensure_scrape:
        logger.info(
            "Scrape targets: up to %s companies, stop after %s with email "
            "(incl. at least %s from %s via Google)",
            max_companies,
            email_target,
            min_ensure_scrape,
            ensure_industry,
        )
    else:
        logger.info(
            "Scrape targets: up to %s companies, stop early after %s company(ies) with email",
            max_companies,
            email_target,
        )

    if not industry:
        logger.info(
            "Industry selection: random order on each query pick (distributes across verticals)"
        )

    prefer_google = None
    if (
        apply_ensure_scrape
        and ensure_industry
        and stats["ensure_industry_with_email"] < min_ensure_scrape
    ):
        prefer_google = ensure_industry

    pending = db.next_pending_query(
        industry,
        prefer_industry=prefer_google,
    )
    if not pending and seed_keywords:
        added = _auto_seed_queries(
            db,
            region=region,
            industry=industry,
            use_nvidia=use_nvidia_seed,
        )
        logger.info("Seeded %s search query(ies) across industry scope.", added)
        pending = db.next_pending_query(
            industry,
            prefer_industry=prefer_google,
        )
        if not pending:
            reset_count = db.reset_done_queries_to_pending(industry=industry)
            logger.info("All search queries completed. Reset %s queries back to pending.", reset_count)
            pending = db.next_pending_query(
                industry,
                prefer_industry=prefer_google,
            )

    async with async_playwright() as playwright:
        context, browser_used = await launch_context(playwright, browser)
        stats["browser_used"] = browser_used or stats["browser_used"]
        logger.info("Using browser: %s", stats["browser_used"])
        page = context.pages[0] if context.pages else await context.new_page()
        page.set_default_timeout(PAGE_DEFAULT_TIMEOUT_MS)

        queries_done = 0
        while stats["companies_scraped"] < max_companies:
            if _scrape_targets_met(
                stats,
                email_target=email_target,
                ensure_industry=ensure_industry if apply_ensure_scrape else None,
                min_ensure_scrape=min_ensure_scrape,
            ):
                if apply_ensure_scrape:
                    logger.info(
                        "Scrape targets met: %s companies with email (goal %s), "
                        "%s from %s (goal %s) — stopping.",
                        stats["companies_with_email"],
                        email_target,
                        stats["ensure_industry_with_email"],
                        ensure_industry,
                        min_ensure_scrape,
                    )
                else:
                    logger.info(
                        "Email target reached (%s companies with email, goal %s) — stopping scrape.",
                        stats["companies_with_email"],
                        email_target,
                    )
                break

            if queries_done >= max_queries:
                if apply_ensure_scrape and stats["ensure_industry_with_email"] < min_ensure_scrape:
                    logger.warning(
                        "Reached max_queries (%s) with only %s/%s %s companies with email.",
                        max_queries,
                        stats["ensure_industry_with_email"],
                        min_ensure_scrape,
                        ensure_industry,
                    )
                else:
                    logger.info("Reached max_queries cap (%s) for this run.", max_queries)
                break

            prefer_query = None
            if (
                apply_ensure_scrape
                and ensure_industry
                and stats["ensure_industry_with_email"] < min_ensure_scrape
            ):
                prefer_query = ensure_industry

            row = db.next_pending_query(
                industry,
                prefer_industry=prefer_query,
            )
            if not row and seed_keywords:
                added = _auto_seed_queries(
                    db,
                    region=region,
                    industry=industry,
                    use_nvidia=use_nvidia_seed,
                )
                if added:
                    logger.info("Seeded %s more search query(ies) to continue scraping.", added)
                row = db.next_pending_query(
                    industry,
                    prefer_industry=prefer_query,
                )
            if not row:
                logger.info("No more search queries available.")
                break

            query_id = int(row["id"])
            query_text = row["query_text"]
            query_industry = row["industry"] if "industry" in row.keys() else default_industry_id()
            logger.info(
                "[Query %s/%s | Left: %s] Industry: %s | Query: \"%s\"",
                queries_done + 1,
                max_queries,
                max_queries - (queries_done + 1),
                query_industry,
                query_text,
            )
            results = await google_search_urls(page, query_text)
            stats["queries_run"] += 1
            queries_done += 1

            for result in results:
                if stats["companies_scraped"] >= max_companies:
                    break
                domain = result["domain"]
                if db.domain_exists(domain):
                    logger.info("Skip duplicate domain: %s", domain)
                    continue

                company_id = db.upsert_company(
                    name=result["title"],
                    website=result["url"],
                    search_query_id=query_id,
                    industry=query_industry,
                    scrape_source=SCRAPE_SOURCE_GOOGLE,
                )
                if not company_id:
                    continue

                stats["companies_scraped"] += 1
                logger.info(
                    "[Scrape %s/%s | Left: %s | With Email: %s/%s] Scraping %s (%s)",
                    stats["companies_scraped"],
                    max_companies,
                    max_companies - stats["companies_scraped"],
                    stats["companies_with_email"],
                    email_target,
                    result["title"],
                    result["url"],
                )
                emails, source_page, notes = await scrape_company_emails(page, result["url"])
                if emails:
                    stats["companies_with_email"] += 1
                    if (
                        apply_ensure_scrape
                        and ensure_industry
                        and (query_industry or "").lower() == ensure_industry.lower()
                    ):
                        stats["ensure_industry_with_email"] += 1
                    for email in emails:
                        if db.add_company_email(company_id, email, source_page):
                            stats["emails_found"] += 1
                            logger.info("  Email found: %s", email)
                else:
                    db.mark_company_no_email(company_id)
                    logger.info("  No email found (%s).", notes or "moved on")
                scrape_complete_beep()

            db.mark_query_done(query_id, status="done")

        await context.close()

    return stats


def scrape_sync(db: StaffingDB, **kwargs) -> dict:
    return asyncio.run(run_scrape(db, **kwargs))
