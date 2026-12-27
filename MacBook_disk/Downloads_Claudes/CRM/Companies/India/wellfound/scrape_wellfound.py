"""
Wellfound scraper — human-paced, session-aware, block-aware.

Preferred for full breaks: --mode profile
  After every N companies the browser closes completely, waits (default 10 min),
  then opens a NEW Chrome profile directory (no shared cookies from the last batch).

CDP mode also supports breaks (Chrome is killed and relaunched with a new profile).

Do not open DevTools while running.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import random
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

from playwright.async_api import (
    Browser,
    BrowserContext,
    Error as PlaywrightError,
    Page,
    TimeoutError as PlaywrightTimeoutError,
    async_playwright,
)

import database

# Each open/reopen gets its own folder under these roots
PROFILE_ROOT = Path("browser_profiles")
CDP_PROFILE_ROOT = Path("chrome_cdp_profiles")
STATE_PATH = Path("scrape_state.json")
CDP_URL_DEFAULT = "http://127.0.0.1:9222"
CDP_PORT = 9222

# Common laptop viewports — not the fixed "automation" size
VIEWPORTS = [
    {"width": 1366, "height": 768},
    {"width": 1440, "height": 900},
    {"width": 1536, "height": 864},
    {"width": 1920, "height": 1080},
]

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

PACE_PRESETS = {
    "human": {
        "action_ms": (8_000, 18_000),
        "scroll_ms": (5_000, 12_000),
        "page_ms": (20_000, 40_000),
        "industry_ms": (90_000, 180_000),
        "between_company_ms": (25_000, 55_000),
        "typing_delay": (120, 280),
        "mouse_steps": (8, 18),
    },
    "cautious": {
        "action_ms": (20_000, 45_000),
        "scroll_ms": (10_000, 25_000),
        "page_ms": (40_000, 80_000),
        "industry_ms": (180_000, 360_000),
        "between_company_ms": (45_000, 90_000),
        "typing_delay": (180, 420),
        "mouse_steps": (12, 24),
    },
    "glacial": {
        "action_ms": (45_000, 90_000),
        "scroll_ms": (20_000, 50_000),
        "page_ms": (90_000, 180_000),
        "industry_ms": (300_000, 600_000),
        "between_company_ms": (90_000, 180_000),
        "typing_delay": (220, 500),
        "mouse_steps": (15, 30),
    },
}

BLOCK_MARKERS = (
    "access is temporarily restricted",
    "unusual activity from your device",
    "automated (bot) activity",
    "verify you are human",
)

INDUSTRIES = [
    "Healthcare",
    "Artificial Intelligence",
    "Fin Tech",
    "Internet of Things",
    "Machine Learning",
    "Biotechnology",
]

# Wellfound listing filters are applied via URL slugs (DOM placeholders changed / broke).
LOCATION_SLUG = "india"
INDUSTRY_SLUGS = {
    "Healthcare": "healthcare-services",
    "Artificial Intelligence": "artificial-intelligence",
    "Fin Tech": "fintech-2",
    "Internet of Things": "internet-of-things",
    "Machine Learning": "machine-learning",
    "Biotechnology": "biotechnology",
}


def startups_filter_url(
    base_url: str, industry: str | None = None, page: int = 1
) -> str:
    """Build /startups/location/{loc} or /startups/l/{loc}/{industry} URLs."""
    root = base_url.split("?", 1)[0].rstrip("/")
    if root.endswith("/startups"):
        root = root[: -len("/startups")]
    elif "/startups/" in root:
        root = root.split("/startups/", 1)[0]
    if not root:
        root = "https://wellfound.com"
    if industry:
        slug = INDUSTRY_SLUGS.get(industry) or industry.lower().replace(" ", "-")
        path = f"{root}/startups/l/{LOCATION_SLUG}/{slug}"
    else:
        path = f"{root}/startups/location/{LOCATION_SLUG}"
    page = max(1, int(page))
    return f"{path}?page={page}" if page > 1 else path


def industry_page(state: dict, industry: str) -> int:
    pages = state.setdefault("industry_pages", {})
    return max(1, int(pages.get(industry, 1)))


def set_industry_page(state: dict, industry: str, page: int) -> None:
    pages = state.setdefault("industry_pages", {})
    pages[industry] = max(1, int(page))
    save_state(state)


def setup_logger() -> logging.Logger:
    os.makedirs("logs", exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_file = os.path.join("logs", f"scrape_wellfound_{timestamp}.log")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.FileHandler(log_file), logging.StreamHandler()],
    )
    return logging.getLogger("wellfound")


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            data.setdefault("industry_pages", {})
            return data
        except Exception:
            pass
    return {"day": str(date.today()), "saved_today": 0, "industry_pages": {}}


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def daily_budget_remaining(state: dict, daily_limit: int) -> int:
    today = str(date.today())
    if state.get("day") != today:
        state["day"] = today
        state["saved_today"] = 0
        save_state(state)
    return max(0, daily_limit - int(state.get("saved_today", 0)))


def announce(text: str, logger: logging.Logger) -> None:
    logger.info(text)
    try:
        safe = text.replace("'", "")
        subprocess.run(
            [
                "powershell",
                "-Command",
                "Add-Type -AssemblyName System.Speech; "
                f"(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{safe}');",
            ],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=30,
        )
    except Exception:
        pass


def find_chrome() -> str | None:
    candidates = [
        os.environ.get("CHROME_PATH"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path.home() / "AppData/Local/Google/Chrome/Application/chrome.exe"),
    ]
    for c in candidates:
        if c and Path(c).exists():
            return str(c)
    return None


def human_context_options() -> dict:
    vp = random.choice(VIEWPORTS)
    return {
        "viewport": vp,
        "user_agent": USER_AGENT,
        "locale": "en-IN",
        "timezone_id": "Asia/Kolkata",
        "geolocation": {
            "latitude": 28.6139 + random.uniform(-0.08, 0.08),
            "longitude": 77.2090 + random.uniform(-0.08, 0.08),
            "accuracy": random.randint(40, 120),
        },
        "permissions": ["geolocation"],
        "color_scheme": "light",
        "device_scale_factor": random.choice([1, 1.25, 1.5]),
        "has_touch": False,
        "is_mobile": False,
        "extra_http_headers": {
            "Accept-Language": "en-IN,en-GB;q=0.9,en-US;q=0.8,en;q=0.7",
            "DNT": "1",
        },
    }


async def human_sleep(page: Page | None, pace: dict, key: str, logger: logging.Logger, reason: str) -> None:
    lo, hi = pace[key]
    ms = random.randint(lo, hi)
    logger.info(f"Waiting {ms / 1000:.0f}s — {reason}")
    if page is not None:
        await page.wait_for_timeout(ms)
    else:
        await asyncio.sleep(ms / 1000)


async def idle_break(minutes: float, logger: logging.Logger, reason: str) -> None:
    secs = int(minutes * 60)
    announce(f"Closing browser for {int(minutes)} minutes.", logger)
    logger.info(f"Full browser break: {secs}s — {reason}")
    # Tick every minute so logs show progress
    remaining = secs
    while remaining > 0:
        chunk = min(60, remaining)
        await asyncio.sleep(chunk)
        remaining -= chunk
        if remaining > 0:
            logger.info(f"Break remaining: ~{remaining // 60} min {remaining % 60}s")


async def is_blocked(page: Page) -> bool:
    try:
        text = (await page.inner_text("body")).lower()
    except Exception:
        return False
    return any(marker in text for marker in BLOCK_MARKERS)


async def wait_until_unblocked(page: Page, logger: logging.Logger) -> None:
    announce("Access blocked. Solve CAPTCHA or wait, then leave the page open.", logger)
    logger.warning(
        "BLOCKED by Wellfound. Leave the browser open. Clear the block manually, "
        "then wait for scrape to resume."
    )
    while True:
        await page.wait_for_timeout(30_000)
        if not await is_blocked(page):
            announce("Block cleared. Resuming slowly.", logger)
            await page.wait_for_timeout(random.randint(15_000, 30_000))
            return
        logger.info("Still blocked — waiting. Do not open DevTools.")


async def ensure_ready(page: Page, logger: logging.Logger) -> None:
    if await is_blocked(page):
        await wait_until_unblocked(page, logger)


async def move_mouse_casually(page: Page, pace: dict) -> None:
    vp = page.viewport_size or {"width": 1366, "height": 768}
    x = random.randint(80, max(100, vp["width"] - 80))
    y = random.randint(80, max(100, vp["height"] - 80))
    steps = random.randint(*pace["mouse_steps"])
    await page.mouse.move(x, y, steps=steps)


async def gentle_scroll(page: Page, pace: dict, logger: logging.Logger) -> None:
    chunks = random.randint(2, 4)
    for i in range(chunks):
        await move_mouse_casually(page, pace)
        amount = random.randint(280, 620)
        await page.mouse.wheel(0, amount)
        await human_sleep(page, pace, "scroll_ms", logger, f"scroll {i + 1}/{chunks}")
        if random.random() < 0.4:
            await human_sleep(page, pace, "action_ms", logger, "reading a card")


async def type_like_human(locator, text: str, pace: dict) -> None:
    lo, hi = pace["typing_delay"]
    await locator.click()
    await asyncio.sleep(random.uniform(0.2, 0.7))
    await locator.fill("")
    # Type with small pauses mid-word occasionally
    for ch in text:
        await locator.type(ch, delay=random.randint(lo, hi))
        if random.random() < 0.08:
            await asyncio.sleep(random.uniform(0.25, 0.8))


def new_profile_dir(root: Path, prefix: str) -> Path:
    """Create a unique Chrome user-data directory for this open."""
    root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    suffix = random.randint(1000, 9999)
    path = root / f"{prefix}_{stamp}_{suffix}"
    path.mkdir(parents=True, exist_ok=False)
    return path


def kill_cdp_chrome(profile_dir: Path | None, logger: logging.Logger) -> None:
    """Best-effort: stop Chrome using the given CDP profile path."""
    if profile_dir is None:
        return
    profile = str(profile_dir.resolve())
    try:
        ps = (
            "$procs = Get-CimInstance Win32_Process -Filter \"name='chrome.exe'\"; "
            f"$hit = $procs | Where-Object {{ $_.CommandLine -like '*{profile}*' }}; "
            "if ($hit) { $hit | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } }"
        )
        subprocess.run(
            ["powershell", "-Command", ps],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=30,
        )
        time.sleep(2)
        logger.info(f"CDP Chrome closed (profile {profile_dir.name}).")
    except Exception as e:
        logger.warning(f"Could not fully kill CDP Chrome: {e}")


def launch_cdp_chrome(url: str, profile_dir: Path, logger: logging.Logger) -> None:
    chrome = find_chrome()
    if not chrome:
        raise RuntimeError("Chrome not found. Set CHROME_PATH.")
    cmd = [
        chrome,
        f"--remote-debugging-port={CDP_PORT}",
        f"--user-data-dir={profile_dir.resolve()}",
        "--no-first-run",
        "--no-default-browser-check",
        "--no-sandbox",
        "--disable-blink-features=AutomationControlled",
        url,
    ]
    subprocess.Popen(cmd)
    time.sleep(3)
    logger.info(f"CDP Chrome launched with new profile: {profile_dir.name}")


async def open_browser(p, mode: str, cdp_url: str, start_url: str, logger: logging.Logger):
    """
    Returns (browser, context, page, profile_dir).
    Always uses a brand-new Chrome user-data directory.
    """
    opts = human_context_options()
    logger.info(
        f"Browser fingerprint: viewport {opts['viewport']['width']}x{opts['viewport']['height']}, "
        f"locale={opts['locale']}, tz={opts['timezone_id']}"
    )

    if mode == "cdp":
        profile_dir = new_profile_dir(CDP_PROFILE_ROOT, "cdp")
        logger.info(f"New CDP Chrome profile: {profile_dir.resolve()}")
        # Do not reuse an old CDP window — always start fresh with this profile
        launch_cdp_chrome(start_url, profile_dir, logger)
        await asyncio.sleep(2)
        browser = await p.chromium.connect_over_cdp(cdp_url)
        context = browser.contexts[0] if browser.contexts else await browser.new_context(**opts)
        page = context.pages[0] if context.pages else await context.new_page()
        try:
            await context.set_geolocation(opts["geolocation"])
            await context.grant_permissions(["geolocation"], origin="https://wellfound.com")
        except Exception:
            pass
        return browser, context, page, profile_dir

    profile_dir = new_profile_dir(PROFILE_ROOT, "human")
    logger.info(f"New Playwright Chrome profile: {profile_dir.resolve()}")
    channel = "chrome" if find_chrome() else None
    launch_kwargs = {
        "user_data_dir": str(profile_dir.resolve()),
        "headless": False,
        "chromium_sandbox": False,
        "ignore_default_args": ["--enable-automation"],
        "args": [
            "--no-sandbox",
            "--disable-blink-features=AutomationControlled",
            "--no-default-browser-check",
            "--disable-infobars",
        ],
        **opts,
    }
    if channel:
        launch_kwargs["channel"] = channel

    context = await p.chromium.launch_persistent_context(**launch_kwargs)
    page = context.pages[0] if context.pages else await context.new_page()
    return None, context, page, profile_dir


async def close_browser(
    browser: Browser | None,
    context: BrowserContext,
    mode: str,
    profile_dir: Path | None,
    logger: logging.Logger,
) -> None:
    try:
        if mode == "profile":
            await context.close()
            logger.info(
                f"Browser closed completely"
                + (f" (left profile {profile_dir.name} unused next time)" if profile_dir else "")
            )
        else:
            if browser is not None:
                await browser.close()
            kill_cdp_chrome(profile_dir, logger)
    except Exception as e:
        logger.warning(f"Error while closing browser: {e}")


async def apply_industry(
    page: Page,
    industry: str,
    pace: dict,
    logger: logging.Logger,
    base_url: str = "https://wellfound.com/startups",
    listing_page: int = 1,
) -> None:
    """Navigate to India + industry listing (DOM filter inputs are unreliable)."""
    target = startups_filter_url(base_url, industry, page=listing_page)
    logger.info(
        f"Filtering industry via URL: {industry} page {listing_page} -> {target}"
    )
    try:
        await move_mouse_casually(page, pace)
        await goto_resilient(page, target, logger)
        await human_sleep(page, pace, "page_ms", logger, "industry results")
    except Exception as e:
        logger.warning(f"Could not set industry {industry}: {e}")


async def extract_cards(page: Page) -> list[dict]:
    """Collect company names from the listing. Website is optional."""
    return await page.evaluate(
        """() => {
          const items = [];
          const seen = new Set();
          const skip = (name) => {
            const n = name.toLowerCase();
            return n.startsWith('top ') || n.includes('share this page');
          };
          for (const h2 of document.querySelectorAll('h2')) {
            const name = (h2.innerText || '').trim();
            if (!name || seen.has(name.toLowerCase()) || skip(name)) continue;
            seen.add(name.toLowerCase());
            let website = '';
            let node = h2.parentElement;
            for (let i = 0; i < 8 && node; i++) {
              const links = node.querySelectorAll('a[href^="http"]');
              for (const a of links) {
                const href = a.href || '';
                if (href && !href.includes('wellfound.com')) {
                  website = href;
                  break;
                }
              }
              if (website) break;
              node = node.parentElement;
            }
            items.push({ name, website: website || '' });
          }
          return items;
        }"""
    )


async def goto_resilient(page: Page, url: str, logger: logging.Logger) -> None:
    """Navigate with a clear error if Chrome dies mid-load (common on Windows)."""
    logger.info(f"Opening {url}")
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=90_000)
    except PlaywrightTimeoutError:
        logger.error(f"Timed out loading {url} after 90s. Check network / VPN / firewall.")
        raise
    except PlaywrightError as e:
        msg = str(e).lower()
        if "has been closed" in msg or "target closed" in msg or "browser has been closed" in msg:
            raise PlaywrightError(
                "Chrome closed while loading the page. Leave the Playwright Chrome "
                "window open — do not close it, and do not open DevTools. "
                f"Original error: {e}"
            ) from e
        raise


async def warm_up_page(
    page: Page,
    url: str,
    pace: dict,
    logger: logging.Logger,
    first_session: bool,
    industry: str | None,
    listing_page: int = 1,
) -> None:
    # Open already-filtered URL — typing into Location/Industry inputs no longer works.
    target = startups_filter_url(url, industry, page=listing_page)
    await goto_resilient(page, target, logger)
    await move_mouse_casually(page, pace)
    await human_sleep(page, pace, "page_ms", logger, "initial page settle")
    await ensure_ready(page, logger)

    # New profile = no cookies; allow time for CAPTCHA / login every open
    announce(
        "New Chrome profile. Solve CAPTCHA or log in if needed. Waiting about one minute.",
        logger,
    )
    await page.wait_for_timeout(60_000 if first_session else random.randint(45_000, 75_000))

    await ensure_ready(page, logger)


async def scrape_wellfound(
    url: str,
    limit: int,
    daily_limit: int,
    mode: str,
    cdp_url: str,
    pace_name: str,
    break_every: int,
    break_minutes: float,
) -> None:
    logger = setup_logger()
    pace = PACE_PRESETS[pace_name]
    state = load_state()
    remaining_today = daily_budget_remaining(state, daily_limit)
    effective_limit = min(limit, remaining_today)

    if effective_limit <= 0:
        logger.error(
            f"Daily quota reached ({daily_limit}/day). Stop for today — come back tomorrow."
        )
        return

    logger.info(
        f"Mode={mode} pace={pace_name} target={effective_limit} "
        f"(daily remaining {remaining_today}/{daily_limit})"
    )
    logger.info(
        f"Full browser close every {break_every} companies for {break_minutes:.0f} minutes. "
        "Each reopen uses a DIFFERENT Chrome profile. DevTools stay CLOSED."
    )
    logger.info("Emails are separate: run extract_wellfound_emails.py / run_extract_emails.bat")

    conn = database.init_db()
    startups: list[dict] = []
    since_break = 0
    seen_names = {
        row["name"] for row in conn.execute("SELECT name FROM companies").fetchall()
    }

    async with async_playwright() as p:
        browser = None
        context = None
        page = None
        profile_dir: Path | None = None
        first_session = True
        current_industry: str | None = None

        async def start_session(
            industry: str | None,
            listing_page: int = 1,
            attempts: int = 3,
        ) -> None:
            nonlocal browser, context, page, profile_dir, first_session
            last_err: Exception | None = None
            start_url = startups_filter_url(url, industry, page=listing_page)
            for attempt in range(1, attempts + 1):
                try:
                    browser, context, page, profile_dir = await open_browser(
                        p, mode, cdp_url, start_url, logger
                    )
                    await warm_up_page(
                        page,
                        url,
                        pace,
                        logger,
                        first_session,
                        industry,
                        listing_page=listing_page,
                    )
                    first_session = False
                    return
                except Exception as e:
                    last_err = e
                    logger.error(
                        f"Session start failed (attempt {attempt}/{attempts}): {e}"
                    )
                    if context is not None:
                        await close_browser(
                            browser, context, mode, profile_dir, logger
                        )
                    browser, context, page, profile_dir = None, None, None, None
                    if attempt < attempts:
                        wait_s = 5 * attempt
                        logger.info(f"Retrying with a fresh Chrome profile in {wait_s}s...")
                        await asyncio.sleep(wait_s)
            assert last_err is not None
            raise last_err

        async def stop_session() -> None:
            nonlocal browser, context, page, profile_dir
            if context is not None:
                await close_browser(browser, context, mode, profile_dir, logger)
            browser, context, page, profile_dir = None, None, None, None

        async def goto_listing_page(industry: str, listing_page: int) -> None:
            """Open a specific results page, preferring in-session navigation."""
            if page is None:
                await start_session(industry, listing_page=listing_page)
            else:
                await apply_industry(
                    page, industry, pace, logger, url, listing_page=listing_page
                )
                await ensure_ready(page, logger)

        try:
            for industry in INDUSTRIES:
                if len(startups) >= effective_limit:
                    break

                current_industry = industry
                listing_page = industry_page(state, industry)
                print(f"Page {listing_page}", flush=True)
                logger.info(
                    f"Starting {industry} at saved listing page {listing_page}"
                )
                await goto_listing_page(industry, listing_page)

                previous_names = set()
                stagnant_pages = 0  # consecutive pages with 0 newly saved companies
                for scroll_round in range(40):
                    if len(startups) >= effective_limit:
                        break
                    if page is None:
                        await start_session(current_industry, listing_page=listing_page)

                    await ensure_ready(page, logger)
                    cards = await extract_cards(page)
                    print(f"Page {listing_page}", flush=True)
                    logger.info(
                        f"Page {listing_page} — {len(cards)} cards on {current_industry}"
                    )

                    current_names = {c["name"] for c in cards}
                    new_items = [c for c in cards if c["name"] not in seen_names]
                    logger.info(
                        f"Page {listing_page} — {len(new_items)} new / {len(cards)} total"
                    )

                    resumed_after_break = False
                    for item in new_items:
                        if len(startups) >= effective_limit:
                            break

                        database.insert_company(conn, item["name"], item.get("website") or "")
                        seen_names.add(item["name"])
                        startups.append(item)
                        since_break += 1
                        state["saved_today"] = int(state.get("saved_today", 0)) + 1
                        save_state(state)
                        site = item.get("website") or "(no website)"
                        logger.info(
                            f"[{len(startups)}/{effective_limit}] "
                            f"{item['name']} — {site} "
                            f"(today {state['saved_today']}/{daily_limit}, "
                            f"since break {since_break}/{break_every}, "
                            f"list page {listing_page})"
                        )

                        await human_sleep(
                            page,
                            pace,
                            "between_company_ms",
                            logger,
                            "pause between companies",
                        )

                        if len(startups) % 5 == 0:
                            announce(f"{len(startups)} companies saved", logger)

                        # Full browser close after every N companies — resume SAME page
                        if (
                            since_break >= break_every
                            and len(startups) < effective_limit
                        ):
                            set_industry_page(state, current_industry, listing_page)
                            await stop_session()
                            since_break = 0
                            await idle_break(
                                break_minutes,
                                logger,
                                f"rest after {break_every} companies",
                            )
                            await start_session(
                                current_industry, listing_page=listing_page
                            )
                            previous_names = set()
                            resumed_after_break = True
                            break

                    if resumed_after_break:
                        # Re-read the same listing page; skip already-saved names
                        continue
                    if page is None:
                        continue
                    if len(startups) >= effective_limit:
                        break

                    # End industry when listing is exhausted (empty or all duplicates)
                    if not new_items:
                        stagnant_pages += 1
                        logger.info(
                            f"Page {listing_page}: no new companies "
                            f"(stagnant {stagnant_pages}/2)"
                        )
                    else:
                        stagnant_pages = 0

                    if stagnant_pages >= 2:
                        logger.info(
                            f"No new companies on 2 consecutive pages — "
                            f"leaving {current_industry}"
                        )
                        set_industry_page(state, current_industry, 1)
                        break

                    await gentle_scroll(page, pace, logger)

                    next_btn = page.locator(
                        'button:has-text("Next"), a:has-text("Next")'
                    )
                    has_next = await next_btn.count() > 0
                    if not has_next:
                        logger.info(
                            f"No Next button for {current_industry} "
                            f"(page {listing_page}) — next industry."
                        )
                        set_industry_page(state, current_industry, 1)
                        break

                    advanced = False
                    try:
                        await move_mouse_casually(page, pace)
                        await next_btn.first.hover()
                        await human_sleep(
                            page,
                            pace,
                            "action_ms",
                            logger,
                            f"hover Next (page {listing_page})",
                        )
                        await next_btn.first.click(delay=random.randint(80, 200))
                        await human_sleep(
                            page,
                            pace,
                            "page_ms",
                            logger,
                            f"next page -> {listing_page + 1}",
                        )
                        await ensure_ready(page, logger)
                        listing_page += 1
                        set_industry_page(state, current_industry, listing_page)
                        previous_names = set()
                        advanced = True
                        print(f"Page {listing_page}", flush=True)
                        logger.info(
                            f"Advanced to listing page {listing_page} for {current_industry}"
                        )
                    except Exception as e:
                        logger.warning(f"Next click failed ({e}); trying URL page+1 once")

                    if not advanced:
                        next_page = listing_page + 1
                        try:
                            await apply_industry(
                                page,
                                current_industry,
                                pace,
                                logger,
                                url,
                                listing_page=next_page,
                            )
                            await ensure_ready(page, logger)
                            cards_after = await extract_cards(page)
                            names_after = {c["name"] for c in cards_after}
                            new_after = [
                                c for c in cards_after if c["name"] not in seen_names
                            ]
                            # Only accept URL advance if the page actually changed
                            # and isn't another empty/duplicate trap.
                            if cards_after and names_after != current_names and new_after:
                                listing_page = next_page
                                set_industry_page(
                                    state, current_industry, listing_page
                                )
                                previous_names = set()
                                stagnant_pages = 0
                                print(f"Page {listing_page}", flush=True)
                                logger.info(
                                    f"Advanced via URL to listing page {listing_page} "
                                    f"for {current_industry}"
                                )
                                continue
                        except Exception as e:
                            logger.warning(f"URL page advance failed: {e}")

                        logger.info(
                            f"No further real pages for {current_industry} "
                            f"(stopped at page {listing_page})."
                        )
                        set_industry_page(state, current_industry, 1)
                        break

                    previous_names = current_names

                if page is not None:
                    await human_sleep(
                        page,
                        pace,
                        "industry_ms",
                        logger,
                        f"cool-down after {industry}",
                    )

            announce(f"Done. Saved {len(startups)} companies.", logger)
            logger.info(
                f"Session finished: {len(startups)} new companies. "
                f"Daily total {state['saved_today']}/{daily_limit}."
            )
            logger.info("Next: run_extract_emails.bat (or python extract_wellfound_emails.py)")
        finally:
            if context is not None:
                await close_browser(browser, context, mode, profile_dir, logger)
            conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Human-paced Wellfound company scraper (emails are a separate script)."
    )
    parser.add_argument("--url", default="https://wellfound.com/startups")
    parser.add_argument("--limit", type=int, default=15)
    parser.add_argument("--daily-limit", type=int, default=100)
    parser.add_argument(
        "--mode",
        choices=("profile", "cdp"),
        default="profile",
        help="profile = recommended (clean full close/reopen). cdp = real Chrome.",
    )
    parser.add_argument("--cdp-url", default=CDP_URL_DEFAULT)
    parser.add_argument(
        "--pace",
        choices=tuple(PACE_PRESETS.keys()),
        default="glacial",
        help="Default glacial — you said you're not in a rush",
    )
    parser.add_argument(
        "--break-every",
        type=int,
        default=10,
        help="Close browser completely after this many new companies",
    )
    parser.add_argument(
        "--break-minutes",
        type=float,
        default=10.0,
        help="Minutes to stay fully closed between batches",
    )
    args = parser.parse_args()

    try:
        asyncio.run(
            scrape_wellfound(
                url=args.url,
                limit=args.limit,
                daily_limit=args.daily_limit,
                mode=args.mode,
                cdp_url=args.cdp_url,
                pace_name=args.pace,
                break_every=args.break_every,
                break_minutes=args.break_minutes,
            )
        )
    except KeyboardInterrupt:
        print("\nStopped by user. Progress saved in wellfound.db / scrape_state.json")
        sys.exit(0)


if __name__ == "__main__":
    main()
