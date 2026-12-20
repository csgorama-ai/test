# Zhiring_tasks.py
import re
import time
import subprocess
from urllib.parse import quote

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from Zhiring_config import (
    logger, JS_FIND_POST_CARDS, JS_FIND_TEXT, JS_FIND_PERMALINK, JS_FIND_AUTHOR,
    JS_EXPAND_SEE_MORE, WAIT_FOR_POSTS_SECONDS, MAX_POSTS_TO_SCAN, MAX_SCROLL_ROUNDS,
    FEED_HIRING_HINTS, CV_ATTACHMENT_NAME, CV_PATH, LINKEDIN_CONTENT_SEARCH_URL,
    SEARCH_SORT_BY_LATEST, SEARCH_DATE_POSTED, SEARCH_MAX_POSTS_PER_PROFILE, AUTO_ADD_PROFILES
)
from Zhiring_db import (
    is_post_already_handled, already_applied_to_job, emailed_recently, record_application,
    record_processed_post, record_post_link, record_scanned_job_emails, update_scanned_job_title,
    get_post_key
)
from Zhiring_utils import (
    js, human_delay, scroll_down, _read_clipboard, beep_success, speak_text,
    is_fatal_driver_error, send_application_email, build_signature, add_profile_to_sources
)
from Zhiring_prompts import (
    extract_emails, extract_poster_name, judge_hiring_post, compose_application_email
)


# ==================== POSTS TAB ====================
def ensure_posts_tab_selected(driver) -> bool:
    """On /recent-activity/all/ the 'Posts' pill is normally selected; click it if it is not."""
    try:
        pills = driver.find_elements(By.XPATH,
            "//main//*[self::button or self::a][normalize-space(.)='Posts']")
        pills = [p for p in pills if p.is_displayed()]
        if not pills:
            logger.info("  ℹ️ 'Posts' pill not found — assuming the page already shows posts")
            return False
        pill = pills[0]
        selected = (
            (pill.get_attribute("aria-pressed") or "").lower() == "true"
            or (pill.get_attribute("aria-selected") or "").lower() == "true"
            or (pill.get_attribute("aria-current") or "").lower() in ("true", "page")
            or any(k in (pill.get_attribute("class") or "").lower() for k in ("selected", "active"))
        )
        if selected:
            logger.info("  ✓ 'Posts' tab already selected")
            return True
        logger.info("  🖱️ Clicking 'Posts' tab...")
        driver.execute_script("arguments[0].click();", pill)
        human_delay(2.5, 4.0)
        return True
    except Exception as e:
        logger.warning(f"  ⚠️ Could not verify 'Posts' tab: {e}")
        return False


# ==================== PERMALINK VIA "..." MENU ====================
# Texts of the menu items currently shown (logged when 'Copy link to post' is missing).
JS_VISIBLE_MENU_ITEMS = """
    const out = [];
    const sel = "[role='menuitem'], [role='menu'] li, .artdeco-dropdown__content--is-open li";
    for (const el of document.querySelectorAll(sel)) {
        if (el.offsetParent === null) continue;
        const t = (el.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 40);
        if (t && out.indexOf(t) === -1) out.push(t);
    }
    return out.slice(0, 12);
"""


def _close_open_menu(driver):
    try:
        driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
    except Exception:
        pass


def get_post_permalink_via_menu(driver, post) -> str:
    """Click (...) -> 'Copy link to post' -> return URL string."""
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", post)
        human_delay(0.8, 1.2)

        menu_btn = None
        for sel in [
            "button[aria-label*='control menu' i]", "button[aria-label*='More options' i]",
            "button[aria-label*='More actions' i]", "button[aria-label*='Open menu' i]",
            "button[aria-label*='ellipsis' i]", "[data-control-name='ellipsis']",
        ]:
            try:
                for btn in post.find_elements(By.CSS_SELECTOR, sel):
                    if btn.is_displayed() and "comment" not in (btn.get_attribute("aria-label") or "").lower():
                        menu_btn = btn
                        break
                if menu_btn:
                    break
            except Exception:
                continue
        if not menu_btn:
            return ""

        # Inject clipboard interceptor
        try:
            driver.execute_script("""
                window.__captured_link = '';
                try {
                    const origWrite = navigator.clipboard.writeText.bind(navigator.clipboard);
                    navigator.clipboard.writeText = function(text) {
                        window.__captured_link = text;
                        try { return origWrite(text); } catch(e) { return Promise.resolve(); }
                    };
                } catch(e) {}
            """)
        except Exception:
            pass

        driver.execute_script("arguments[0].click();", menu_btn)
        human_delay(1.5, 2.0)

        # The open menu lists "Copy link to post", but Selenium often treats that row as hidden.
        copy_clicked = bool(js(driver, r"""
            const norm = s => (s || '').replace(/\s+/g, ' ').trim().toLowerCase();
            const nodes = document.querySelectorAll(
                "[role='menuitem'], [role='menu'] li, .artdeco-dropdown__content--is-open li,"
                + " .artdeco-dropdown__content--is-open button, .artdeco-dropdown__content--is-open span"
            );
            for (const el of nodes) {
                const t = norm(el.innerText || el.getAttribute('aria-label'));
                if (t !== 'copy link to post') continue;
                (el.closest("[role='menuitem'], li, button, a") || el).click();
                return true;
            }
            return false;
        """))
        copy_btn = None
        try:
            # Ancestors match too; the deepest visible match comes last in document order.
            for c in driver.find_elements(By.XPATH,
                "//*[self::button or self::a or self::li or self::div[@role='menuitem'] or self::span]"
                "[contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                "'abcdefghijklmnopqrstuvwxyz'),'copy link to post')]"):
                if c.is_displayed():
                    copy_btn = c
        except Exception:
            pass
        if not copy_btn:
            try:
                for el in driver.find_elements(By.XPATH,
                    "//*[contains(translate(.,'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                    "'abcdefghijklmnopqrstuvwxyz'),'copy link')]"):
                    if el.is_displayed() and el.tag_name.lower() in ('button', 'a', 'span', 'li'):
                        copy_btn = el
                        break
            except Exception:
                pass

        permalink = ""
        if copy_clicked or copy_btn:
            if copy_btn and not copy_clicked:
                try:
                    subprocess.run(["powershell", "-Command", "Set-Clipboard -Value ' '"],
                                   capture_output=True, timeout=3)
                except Exception:
                    pass
                try:
                    driver.execute_script("arguments[0].click();", copy_btn)
                except Exception:
                    try:
                        copy_btn.click()
                    except Exception:
                        pass
            human_delay(1.5, 2.0)

            # Strategy 1: JS interceptor
            try:
                captured = driver.execute_script("return window.__captured_link || '';")
                if captured and ('linkedin.com' in captured or 'lnkd.in' in captured):
                    permalink = captured.split('?')[0]
                    logger.info(f"  🔗 Permalink (JS interceptor): {permalink[:90]}")
            except Exception:
                pass

            # Strategy 2: toast "View post" link
            if not permalink:
                try:
                    for tl in driver.find_elements(By.XPATH,
                        "//div[contains(@class,'artdeco-toast')]//a[contains(@href,'posts')"
                        " or contains(@href,'activity')]"
                        " | //a[contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                        "'abcdefghijklmnopqrstuvwxyz'),'view post')]"):
                        if tl.is_displayed():
                            href = tl.get_attribute('href') or ''
                            if 'linkedin.com' in href or 'lnkd.in' in href:
                                permalink = href.split('?')[0]
                                logger.info(f"  🔗 Permalink (toast): {permalink[:90]}")
                                break
                except Exception:
                    pass

            # Strategy 3: PowerShell clipboard
            if not permalink:
                clipped = _read_clipboard()
                if clipped and ('linkedin.com' in clipped or 'lnkd.in' in clipped):
                    permalink = clipped.split('?')[0]
                    logger.info(f"  🔗 Permalink (clipboard): {permalink[:90]}")
        else:
            items = js(driver, JS_VISIBLE_MENU_ITEMS) or []
            logger.info(f"  ⚠️ 'Copy link to post' not found in the menu (button "
                        f"'{(menu_btn.get_attribute('aria-label') or '')[:60]}'; visible items: "
                        f"{' | '.join(items)[:200] or 'none'})")

        _close_open_menu(driver)
        return permalink
    except Exception as e:
        logger.warning(f"  ⚠️  get_post_permalink_via_menu error: {e}")
        _close_open_menu(driver)
        return ""


# ==================== JOB TITLE FROM THE POST BODY ====================
# "We're hiring!" is the post headline, not the job title. The role is labeled
# inside the post (Role:, Position:, Job Title:). The post is read, then grep
# finds that label. AI runs only when grep cannot reject the role.
_EXCLUSIONS_PATH = r"E:\Claudes\LinkedIn_JobsAutomation\config\exclusion_keywords.json"
_INCLUSIONS_PATH = r"E:\Claudes\LinkedIn_JobsAutomation\config\common_keywords.json"
_GENAI_TITLE_TERMS = ("gen ai", "genai", "generative ai", "gen-ai")
_GENERIC_TITLE_RE = re.compile(
    r"^(?:we(?:'re| are)?\s+)?(?:now\s+)?hiring(?:\s+alert)?[!?.]*$"
    r"|^(?:job|hiring)\s+alert[!?.]*$"
    r"|^(?:join(?:\s+our|\s+the)?\s+team|we(?:'re| are)\s+joining)[!?.]*$"
    r"|^(?:exciting|great|new)\s+opportunit(?:y|ies)[!?.]*$"
    r"|^(?:open|multiple)\s+(?:roles?|positions?)[!?.]*$"
    r"|^(?:#\w+\s*)+$",
    re.I,
)
_exclusion_keywords = None
_inclusion_keywords = None

# Labeled role inside the post. The opening line ("We're hiring!") is not a match.
_TITLE_LABEL_RE = re.compile(
    r"(?im)(?:^|[^\w])(?:\d{1,2}\s*[\.\)]\s*)?"
    r"(?:job\s*title|job\s*role|position|designation|opening|vacancy|roles?)"
    r"\s*[:\-–—]{1,2}\s*"
    r"([^\n\r]{2,160})"
)
_NOT_JOB_TITLE_RE = re.compile(
    r"(?i)^(?:contract(?:\s*-?\s*to\s*-?\s*hire)?|c2h|c2c|w2|permanent|full[\s-]?time|part[\s-]?time|"
    r"remote|on[\s-]?site|hybrid|freelance|internship|intern|temporary|temp)(?:\s*\([^)]*\))?$"
)
_TITLE_TAIL_RE = re.compile(
    r"\s{2,}|(?:📍|💰|🏢|🏦|🎯|📧|✉|📌|🔹|▪️)|"
    r"(?:\b(?:location|locations|salary|experience|company|email|e-mail|work\s*mode|industry|"
    r"key\s*skills|notice|exp|skills)\b\s*[:\-–—])",
    re.I,
)


def _load_title_keywords() -> tuple[list[str], list[str]]:
    """Shared LinkedIn / Naukri exclusion and inclusion lists. Cached."""
    global _exclusion_keywords, _inclusion_keywords
    if _exclusion_keywords is not None:
        return _exclusion_keywords, _inclusion_keywords or []
    exclusions, inclusions = [], []
    try:
        import json
        with open(_EXCLUSIONS_PATH, "r", encoding="utf-8-sig") as f:
            exclusions = json.load(f).get("excluded_keywords", [])
    except Exception as e:
        logger.warning(f"  ⚠️ Could not load exclusion keywords ({_EXCLUSIONS_PATH}): {e}")
    try:
        import json
        with open(_INCLUSIONS_PATH, "r", encoding="utf-8-sig") as f:
            inclusions = json.load(f).get("included_keywords", [])
    except Exception as e:
        logger.warning(f"  ⚠️ Could not load inclusion keywords ({_INCLUSIONS_PATH}): {e}")
    _exclusion_keywords = [str(w).strip() for w in exclusions if str(w).strip()]
    _inclusion_keywords = [str(w).strip() for w in inclusions if str(w).strip()]
    logger.info(f"  📋 Title keywords loaded: {len(_exclusion_keywords)} exclusion(s), "
                f"{len(_inclusion_keywords)} inclusion(s)")
    return _exclusion_keywords, _inclusion_keywords


def _kw_matches(kw: str, text: str) -> bool:
    """Word-boundary match used by the LinkedIn / Naukri title gatekeeper."""
    if not kw or not text:
        return False
    kw_clean = kw.strip().lower()
    if not kw_clean:
        return False
    if kw_clean == "associate" and re.search(r"\bassociate\s+(?:director|vp|vice\s+president)\b", text, re.I):
        return False
    if kw_clean == "executive" and re.search(r"\bchief\s+executive\b", text, re.I):
        return False
    pattern = r"(?<![a-zA-Z0-9])" + re.escape(kw_clean) + r"(?![a-zA-Z0-9])"
    return bool(re.search(pattern, text.lower()))


def _clean_title_line(line: str) -> str:
    line = re.sub(r"\s+", " ", (line or "")).strip()
    line = re.sub(r"\s*(?:…|\.\.\.)?\s*more\s*$", "", line, flags=re.I).strip(" -–—|•:·")
    return line.strip()


def title_is_clear(line: str) -> bool:
    """True when a grepped value is a job title, not a banner or a sentence."""
    line = _clean_title_line(line)
    if len(line) < 3 or len(line) > 100:
        return False
    if len(re.sub(r"[^A-Za-z]", "", line)) < 3:
        return False
    words = line.split()
    if not words or len(words) > 14:
        return False
    if _GENERIC_TITLE_RE.match(line):
        return False
    if re.search(r"[.!?]", line) and len(words) > 10:
        return False
    return True


def _clean_grepped_title(raw: str) -> str:
    raw = _TITLE_TAIL_RE.split(raw or "", maxsplit=1)[0]
    raw = re.sub(r"\s+", " ", raw).strip(" -–—|:•·")
    return raw.strip()


_DESC_LABEL_RE = re.compile(
    r"(?is)(?:job\s*description|role\s*description|about\s+the\s+(?:role|job)|responsibilities)"
    r"\s*[:\-–—]\s*(.{20,})"
)


def brief_job_description(post_text: str, limit: int = 400) -> str:
    """Short job description from the post: the labeled description when present, otherwise the post text."""
    text = re.sub(r"\s+", " ", (post_text or "")).strip()
    match = _DESC_LABEL_RE.search(text)
    chunk = match.group(1).strip() if match else text
    if len(chunk) <= limit:
        return chunk
    cut = chunk[:limit].rsplit(" ", 1)[0].rstrip(".,; ")
    return (cut or chunk[:limit]).rstrip() + "…"


def save_scanned_job_emails(conn, post_text, emails, source, post_url="", dry_run=False):
    """Store each address once per job in the post. The same address is saved again for another job."""
    if dry_run or not emails:
        return 0
    titles = grepped_job_titles(post_text) or [""]
    desc = brief_job_description(post_text)
    saved = 0
    for title in titles:
        saved += record_scanned_job_emails(conn, post_url, post_text, emails, title, desc, source)
    if saved:
        shown = ", ".join(t[:80] for t in titles if t) or "(title not labeled)"
        logger.info(
            f"  💾 Saved {', '.join(emails)} for {len(titles)} job(s): {shown}"
            + (f" | {desc[:80]}" if desc else "")
        )
    return saved


def grepped_job_titles(post_text: str) -> list[str]:
    """Job titles labeled inside the post (Role / Position / Job Title). Headline is ignored."""
    found, seen = [], set()
    for match in _TITLE_LABEL_RE.finditer(post_text or ""):
        value = _clean_grepped_title(match.group(1))
        # A comma inside "( .NET, SQL )" is a skill list, not two job titles.
        if "(" in value or ")" in value:
            parts = [value]
        else:
            parts = re.split(r"\s*(?:,|;|\band\b)\s*", value, flags=re.I)
            if not (len(parts) > 1 and all(1 <= len(p.split()) <= 8 for p in parts if p.strip())):
                parts = [value]
        for part in parts:
            title = _clean_title_line(part)
            key = title.lower()
            if not title or key in seen or _NOT_JOB_TITLE_RE.match(title) or not title_is_clear(title):
                continue
            seen.add(key)
            found.append(title)
    return found


def post_title_exclusion(post_text: str) -> tuple[str, str]:
    """(exclusion keyword, job title) when every grepped role is excluded, else ('', '').

    No labeled role, an inclusion role, or a role on neither list returns ('', '')
    so the post is still sent to AI.
    """
    titles = grepped_job_titles(post_text)
    if not titles:
        return "", ""
    hit_kw, hit_title = "", ""
    for title in titles:
        excl = title_exclusion(title)
        if not excl:
            return "", ""
        if not hit_kw:
            hit_kw, hit_title = excl, title
    return hit_kw, hit_title


def title_exclusion(title: str) -> str:
    """Exclusion keyword for one clear job title, or ''.

    '' means this title is not a reason to skip AI: it is unclear, it matches an
    inclusion word, or it matches neither an exclusion nor an inclusion word.
    """
    line = _clean_title_line(title)
    if not title_is_clear(line):
        return ""
    low = line.lower()
    if any(term in low for term in _GENAI_TITLE_TERMS):
        return ""
    exclusions, inclusions = _load_title_keywords()
    # An included title is read even if a shorter exclusion word also appears
    # (for example "operations" inside "Head of Operations").
    if any(_kw_matches(inc, line) for inc in inclusions):
        return ""
    for excl in exclusions:
        if _kw_matches(excl, line):
            return excl.strip().lower()
    # Neither list: still read and process the post.
    return ""


# ==================== COLLECT POST LINKS FROM A SOURCE PAGE ====================
def _wait_for_post_cards(driver):
    start = time.time()
    while time.time() - start < WAIT_FOR_POSTS_SECONDS:
        cards = js(driver, JS_FIND_POST_CARDS) or []
        if cards:
            return cards
        scroll_down(driver, px=400)
        human_delay(1.0, 2.0)
    return []


def collect_post_links(driver, conn, source_url: str, is_feed: bool = False, max_posts: int = MAX_POSTS_TO_SCAN):
    """Open a profile activity page (or the home feed) and return up to max_posts NEW
    (not yet applied/evaluated) posts that contain an email ID as [(permalink, preview_text, author)].
    Cards without an email ID are skipped on the page itself (no link lookup, not opened, nothing recorded)."""
    logger.info(f"  🌐 Opening: {source_url}")
    driver.get(source_url)
    human_delay(4.0, 6.0)
    if not is_feed:
        ensure_posts_tab_selected(driver)

    if not _wait_for_post_cards(driver):
        logger.warning("  ⚠️ No posts found on the page")
        return []

    collected, seen_keys, idle_rounds, scanned, no_email, title_excluded = [], set(), 0, 0, 0, 0
    for round_no in range(MAX_SCROLL_ROUNDS + 1):
        cards = js(driver, JS_FIND_POST_CARDS) or []
        new_in_round = 0
        for card in cards:
            if len(collected) >= max_posts:
                break
            try:
                if js(driver, "return arguments[0].getAttribute('data-hpe-done');", card):
                    continue
                js(driver, "arguments[0].setAttribute('data-hpe-done', '1');", card)
                new_in_round += 1
                scanned += 1

                preview = _read_card_text(driver, card)
                excl, job_title = post_title_exclusion(preview)
                if excl:
                    title_excluded += 1
                    logger.info(f"  ⏭️ Job title '{job_title[:80]}' excluded ('{excl}') — not sent to AI")
                    continue
                if is_feed and not any(h in preview.lower() for h in FEED_HIRING_HINTS):
                    continue
                if not extract_emails(preview):
                    no_email += 1
                    continue

                permalink = get_post_permalink_via_menu(driver, card)
                if not permalink:
                    permalink = js(driver, JS_FIND_PERMALINK, card) or _permalink_from_card_html(driver, card)
                    if permalink:
                        logger.info(f"  🔗 Permalink (DOM fallback): {permalink[:90]}")
                if not permalink:
                    logger.info("  ⏭️ Could not get a link for this post — skipping")
                    continue
                key = get_post_key(permalink)
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                handled, why = is_post_already_handled(conn, permalink)
                if handled:
                    logger.info(f"  ⏭️ {why} — {preview[:60].replace(chr(10), ' ')}...")
                    continue
                author = (js(driver, JS_FIND_AUTHOR, card) or "").strip()
                collected.append((permalink, preview, author))
                logger.info(f"  📌 Post {len(collected)}/{max_posts}: {preview[:90].replace(chr(10), ' ')}...")
            except Exception as e:
                logger.warning(f"  ⚠️ Error reading post card: {e}")
                if is_fatal_driver_error(driver, e):
                    raise

        if len(collected) >= max_posts:
            break
        idle_rounds = idle_rounds + 1 if new_in_round == 0 else 0
        if idle_rounds >= 2:
            break
        if round_no < MAX_SCROLL_ROUNDS:
            scroll_down(driver)
            human_delay(1.5, 2.5)

    logger.info(f"  📋 Collected {len(collected)} new post link(s) with an email ID from {source_url} "
                f"({scanned} post(s) read, {title_excluded} skipped on title, "
                f"{no_email} without an email ID skipped)")
    return collected


# ==================== READ FULL POST ====================
_SOCIAL_BAR_RE = re.compile(r"\n\s*(\d[\d,]*\s+(reactions?|comments?|reposts?)|Like\s*\n\s*Comment|Like\s+Comment\s+Repost)", re.I)
_TEXT_URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"')\]]+|\blnkd\.in/[^\s<>\"')\]]+", re.I)

# Links in the post body that are job postings (LinkedIn Jobs, short links, or any
# external site). Profile / hashtag / company-page / post links are not job links.
JS_FIND_BODY_LINKS = """
    const element = arguments[0] || document.querySelector('main') || document.body;
    const out = [];
    for (const a of element.querySelectorAll('a[href]')) {
        const h = a.href || '';
        if (!h || out.indexOf(h) !== -1) continue;
        out.push(h);
    }
    return out;
"""


def find_job_links(driver, card, post_text: str) -> list[str]:
    """Job-posting links in the post: linkedin.com/jobs/..., lnkd.in/..., or non-LinkedIn URLs."""
    hrefs = list(js(driver, JS_FIND_BODY_LINKS, card) or []) if card is not None else []
    hrefs += _TEXT_URL_RE.findall(post_text or "")
    links = []
    for h in hrefs:
        low = h.lower().rstrip(".,;")
        if low.startswith("mailto:") or low.startswith("javascript:"):
            continue
        is_linkedin = "linkedin.com" in low
        is_job = (
            "/jobs/view" in low or "/jobs/collections" in low or "currentjobid=" in low
            or "lnkd.in/" in low
            or (not is_linkedin and (low.startswith("http") or low.startswith("www.")))
        )
        if is_linkedin and any(p in low for p in ("/in/", "/feed/hashtag", "/company/", "/posts/", "/feed/update", "/search/")) \
                and "/jobs/" not in low:
            is_job = False
        if is_job and low not in links:
            links.append(low)
    return links


def read_full_post(driver, permalink: str) -> tuple[str, list[str]]:
    """Open the post's own page, expand '…more' and return (post body text, job-posting links)."""
    driver.get(permalink)
    human_delay(4.0, 6.0)

    start, card = time.time(), None
    while time.time() - start < WAIT_FOR_POSTS_SECONDS:
        cards = js(driver, JS_FIND_POST_CARDS) or []
        if cards:
            card = cards[0]
            break
        human_delay(1.0, 1.5)

    if js(driver, JS_EXPAND_SEE_MORE, card):
        human_delay(1.0, 1.8)

    text = ((js(driver, JS_FIND_TEXT, card) if card else "") or "").strip()
    raw = js(driver, "const r = arguments[0] || document.querySelector('main') || document.body;"
                     " return (r.innerText || '').trim();", card) or ""
    m = _SOCIAL_BAR_RE.search(raw)
    if len(text) < 40:
        text = (raw[:m.start()] if m else raw[:4000]).strip()
    elif m and extract_emails(raw[:m.start()]) and not extract_emails(text):
        # The body selector caught only part of the post; the full card (cut before the comments) has the email.
        text = raw[:m.start()].strip()
    return text, find_job_links(driver, card, text)


# ==================== POST AUTHOR PROFILE ====================
_PROFILE_HREF_RE = re.compile(r"linkedin\.com/(in|company|school|showcase)/([^/?#]+)", re.I)
_POSTS_URL_SLUG_RE = re.compile(r"linkedin\.com/posts/([^_/?#]+)_", re.I)


def find_author_profile_url(driver, permalink: str) -> str:
    """linkedin.com/in/... URL of the author of the post open in the browser ('' for a company page).
    The first profile / company link of the post card is its header (author, or the person who reposted it)."""
    cards = js(driver, JS_FIND_POST_CARDS) or []
    for h in js(driver, JS_FIND_BODY_LINKS, cards[0] if cards else None) or []:
        m = _PROFILE_HREF_RE.search(h)
        if m:
            return f"https://www.linkedin.com/in/{m.group(2)}/" if m.group(1).lower() == "in" else ""
    m = _POSTS_URL_SLUG_RE.search(permalink or "")
    return f"https://www.linkedin.com/in/{m.group(1)}/" if m else ""


def save_author_profile(driver, permalink: str, poster_name: str, verdict: dict):
    """After an application: add the post author's profile to hiring_sources.json for future cycles."""
    try:
        url = find_author_profile_url(driver, permalink)
        if not url:
            logger.info("  👥 Post author is a company page or the profile link was not found — no profile added")
            return
        note = f"{verdict.get('job_title') or 'job'} @ {verdict.get('company') or '?'} ({permalink})"
        add_profile_to_sources(poster_name, url, note[:300])
    except Exception as e:
        logger.warning(f"  ⚠️ Could not save the post author's profile: {e}")


# ==================== PROCESS ONE POST ====================
def process_post(driver, conn, permalink: str, source: str, author: str = "",
                 dry_run: bool = False, test_recipient: str | None = None) -> dict:
    """Evaluate one post and send the application if it qualifies.
    Returns {'status': ..., 'reason': ..., ...}. status 'applied' means an email was sent."""
    result = {"post_url": permalink, "source": source, "status": "skipped", "reason": ""}
    record = (lambda *a, **k: None) if (dry_run or test_recipient) else record_processed_post

    post_text, job_links = read_full_post(driver, permalink)
    resolved = (driver.current_url or "").split("?")[0]
    if not get_post_key(permalink).isdigit() and get_post_key(resolved).isdigit():
        # Key the DB on the post's activity id; post_links maps the short link (lnkd.in/p/...) to it.
        logger.info(f"  🔗 Resolved link: {resolved[:90]}")
        if not (dry_run or test_recipient):
            record_post_link(conn, permalink, resolved)
        permalink = resolved
        result["post_url"] = permalink
    if len(post_text) < 40:
        result["reason"] = "could not read post text"
        logger.info(f"  ⏭️ {result['reason']}")
        return result
    logger.info(f"  📝 Post text ({len(post_text)} chars): {post_text[:200].replace(chr(10), ' ')}...")

    handled, why = is_post_already_handled(conn, permalink, post_text)
    if handled and not test_recipient:
        result.update(status="duplicate", reason=why)
        logger.info(f"  ⏭️ {why}")
        return result

    emails = extract_emails(post_text)
    if not emails:
        # Job-link posts are covered by the LinkedIn Jobs automation; just remember them.
        if job_links:
            result["reason"] = "job_link_only"
            logger.info(f"  ⏭️ No email ID — post links to a job posting ({job_links[0][:90]}) — ignoring")
            record(conn, permalink, post_text, source, "job_link_only", reason=" | ".join(job_links)[:500])
        else:
            result["reason"] = "no_email"
            logger.info("  ⏭️ No email ID in the post — ignoring")
            record(conn, permalink, post_text, source, "no_email")
        return result
    logger.info(f"  📧 Email(s) in post: {', '.join(emails)}")

    excl, job_title = post_title_exclusion(post_text)
    if excl:
        result.update(status="title_excluded", reason=f"title excluded: {excl}")
        logger.info(f"  ⏭️ Job title '{job_title[:80]}' excluded ('{excl}') — not sent to AI")
        record(conn, permalink, post_text, source, "title_excluded",
               reason=f"title excluded: {excl}", emails=emails, job_title=job_title)
        return result

    recent = [emailed_recently(conn, e) for e in emails] if not test_recipient else []
    if recent and all(dup for dup, _ in recent):
        result.update(status="cooldown", reason=recent[0][1])
        for _, why in recent:
            logger.info(f"  ⏭️ {why}")
        record(conn, permalink, post_text, source, "email_cooldown",
               reason=" | ".join(why for _, why in recent), emails=emails)
        return result

    verdict = judge_hiring_post(post_text, emails)
    if verdict is None:
        result["reason"] = "AI unavailable (will retry next cycle)"
        logger.warning(f"  ⚠️ {result['reason']}")
        return result
    result["verdict"] = verdict
    if not verdict["decision"]:
        result["reason"] = verdict["decision_reason"]
        detail = {
            "language_required": verdict.get("language_detail"),
            "location_or_permit_restricted": verdict.get("location_detail"),
        }.get(verdict["decision_reason"]) or verdict.get("relevance_reason", "")
        logger.info(f"  ⏭️ Rejected: {verdict['decision_reason']} — {detail[:200]}")
        record(conn, permalink, post_text, source, verdict["decision_reason"],
               reason=detail, emails=emails, job_title=verdict.get("job_title", ""))
        return result

    apply_email = verdict["apply_email"]
    dup, why = already_applied_to_job(conn, apply_email, verdict.get("job_title", ""))
    if dup and not test_recipient:
        result.update(status="duplicate", reason=why)
        logger.info(f"  ⏭️ {why}")
        record(conn, permalink, post_text, source, "duplicate_job", reason=why,
               emails=emails, job_title=verdict.get("job_title", ""))
        return result
    dup, why = emailed_recently(conn, apply_email)
    if dup and not test_recipient:
        result.update(status="cooldown", reason=why)
        logger.info(f"  ⏭️ {why}")
        record(conn, permalink, post_text, source, "email_cooldown", reason=why,
               emails=emails, job_title=verdict.get("job_title", ""))
        return result

    logger.info(f"  ✅ Relevant job: {verdict['job_title']} @ {verdict['company']} ({verdict['location']}) → {apply_email}")
    poster_name = extract_poster_name(post_text) or author
    logger.info(f"  👤 Post author: {poster_name or 'unknown'}")
    draft = compose_application_email(post_text, verdict, poster_name)
    if not draft:
        result["reason"] = "email composition failed (will retry next cycle)"
        logger.warning(f"  ⚠️ {result['reason']}")
        return result
    subject, body = draft

    logger.info("  " + "-" * 56)
    logger.info(f"  To      : {test_recipient or apply_email}" + (f"  (real recipient: {apply_email})" if test_recipient else ""))
    logger.info(f"  Subject : {subject}")
    logger.info(f"  Attach  : {CV_ATTACHMENT_NAME}")
    logger.info(f"  Body    :\n{body}\n\n{build_signature()}")
    logger.info("  " + "-" * 56)
    result.update(subject=subject, body=body, apply_email=apply_email)

    if dry_run:
        result.update(status="dry_run", reason="dry run — email not sent")
        logger.info("  🧪 DRY RUN — email not sent, nothing recorded")
        return result

    to_email = test_recipient or apply_email
    if not send_application_email(to_email, subject, body):
        result["reason"] = "send failed (will retry next cycle)"
        return result

    if test_recipient:
        result.update(status="test_sent", reason=f"test email sent to {test_recipient}")
        return result

    record_application(conn, permalink, post_text, source, poster_name or source, verdict, apply_email, subject, body, CV_PATH)
    result.update(status="applied", reason="email sent")
    if AUTO_ADD_PROFILES:
        save_author_profile(driver, permalink, poster_name, verdict)
    beep_success()
    speak_text(f"Applied for {verdict.get('job_title') or 'a job'} by email.")
    return result


# ==================== ONE SOURCE ====================
def run_source(driver, conn, source_name: str, source_url: str, is_feed: bool,
               dry_run: bool = False, max_applications: int = 1, deadline: float | None = None) -> list[dict]:
    """Scan one source; stop once max_applications have been sent (or dry-run drafted)
    or `deadline` (time.time()) passes."""
    logger.info("\n" + "=" * 60)
    logger.info(f"👤 SOURCE: {source_name}")
    logger.info("=" * 60)
    results, applied = [], 0
    links = collect_post_links(driver, conn, source_url, is_feed=is_feed)
    for idx, (permalink, preview, author) in enumerate(links, 1):
        if deadline and time.time() >= deadline:
            logger.info(f"  ⏱️ Time limit reached — {len(links) - idx + 1} collected post(s) not opened")
            break
        logger.info(f"\n  🔎 [{idx}/{len(links)}] Opening post: {permalink}")
        try:
            res = process_post(driver, conn, permalink, source_name, author or source_name, dry_run=dry_run)
        except Exception as e:
            logger.error(f"  ❌ Error processing post: {e}")
            if is_fatal_driver_error(driver, e):
                raise
            continue
        results.append(res)
        if res["status"] in ("applied", "dry_run"):
            applied += 1
            if applied >= max_applications:
                break
        human_delay(2.0, 4.0)
    return results


# ==================== KEYWORD SEARCH ====================
# Search results load more cards on scroll; some layouts need a "Show more results" click.
JS_CLICK_SHOW_MORE_RESULTS = """
    const root = document.querySelector('main') || document.body;
    for (const b of root.querySelectorAll('button')) {
        const t = (b.innerText || '').replace(/\\s+/g, ' ').trim().toLowerCase();
        if ((t === 'show more results' || t === 'see more results' || t === 'load more') && b.offsetParent !== null) {
            b.click();
            return true;
        }
    }
    return false;
"""


def build_search_url(term: str) -> str:
    """LinkedIn post-search URL for the term (newest first / date filter per hiring_search.json)."""
    url = f"{LINKEDIN_CONTENT_SEARCH_URL}?keywords={quote(term)}&origin=FACETED_SEARCH"
    if SEARCH_SORT_BY_LATEST:
        url += "&sortBy=" + quote('"date_posted"')
    if SEARCH_DATE_POSTED:
        url += "&datePosted=" + quote(f'"{SEARCH_DATE_POSTED}"')
    return url


def post_matches_term(post_text: str, term: str) -> bool:
    """True if every word of the search term appears in the post text (case-insensitive)."""
    low = (post_text or "").lower()
    words = [w.strip("\"'") for w in term.lower().split()]
    return all(w in low for w in words if w)


_URN_IN_HREF_RE = re.compile(r"urn(?:%3A|:)li(?:%3A|:)(activity|ugcPost)(?:%3A|:)(\d{10,25})", re.I)


def _permalink_from_hrefs(driver, card) -> str:
    """Search cards (e.g. group posts) may carry the post urn only inside a link's query string."""
    for h in js(driver, JS_FIND_BODY_LINKS, card) or []:
        m = _URN_IN_HREF_RE.search(h)
        if m:
            return f"https://www.linkedin.com/feed/update/urn:li:{m.group(1)}:{m.group(2)}"
    return ""


def _permalink_from_card_html(driver, card) -> str:
    """Last resort: the post urn anywhere in the card's markup (data attributes, tracking data, links)."""
    m = _URN_IN_HREF_RE.search(js(driver, "return arguments[0].outerHTML || '';", card) or "")
    return f"https://www.linkedin.com/feed/update/urn:li:{m.group(1)}:{m.group(2)}" if m else ""


def _read_card_text(driver, card) -> str:
    """Expand '…more' inside a search-result card and return its post text (cut before the social bar)."""
    if js(driver, JS_EXPAND_SEE_MORE, card):
        human_delay(0.6, 1.2)
    text = (js(driver, JS_FIND_TEXT, card) or "").strip()
    raw = (js(driver, "return (arguments[0].innerText || '').trim();", card) or "")
    m = _SOCIAL_BAR_RE.search(raw)
    raw = (raw[:m.start()] if m else raw[:4000]).strip()
    if len(text) < 40 or (extract_emails(raw) and not extract_emails(text)):
        text = raw
    return text


def _poster_profile_key(driver, card) -> str:
    """LinkedIn /in/ slug of the post author, or the visible name when the profile link is missing."""
    for href in js(driver, JS_FIND_BODY_LINKS, card) or []:
        match = _PROFILE_HREF_RE.search(href or "")
        if match and match.group(1).lower() == "in":
            return match.group(2).strip().lower()
    return (js(driver, JS_FIND_AUTHOR, card) or "").strip().lower()


def _profile_post_cap_reached(profile_counts, profile_key, announced) -> bool:
    """True once this cycle has already analyzed SEARCH_MAX_POSTS_PER_PROFILE posts from this profile."""
    if not profile_key or SEARCH_MAX_POSTS_PER_PROFILE <= 0:
        return False
    if profile_counts.get(profile_key, 0) < SEARCH_MAX_POSTS_PER_PROFILE:
        return False
    if profile_key not in announced:
        announced.add(profile_key)
        logger.info(
            f"  ⏭️ Profile '{profile_key}' already had {SEARCH_MAX_POSTS_PER_PROFILE} posts analyzed "
            f"this cycle — skipping the rest"
        )
    return True


def _cheap_permalink(driver, card) -> str:
    """Permalink already present in the card markup. Does not open the post menu."""
    return (js(driver, JS_FIND_PERMALINK, card) or _permalink_from_hrefs(driver, card)
            or _permalink_from_card_html(driver, card) or "")


def iter_search_candidates(driver, conn, search_url: str, term: str, stats: dict, deadline: float,
                           dry_run: bool = False, profile_counts=None, profile_cap_logged=None):
    """Open a post-search results page and keep scrolling until `deadline` (time.time()), yielding
    NEW posts whose text contains the term AND an email ID, as (permalink, post_text, author).
    Any scanned card that contains an email is saved (address, title, short description) even when
    the post is not opened and no application is sent. Cards without an email are not recorded.
    Counters are kept in `stats`. The caller must be back on the results tab before asking for the next post."""
    logger.info(f"  🌐 Opening: {search_url}")
    driver.get(search_url)
    human_delay(4.0, 6.0)

    if not _wait_for_post_cards(driver):
        logger.warning("  ⚠️ No posts found on the search results page")
        return

    started, seen_keys, idle_rounds = time.time(), set(), 0
    profile_counts = profile_counts if profile_counts is not None else {}
    profile_cap_logged = profile_cap_logged if profile_cap_logged is not None else set()
    while time.time() < deadline:
        cards = js(driver, JS_FIND_POST_CARDS) or []
        # Only cards not read yet (the page keeps every loaded card, so this list grows while scrolling).
        fresh = (js(driver, "return arguments[0].filter(c => !c.getAttribute('data-hpe-done'));", cards) or []) if cards else []
        for card in fresh:
            if time.time() >= deadline:
                break
            try:
                if js(driver, "return arguments[0].getAttribute('data-hpe-done');", card):
                    continue
                js(driver, "arguments[0].setAttribute('data-hpe-done', '1');", card)
                profile_key = _poster_profile_key(driver, card)
                if _profile_post_cap_reached(profile_counts, profile_key, profile_cap_logged):
                    stats["profile_capped"] += 1
                    continue
                if profile_key:
                    profile_counts[profile_key] = profile_counts.get(profile_key, 0) + 1
                stats["scanned"] += 1
                if stats["scanned"] % 25 == 0:
                    logger.info(f"  ⏱️ {stats['scanned']} results read, {(time.time() - started) / 60:.1f} min elapsed")

                text = _read_card_text(driver, card)
                emails = extract_emails(text)
                if emails:
                    save_scanned_job_emails(
                        conn, text, emails, f"search: {term}", _cheap_permalink(driver, card), dry_run=dry_run
                    )
                excl, job_title = post_title_exclusion(text)
                if excl:
                    stats["title_excluded"] += 1
                    logger.info(f"  ⏭️ Job title '{job_title[:80]}' excluded ('{excl}') — not sent to AI")
                    continue
                preview = text[:90].replace(chr(10), ' ')
                if not post_matches_term(text, term):
                    stats["no_term"] += 1
                    continue
                if not emails:
                    stats["no_email"] += 1
                    continue
                logger.info(f"  📧 Card {stats['scanned']}: email(s) {', '.join(emails)} — {preview}...")

                permalink = get_post_permalink_via_menu(driver, card)
                if not permalink:
                    # The control menu sometimes renders empty on the first click.
                    human_delay(1.0, 1.5)
                    permalink = get_post_permalink_via_menu(driver, card)
                if not permalink:
                    permalink = _cheap_permalink(driver, card)
                    if permalink:
                        logger.info(f"  🔗 Permalink (DOM fallback): {permalink[:90]}")
                if permalink and emails:
                    save_scanned_job_emails(conn, text, emails, f"search: {term}", permalink, dry_run=dry_run)
                if not permalink:
                    stats["no_link"] += 1
                    logger.info("  ⏭️ Could not get a link for this post — skipping")
                    continue
                key = get_post_key(permalink)
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                handled, why = is_post_already_handled(conn, permalink, text)
                if handled:
                    stats["duplicate"] += 1
                    logger.info(f"  ⏭️ {why} — {preview[:60]}...")
                    continue
                author = (js(driver, JS_FIND_AUTHOR, card) or "").strip()
                yield permalink, text, author
            except Exception as e:
                logger.warning(f"  ⚠️ Error reading search result card: {e}")
                if is_fatal_driver_error(driver, e):
                    raise

        if time.time() >= deadline:
            logger.info(f"  ⏱️ Time limit reached after {stats['scanned']} results")
            break
        idle_rounds = idle_rounds + 1 if not fresh else 0
        if idle_rounds >= 3:
            logger.info("  ℹ️ No more search results are loading")
            break
        if js(driver, JS_CLICK_SHOW_MORE_RESULTS):
            logger.info("  🖱️ Clicked 'Show more results'")
        if cards:
            js(driver, "arguments[0].scrollIntoView({block:'end'});", cards[-1])
        scroll_down(driver)
        human_delay(1.5, 2.5)


def _back_to_results_tab(driver, results_tab):
    """Close the post tab (if one is open) and switch back to the search results tab."""
    try:
        if driver.current_window_handle != results_tab:
            driver.close()
    except Exception:
        pass
    try:
        driver.switch_to.window(results_tab)
    except Exception as e:
        logger.warning(f"  ⚠️ Could not switch back to the search results tab: {e}")


def run_search(driver, conn, term: str, deadline: float, dry_run: bool = False,
               max_applications: int = 1, profile_counts=None, profile_cap_logged=None) -> list[dict]:
    """Search posts for one term; open each new post that gives an email ID in a separate tab and
    process it, until max_applications are sent (or dry-run drafted) or `deadline` (time.time()) passes."""
    source_name = f"search: {term}"
    logger.info("\n" + "=" * 60)
    logger.info(f"🔍 SEARCH: {term}")
    logger.info("=" * 60)
    stats = {"scanned": 0, "no_term": 0, "no_email": 0, "no_link": 0, "duplicate": 0,
             "title_excluded": 0, "opened": 0, "profile_capped": 0}
    results, applied, started = [], 0, time.time()
    results_tab = driver.current_window_handle
    for permalink, post_text, author in iter_search_candidates(
            driver, conn, build_search_url(term), term, stats, deadline, dry_run=dry_run,
            profile_counts=profile_counts, profile_cap_logged=profile_cap_logged):
        stats["opened"] += 1
        logger.info(f"\n  🔎 [post {stats['opened']} | result {stats['scanned']} | "
                    f"{(time.time() - started) / 60:.1f} min] Opening in a new tab: {permalink}")
        res = None
        try:
            driver.switch_to.new_window("tab")
            res = process_post(driver, conn, permalink, source_name, author, dry_run=dry_run)
        except Exception as e:
            logger.error(f"  ❌ Error processing post: {e}")
            if is_fatal_driver_error(driver, e):
                raise
        finally:
            _back_to_results_tab(driver, results_tab)
        if res:
            results.append(res)
            verdict = res.get("verdict") or {}
            if verdict.get("job_title") and not dry_run:
                update_scanned_job_title(conn, res.get("post_url") or permalink, verdict.get("job_title", ""))
            if res["status"] in ("applied", "dry_run"):
                applied += 1
                if applied >= max_applications:
                    break
        human_delay(2.0, 4.0)

    logger.info(f"  📋 Search '{term}': read {stats['scanned']} result(s) in {(time.time() - started) / 60:.1f} min — "
                f"{stats['title_excluded']} skipped on title, "
                f"{stats['no_email']} without an email ID, "
                f"{stats['no_term']} without '{term}', {stats['no_link']} without a link, "
                f"{stats['duplicate']} already handled, {stats['profile_capped']} skipped (profile already had "
                f"{SEARCH_MAX_POSTS_PER_PROFILE} posts), {stats['opened']} opened and judged, {applied} applied")
    return results


# ==================== LIKED POSTS (REACTIONS) ====================
# Each search cycle reviews the next few recent likes that are not already in the DB.
# Path: Me → (under Manage) Posts and Activity → More → Reactions.
LIKED_REACTIONS_SOURCE = "liked reactions"
REACTIONS_FALLBACK_URL = "https://www.linkedin.com/in/me/recent-activity/reactions/"

JS_CLICK_ME = r"""
    const header = document.querySelector('header') || document.body;
    const norm = el => ((el.getAttribute('aria-label') || '') + ' ' + (el.innerText || ''))
        .replace(/\s+/g, ' ').trim().toLowerCase();
    const buttons = Array.from(header.querySelectorAll('button, a, [role="button"]'));
    for (const el of buttons) {
        if (el.offsetParent === null) continue;
        const t = norm(el);
        if (t === 'me' || t.startsWith('me ') || (t.endsWith(' me') && t.length < 24)) {
            el.click();
            return t.slice(0, 40);
        }
    }
    const photo = header.querySelector(
        'img.global-nav__me-photo, .global-nav__me-photo, button.global-nav__primary-link--me'
    );
    if (photo) {
        const btn = photo.closest('button, a') || photo;
        btn.click();
        return 'me-photo';
    }
    return '';
"""

JS_CLICK_POSTS_AND_ACTIVITY = r"""
    const norm = el => (el.innerText || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().toLowerCase();
    const nodes = document.querySelectorAll('a, button, [role="menuitem"], [role="link"]');
    for (const el of nodes) {
        if (el.offsetParent === null) continue;
        const t = norm(el);
        if (t.length > 80) continue;
        if (t.includes('posts') && t.includes('activity')) {
            (el.closest('a, button, [role="menuitem"]') || el).click();
            return t;
        }
    }
    return '';
"""

JS_CLICK_MANAGE = r"""
    const norm = el => (el.innerText || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().toLowerCase();
    const nodes = document.querySelectorAll('a, button, [role="menuitem"], [role="button"]');
    for (const el of nodes) {
        if (el.offsetParent === null) continue;
        if (norm(el) === 'manage') {
            (el.closest('a, button, [role="menuitem"]') || el).click();
            return 'manage';
        }
    }
    return '';
"""

JS_CLICK_MORE_FILTER = r"""
    const root = document.querySelector('main') || document.body;
    const nodes = root.querySelectorAll('button, a, [role="button"]');
    for (const el of nodes) {
        if (el.offsetParent === null) continue;
        const t = (el.innerText || '').replace(/\s+/g, ' ').trim().toLowerCase();
        const a = (el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().toLowerCase();
        if (t !== 'more' && a !== 'more') continue;
        let p = el.parentElement, bar = false;
        for (let i = 0; i < 6 && p; i++) {
            const pt = (p.innerText || '').replace(/\s+/g, ' ').toLowerCase();
            if (pt.length < 400 && pt.includes('posts') && (pt.includes('comments') || pt.includes('videos') || pt.includes('images'))) {
                bar = true;
                break;
            }
            p = p.parentElement;
        }
        if (!bar) continue;
        el.click();
        return 'more';
    }
    return '';
"""

JS_CLICK_REACTIONS = r"""
    const open = document.querySelector(
        '[role="menu"], .artdeco-dropdown__content--is-open, .artdeco-dropdown__content--visible'
    );
    const root = open || document.querySelector('main') || document.body;
    const nodes = root.querySelectorAll('a, button, [role="menuitem"], li');
    for (const el of nodes) {
        if (el.offsetParent === null) continue;
        const t = (el.innerText || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().toLowerCase();
        const href = (el.getAttribute('href') || '');
        if (t === 'reactions' || href.toLowerCase().includes('/recent-activity/reactions')) {
            (el.closest('a, button, [role="menuitem"]') || el).click();
            return t || 'reactions';
        }
    }
    return '';
"""


def _wait_js_click(driver, script, what: str, timeout: float = 8.0) -> bool:
    """Poll until `script` clicks a control and returns a non-empty label."""
    end = time.time() + timeout
    while time.time() < end:
        clicked = js(driver, script) or ""
        if clicked:
            logger.info(f"  🖱️ {what}: {clicked}")
            return True
        time.sleep(0.4)
    logger.info(f"  ⚠️ Could not click {what}")
    return False


def _on_login_wall(driver) -> bool:
    cur = (driver.current_url or "").lower()
    return any(x in cur for x in ("login", "authwall", "signup", "checkpoint"))


def _open_reactions_fallback(driver) -> bool:
    logger.warning(f"  ⚠️ Menu path did not reach Reactions — opening {REACTIONS_FALLBACK_URL}")
    driver.get(REACTIONS_FALLBACK_URL)
    human_delay(4.0, 6.0)
    if _on_login_wall(driver):
        logger.error("  ❌ Not logged in")
        return False
    return "reactions" in (driver.current_url or "").lower()


def open_my_reactions(driver) -> bool:
    """Me → Manage → Posts and Activity → More → Reactions. Falls back to the reactions URL."""
    logger.info("  🌐 Liked posts: Me → Manage → Posts and Activity → More → Reactions")
    if "linkedin.com" not in (driver.current_url or ""):
        driver.get("https://www.linkedin.com/feed/")
        human_delay(3.0, 5.0)
    if _on_login_wall(driver):
        logger.error("  ❌ Not logged in")
        return False

    if not _wait_js_click(driver, JS_CLICK_ME, "Me"):
        return _open_reactions_fallback(driver)
    human_delay(1.0, 1.8)
    if not _wait_js_click(driver, JS_CLICK_POSTS_AND_ACTIVITY, "Posts and Activity (under Manage)", timeout=4.0):
        _wait_js_click(driver, JS_CLICK_MANAGE, "Manage", timeout=2.0)
        human_delay(0.6, 1.0)
        if not _wait_js_click(driver, JS_CLICK_POSTS_AND_ACTIVITY, "Posts and Activity (under Manage)", timeout=4.0):
            return _open_reactions_fallback(driver)
    human_delay(3.0, 5.0)
    if _on_login_wall(driver):
        logger.error("  ❌ Not logged in")
        return False

    opened_more = _wait_js_click(driver, JS_CLICK_MORE_FILTER, "More", timeout=6.0)
    if opened_more:
        human_delay(0.8, 1.4)
    if not _wait_js_click(driver, JS_CLICK_REACTIONS, "Reactions", timeout=6.0):
        return _open_reactions_fallback(driver)
    human_delay(3.0, 5.0)
    if "reactions" not in (driver.current_url or "").lower():
        return _open_reactions_fallback(driver)
    logger.info(f"  ✓ Reactions page: {driver.current_url.split('?')[0]}")
    return True


def _liked_card_permalink(driver, card) -> str:
    permalink = (js(driver, JS_FIND_PERMALINK, card) or _permalink_from_hrefs(driver, card)
                 or _permalink_from_card_html(driver, card))
    if permalink:
        return permalink.split("?")[0]
    permalink = get_post_permalink_via_menu(driver, card)
    return permalink.split("?")[0] if permalink else ""


def run_liked_reactions(driver, conn, deadline: float, dry_run: bool = False,
                        max_applications: int = 1, per_cycle: int = 3,
                        profile_counts=None, profile_cap_logged=None) -> list[dict]:
    """Review the next `per_cycle` recent likes that are not already in the database.
    The post is read and the job title is grepped from inside it. An excluded role is
    saved and not sent to AI. Every other opened post is saved by process_post.
    A relevant hiring post with an email is applied to, up to max_applications."""
    logger.info("\n" + "=" * 60)
    logger.info(f"👍 LIKED POSTS: next {per_cycle} recent reaction(s) not yet reviewed")
    logger.info("=" * 60)
    if per_cycle <= 0:
        return []
    if not open_my_reactions(driver):
        logger.warning("  ⚠️ Could not open the Reactions page — skipping liked posts this cycle")
        return []
    if not _wait_for_post_cards(driver):
        logger.warning("  ⚠️ No liked posts found on the Reactions page")
        return []

    picked, seen_keys, idle_rounds, scanned, reviewed = [], set(), 0, 0, 0
    profile_counts = profile_counts if profile_counts is not None else {}
    profile_cap_logged = profile_cap_logged if profile_cap_logged is not None else set()
    while reviewed < per_cycle and time.time() < deadline and idle_rounds < 4:
        cards = js(driver, JS_FIND_POST_CARDS) or []
        fresh = (js(driver, "return arguments[0].filter(c => !c.getAttribute('data-hpe-done'));", cards) or []) if cards else []
        if not fresh:
            idle_rounds += 1
            if cards:
                js(driver, "arguments[0].scrollIntoView({block:'end'});", cards[-1])
            scroll_down(driver)
            human_delay(1.2, 2.0)
            continue
        idle_rounds = 0
        for card in fresh:
            if reviewed >= per_cycle or time.time() >= deadline:
                break
            try:
                if js(driver, "return arguments[0].getAttribute('data-hpe-done');", card):
                    continue
                js(driver, "arguments[0].setAttribute('data-hpe-done', '1');", card)
                scanned += 1
                if scanned % 25 == 0:
                    logger.info(f"  ⏱️ {scanned} reactions read, {reviewed} new like(s) selected")
                permalink = _liked_card_permalink(driver, card)
                if not permalink:
                    logger.info(f"  ⏭️ Liked post {scanned}: no link — skipping")
                    continue
                key = get_post_key(permalink)
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                handled, why = is_post_already_handled(conn, permalink)
                if handled:
                    preview = (js(driver, "return ((arguments[0].innerText || '').trim()).slice(0, 80);", card) or "").replace(chr(10), " ")
                    logger.info(f"  ⏭️ Already reviewed ({why}) — {preview[:80]}...")
                    continue
                profile_key = _poster_profile_key(driver, card)
                if _profile_post_cap_reached(profile_counts, profile_key, profile_cap_logged):
                    continue
                if profile_key:
                    profile_counts[profile_key] = profile_counts.get(profile_key, 0) + 1
                text = _read_card_text(driver, card)
                excl, job_title = post_title_exclusion(text)
                preview = (job_title or text[:80]).replace(chr(10), " ")
                if excl:
                    reviewed += 1
                    if not dry_run:
                        record_processed_post(conn, permalink, text, LIKED_REACTIONS_SOURCE, "title_excluded",
                                              reason=f"title excluded: {excl}", job_title=job_title)
                    logger.info(f"  ⏭️ Like {reviewed}/{per_cycle}: job title '{job_title[:80]}' has '{excl}' — not sent to AI")
                    continue
                author = (js(driver, JS_FIND_AUTHOR, card) or "").strip()
                picked.append((permalink, author, preview))
                reviewed += 1
                logger.info(f"  📌 Like {reviewed}/{per_cycle} to review: {preview[:80]}...")
            except Exception as e:
                logger.warning(f"  ⚠️ Error reading a liked post: {e}")
                if is_fatal_driver_error(driver, e):
                    raise

    title_skipped = reviewed - len(picked)
    if not picked:
        if title_skipped:
            logger.info(f"  📋 Liked posts: scanned {scanned} reaction(s), {title_skipped} rejected on title, none opened")
        else:
            logger.info(f"  ℹ️ No new likes to review ({scanned} reaction(s) already in the database or without a link)")
        return []

    results, applied, reactions_tab = [], 0, driver.current_window_handle
    for idx, (permalink, author, preview) in enumerate(picked, 1):
        if time.time() >= deadline:
            logger.info(f"  ⏱️ Time limit reached — {len(picked) - idx + 1} liked post(s) left for the next cycle")
            break
        logger.info(f"\n  🔎 [{idx}/{len(picked)}] Opening liked post: {permalink}")
        res = None
        try:
            driver.switch_to.new_window("tab")
            res = process_post(driver, conn, permalink, LIKED_REACTIONS_SOURCE, author, dry_run=dry_run)
        except Exception as e:
            logger.error(f"  ❌ Error processing liked post: {e}")
            if is_fatal_driver_error(driver, e):
                raise
        finally:
            _back_to_results_tab(driver, reactions_tab)
        if not res:
            continue
        if res.get("reason") == "could not read post text" and not dry_run:
            record_processed_post(conn, res.get("post_url") or permalink, "", LIKED_REACTIONS_SOURCE, "unreadable",
                                  reason=res["reason"])
            logger.info("  💾 Saved unreadable liked post so it is not opened again")
        results.append(res)
        if res["status"] in ("applied", "dry_run"):
            applied += 1
            if applied >= max_applications:
                logger.info(f"  ✅ Application limit reached while reviewing likes "
                            f"({len(picked) - idx} liked post(s) left for the next cycle)")
                break
        human_delay(2.0, 4.0)

    logger.info(f"  📋 Liked posts: scanned {scanned} reaction(s), {title_skipped} rejected on title, "
                f"reviewed {len(results)}, applied {applied}")
    return results
