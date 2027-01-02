# college_suite.py
import os
import re
import sys
import time
import random
try:
    import winsound   # Windows only; Mac uses afplay via ig_mac_firefox.beep()
except ImportError:
    winsound = None
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

import college_config
import college_config as _cc   # campaign poster settings (campaign.json -> "poster")
from college_config import (
    logger, LOG_DIR, SUITE_LOG, COLLEGES_CSV, RUN_SETTINGS_PATH, BROWSER_NAME, IS_MAC, BROWSER_KEY,
    IG_RECENT_POSTS_WINDOW, IG_MAX_POST_ATTEMPTS, IG_LIKE_BEFORE_COMMENT, IG_FOLLOW_PROFILE,
    COLLEGE_RECOMMENT_DAYS, COLLEGE_SKIP_RECHECK_DAYS, COLLEGE_NOT_FOUND_RECHECK_DAYS,
    BETWEEN_COLLEGES_DELAY, SKIPPED_COLLEGE_DELAY, IG_CAPTION_MAX_CHARS,
    IG_CONTEXT_COMMENTS_MAX, IG_CONTEXT_COMMENT_MAX_CHARS, IG_COMMENT_UI_PREFIXES,
    COMMENT_RECENT_VARIANTS_TO_AVOID, COMMENT_RECENT_STYLES_TO_AVOID, COMMENT_FOOTER,
    SENSITIVE_CAPTION_KEYWORDS, PREVIEW_SAMPLE_CAPTIONS, _ai_key_stats,
    increment_progress, log_current_progress, set_total_progress,
    CAMPAIGN_SHUFFLE, CAMPAIGN_NAME, CAMPAIGN_MODE, CAMPAIGN_FOOTER, CAMPAIGN_ID, CAMPAIGN_BRAND
)
from ig_human_pace import (   # shared/scripts/ig_human_pace.py: human-speed pacing + Instagram block guard
    InstagramBlocked, pace_action, click_pause, form_pause, scroll_pause, open_page, type_human,
    check_blocked, guard_start,
)
from college_utils import (
    get_browser_for_task, close_browser, human_delay, speak_text, send_report_email, load_colleges, block_handle,
    wait_for_human_check, ig_click_save_login_info, is_instagram_onetap_page, get_logged_in_username,
    HUMAN_CHECKS
)
from college_db import (
    init_comments_db, college_commented_recently, post_already_commented,
    get_recent_comment_bodies, get_recent_comment_styles, record_comment, record_college_skip,
    college_skipped_recently
)
from college_prompts import (
    log_ai_provider_config, generate_comment_variant, get_next_comment, mark_comment_posted,
    variants_used_count, variants_used_list, strip_footer, caption_matches, caption_has_text, pick_tagline,
    build_footer, is_serious_post
)


# ==================== INSTAGRAM HELPERS ====================

def _lane():
    """Account lane for the block-state file / log lines (brave+avast = PlacementHub, edge = Internsafar)."""
    return "internsafar" if BROWSER_KEY == "edge" else "placementhub"


def _beep():
    try:
        if sys.platform == "darwin":
            import ig_mac_firefox
            ig_mac_firefox.beep()
        elif winsound:
            winsound.Beep(800, 300)
            winsound.Beep(1200, 300)
    except Exception:
        pass

def ig_dismiss_popups(driver):
    """Dismiss Instagram notification / cookie / login popups ('Save your login info?' is accepted, not dismissed)."""
    if ig_click_save_login_info(driver, wait_seconds=10 if is_instagram_onetap_page(driver) else 0):
        return
    xpaths = [
        "//button[contains(text(), 'Not Now')]",
        "//button[contains(text(), 'Not now')]",
        "//button[contains(text(), 'Allow all cookies')]",
        "//button[contains(text(), 'Accept All')]",
        "//button[@aria-label='Close']",
    ]
    for xpath in xpaths:
        try:
            btn = driver.find_element(By.XPATH, xpath)
            if btn.is_displayed():
                click_pause()
                driver.execute_script("arguments[0].click();", btn)
                logger.info("  ✓ Dismissed IG popup")
                human_delay(1.0, 1.5)
        except Exception:
            pass


def ig_profile_unavailable(driver):
    """Return a skip reason if the profile is missing or private, else None."""
    try:
        body = (driver.find_element(By.TAG_NAME, "body").text or "").lower()
        if "sorry, this page isn't available" in body:
            return "profile not found"
        if any(x in body for x in ("this account is private", "this profile is private",
                                   "follow to see their photos and videos")):
            return "private account"
    except Exception:
        pass
    return None


def ig_comments_limited_on_post(driver):
    """True if Instagram shows that comments on this post are limited / turned off.
    Also True when the post shows no comment box AND no comment (speech bubble) icon at all - the owner turned
    comments off without any message (seen on reels, 2026-12-09)."""
    try:
        body = (driver.find_element(By.TAG_NAME, "body").text or "").lower()
    except Exception:
        return False
    markers = (
        "comments on this post have been limited",
        "comments on this post are limited",
        "comments on this post are turned off",
        "commenting on this post has been limited",
    )
    if any(m in body for m in markers):
        return True
    try:
        has_control = driver.execute_script("""
            const vis = e => e.getClientRects().length > 0;
            const box = [...document.querySelectorAll('textarea, [contenteditable=true]')].some(vis);
            const icon = [...document.querySelectorAll('svg[aria-label="Comment"], svg[aria-label="comment"]')].some(vis);
            return box || icon;""")
        if has_control is False:
            logger.info("  🔒 No comment box or comment icon on this post - comments are turned off")
            return True
    except Exception:
        pass
    return False


def ig_follow_profile(driver, handle: str) -> bool:
    """
    Click Follow on the open college profile if not already following / requested.
    Returns True if Follow was clicked.
    """
    try:
        status = driver.execute_script("""
            const nodes = Array.from(document.querySelectorAll('button, div[role="button"]'));
            let follow = null;
            for (const el of nodes) {
                if (!(el.offsetWidth || el.offsetHeight || el.getClientRects().length)) continue;
                const txt = (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                if (!txt || txt.length > 20) continue;
                if (txt === 'following' || txt === 'requested') return 'already';
                if ((txt === 'follow' || txt === 'follow back') && !follow) follow = el;
            }
            if (!follow) return 'missing';
            follow.setAttribute('data-college-follow-btn', '1');
            return 'found';
        """)
    except Exception as e:
        logger.warning(f"  ⚠️  Follow check failed on @{handle}: {e}")
        return False

    if status == "already":
        logger.info(f"  👤 @{handle} — already following / requested")
        return False
    if status != "found":
        logger.info(f"  👤 @{handle} — Follow button not found")
        return False

    try:
        btn = driver.find_element(By.CSS_SELECTOR, "[data-college-follow-btn='1']")
    except Exception:
        logger.info(f"  👤 @{handle} — Follow button not found")
        return False

    logger.info(f"  👤 Following @{handle}...")
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
        human_delay(0.8, 1.5)
        pace_action("follow")   # 60-150 s since the previous follow / like / comment
        try:
            btn.click()
        except Exception:
            driver.execute_script("arguments[0].click();", btn)
        human_delay(2.0, 3.5)
        check_blocked(driver, "after follow", _lane())
        ig_dismiss_popups(driver)
        logger.info(f"  ✓ Followed @{handle}")
        return True
    except Exception as e:
        logger.warning(f"  ⚠️  Could not click Follow on @{handle}: {e}")
        return False
    finally:
        try:
            driver.execute_script("""
                document.querySelectorAll('[data-college-follow-btn]').forEach(
                    el => el.removeAttribute('data-college-follow-btn'));
            """)
        except Exception:
            pass


def _parse_ig_count(raw: str):
    """'1,234' -> 1234, '1.2K' -> 1200, '3M' -> 3000000."""
    s = (raw or "").strip().replace(",", "").upper()
    mult = 1
    if s.endswith("K"):
        mult, s = 1_000, s[:-1]
    elif s.endswith("M"):
        mult, s = 1_000_000, s[:-1]
    try:
        return int(float(s) * mult)
    except ValueError:
        return None


def ig_profile_post_count(driver):
    """
    Read the post count shown on the profile (header text or og:description meta).
    Returns an int, 0 when Instagram shows the empty-profile placeholder, or None if unknown.
    """
    try:
        body = (driver.find_element(By.TAG_NAME, "body").text or "").lower()
        if "no posts yet" in body:
            return 0
        m = re.search(r"([\d][\d,\.]*[km]?)\s+posts?\b", body)
        if m:
            return _parse_ig_count(m.group(1))
    except Exception:
        pass
    try:
        meta = driver.find_element(By.XPATH, "//meta[@property='og:description' or @name='description']")
        m = re.search(r"([\d][\d,\.]*[KMkm]?)\s+Posts?\b", meta.get_attribute("content") or "")
        if m:
            return _parse_ig_count(m.group(1))
    except Exception:
        pass
    return None


def ig_is_already_liked(driver):
    """Return True if the current Instagram post is already liked (DOM selectors only)."""
    try:
        els = driver.find_elements(
            By.XPATH,
            "//*[@role='button' or local-name()='button'][.//svg[@aria-label='Unlike' and @height='24']]"
        )
        for el in els:
            if el.is_displayed():
                return True
    except Exception:
        pass

    try:
        for span in driver.find_elements(By.XPATH, "//span[@aria-label='Unlike']"):
            if span.is_displayed():
                return True
    except Exception:
        pass

    try:
        els = driver.execute_script("""
            let matched = [];
            let elements = document.querySelectorAll('button, div[role="button"], span');
            for (let el of elements) {
                let svgs = el.querySelectorAll('svg');
                for (let svg of svgs) {
                    let label = (svg.getAttribute('aria-label') || '').toLowerCase();
                    let height = svg.getAttribute('height') || '0';
                    if (label === 'unlike' && parseInt(height) > 20) matched.push(el);
                }
            }
            return matched;
        """)
        if els:
            for el in els:
                if el.is_displayed():
                    return True
    except Exception:
        pass

    return False


def ig_find_like_button(driver):
    """Find the visible Like button on the open Instagram post page."""
    try:
        btns = driver.find_elements(
            By.XPATH,
            "//*[@role='button' or local-name()='button'][.//svg[@aria-label='Like' and @height='24']]"
        )
        for btn in btns:
            if btn.is_displayed():
                return btn
    except Exception:
        pass

    try:
        for span in driver.find_elements(By.XPATH, "//span[@aria-label='Like']"):
            if span.is_displayed():
                return span
    except Exception:
        pass

    try:
        btns = driver.execute_script("""
            let matched = [];
            let docs = document.querySelectorAll('button[type="button"], div[role="button"]');
            for (let btn of docs) {
                let svgs = btn.querySelectorAll('svg');
                for (let svg of svgs) {
                    let ariaLabel = (svg.getAttribute('aria-label') || '').toLowerCase();
                    let height = svg.getAttribute('height') || '0';
                    if (ariaLabel === 'like' && parseInt(height) > 20) matched.push(btn);
                }
            }
            return matched;
        """)
        if btns:
            for btn in btns:
                if btn.is_displayed():
                    return btn
    except Exception:
        pass

    return None


def ig_like_current_post(driver, handle: str, post_n: int) -> bool:
    """Best-effort like of the open post. Returns True if the post ends up liked."""
    if ig_is_already_liked(driver):
        logger.info(f"  👍 @{handle} post #{post_n} already liked")
        return False
    like_btn = ig_find_like_button(driver)
    if not like_btn:
        logger.warning(f"  ⚠️  Like button not found on @{handle} post #{post_n}")
        return False
    logger.info(f"  👍 Clicking Like on @{handle} post #{post_n}...")
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", like_btn)
    human_delay(1.5, 2.5)
    pace_action("like")   # 60-150 s since the previous follow / like / comment
    try:
        like_btn.click()
    except Exception:
        driver.execute_script("arguments[0].click();", like_btn)
    human_delay(3.0, 5.0)
    check_blocked(driver, "after like", _lane())
    liked = ig_is_already_liked(driver)
    logger.info(f"  {'✅ Like confirmed' if liked else '⚠️ Like not confirmed'}")
    return liked


def ig_get_post_caption(driver) -> str:
    """Return the caption of the open post (caption h1, else the og:description / og:title meta), or ''."""
    try:
        for h1 in driver.find_elements(By.XPATH, "//article//h1 | //main//h1"):
            text = (h1.text or "").strip()
            if text:
                return text[:IG_CAPTION_MAX_CHARS]
    except Exception:
        pass
    # Meta format: '12 likes, 3 comments - handle on October 1, 2026: "caption"'
    try:
        for meta in driver.find_elements(By.XPATH, "//meta[@property='og:description' or @property='og:title']"):
            m = re.search(r':\s*"(.*)"', meta.get_attribute("content") or "", flags=re.S)
            if m and m.group(1).strip():
                return m.group(1).strip()[:IG_CAPTION_MAX_CHARS]
    except Exception:
        pass
    return ""


def ig_get_post_comments(driver, caption: str = "") -> list:
    """
    Return up to IG_CONTEXT_COMMENTS_MAX comment texts by other people on the open post (context for the AI).
    Usernames / hashtags (inside links), the caption, Instagram UI text and Internsafar comments are left out.
    """
    try:
        texts = driver.execute_script("""
            const root = document.querySelector('article') || document.querySelector('main') || document.body;
            const out = [];
            for (const s of root.querySelectorAll('span[dir="auto"]')) {
                if (s.closest('h1') || s.closest('a') || s.querySelector('span[dir="auto"]')) continue;
                const t = (s.innerText || '').trim();
                if (t && !out.includes(t)) out.push(t);
            }
            return out;
        """) or []
    except Exception as e:
        logger.debug(f"  ig_get_post_comments error: {e}")
        return []

    caption_lower = (caption or "").lower()
    comments = []
    for text in texts:
        text = re.sub(r"\s+", " ", text).strip()
        lower = text.lower()
        if len(text) < 3 or re.fullmatch(r"[\d,.]+[kmwdh]?|\d+\s*(likes?|weeks?|days?|hours?|minutes?)", lower):
            continue
        if lower.startswith(IG_COMMENT_UI_PREFIXES) or "internsafar" in lower or (CAMPAIGN_BRAND and CAMPAIGN_BRAND.lower() in lower):
            continue
        if "•" in text:   # reel audio credit ("Artist • Song"), not a comment
            continue
        if caption_lower and lower in caption_lower:
            continue
        comments.append(text[:IG_CONTEXT_COMMENT_MAX_CHARS])
        if len(comments) >= IG_CONTEXT_COMMENTS_MAX:
            break
    return comments


def ig_has_already_commented(driver, username: str) -> bool:
    """Return True if username has already commented on the current post."""
    if not username:
        return False
    try:
        driver.execute_script("window.scrollBy(0, 600);")
        scroll_pause()   # loads more comments = API read: 6-15 s
        author_links = driver.find_elements(
            By.XPATH,
            "//ul//li//a[contains(@href, '/" + username + "/') or "
            "normalize-space(text())='" + username + "']"
        )
        for link in author_links:
            href = (link.get_attribute("href") or "").lower().rstrip("/")
            text = (link.text or "").strip().lower()
            if href.endswith("/" + username.lower()) or text == username.lower():
                logger.info(f"  🔍 Already commented as @{username} — skipping")
                return True

        found = driver.execute_script(f"""
            const uname = '/{username.lower()}/';
            const links = Array.from(document.querySelectorAll('a[href]'));
            for (const a of links) {{
                const href = (a.getAttribute('href') || '').toLowerCase();
                if (href.includes(uname)) {{
                    let node = a.parentElement; let depth = 0;
                    while (node && depth < 8) {{
                        const tag = node.tagName.toLowerCase();
                        if (tag === 'li' || tag === 'ul') return true;
                        node = node.parentElement; depth++;
                    }}
                }}
            }}
            return false;
        """)
        if found:
            logger.info(f"  🔍 Already commented as @{username} (JS scan) — skipping")
            return True
    except Exception as e:
        logger.debug(f"  ig_has_already_commented error: {e}")
    return False


def _ig_find_comment_box(driver):
    """Find the Instagram comment textarea/contenteditable."""
    try:
        for box in driver.find_elements(
            By.XPATH,
            "//textarea[contains(@aria-label,'omment') or contains(@placeholder,'omment')]"
        ):
            if box.is_displayed():
                return box
    except Exception:
        pass
    try:
        for ta in driver.find_elements(By.TAG_NAME, "textarea"):
            if ta.is_displayed():
                return ta
    except Exception:
        pass
    try:
        for box in driver.find_elements(
            By.XPATH,
            "//div[@contenteditable='true' and contains(@aria-label,'omment')]"
        ):
            if box.is_displayed():
                return box
    except Exception:
        pass
    return None


def _ig_type_multiline(driver, text: str) -> bool:
    """
    Type text line by line — plain Enter submits an Instagram comment, so line breaks use Shift+Enter.
    Text goes in via CDP Input.insertText because ChromeDriver send_keys rejects emoji outside the BMP (👏 🌐 📩).
    The line text is inserted exactly once: a failed Shift+Enter only retries the keystroke (and falls back to a
    CDP newline), so a line — e.g. the salutation — can never be duplicated when the line-break keystroke throws.
    """
    if IS_MAC:
        # Firefox: geckodriver send_keys handles emoji, so no CDP Input.insertText (Chromium only). Key by key, 60-140 ms/key.
        box = _ig_find_comment_box(driver)
        if not box:
            return False
        try:
            driver.execute_script("arguments[0].focus();", box)
            type_human(box, text, refind=lambda: _ig_find_comment_box(driver))
            return True
        except Exception as e:
            logger.warning(f"  ⚠️  Could not type the comment: {e}")
            return False
    lines = text.split("\n")
    for i, line in enumerate(lines):
        # --- insert this line's text once (retried only if the insert itself fails) ---
        inserted = False
        for _ in range(2):
            box = _ig_find_comment_box(driver)
            if not box:
                return False
            try:
                driver.execute_script("arguments[0].focus();", box)
                if line:
                    driver.execute_cdp_cmd("Input.insertText", {"text": line})
                inserted = True
                break
            except Exception as e:
                logger.debug(f"  retrying line {i+1} insert: {e}")
                human_delay(0.5, 1.0)
        if not inserted:
            return False
        # --- line break: retry only the keystroke, never the text insert (prevents duplicated lines) ---
        if i < len(lines) - 1:
            broke = False
            for _ in range(3):
                box = _ig_find_comment_box(driver)
                if not box:
                    return False
                try:
                    box.send_keys(Keys.SHIFT + Keys.ENTER)
                    broke = True
                    break
                except Exception as e:
                    logger.debug(f"  retrying line break {i+1}: {e}")
                    human_delay(0.3, 0.6)
            if not broke:
                # last resort: insert a literal newline via CDP (inserts a newline char, does not submit)
                try:
                    driver.execute_cdp_cmd("Input.insertText", {"text": "\n"})
                except Exception:
                    pass
        human_delay(0.3, 0.9)
    return True


def _ig_box_text(driver):
    """What the comment box holds now (None when it cannot be read)."""
    box = _ig_find_comment_box(driver)
    if not box:
        return None
    try:
        return driver.execute_script("return arguments[0].value !== undefined ? arguments[0].value : arguments[0].innerText;", box)
    except Exception:
        return None


def _norm_comment(t: str) -> list[str]:
    return [" ".join(l.split()) for l in (t or "").replace("\r", "").split("\n")]


def _same_comment(typed: str, intended: str) -> bool:
    """Same lines (spaces at the line ends / doubled spaces ignored)."""
    return _norm_comment(typed) == _norm_comment(intended)


def _first_difference(typed: str, intended: str) -> str:
    a, b = _norm_comment(typed), _norm_comment(intended)
    for i in range(max(len(a), len(b))):
        x, y = (a[i] if i < len(a) else "<missing>"), (b[i] if i < len(b) else "<missing>")
        if x != y:
            return f"line {i + 1}: typed '{x[:70]}' instead of '{y[:70]}' ({len(a)} lines typed, {len(b)} intended)"
    return "no difference"


def _ig_clear_box(driver) -> bool:
    """Empty the comment box (select all + delete, key presses). True when it is empty."""
    box = _ig_find_comment_box(driver)
    if not box:
        return False
    try:
        mod = Keys.COMMAND if sys.platform == "darwin" else Keys.CONTROL
        box.send_keys(mod, "a")
        human_delay(0.4, 0.8)
        box.send_keys(Keys.BACKSPACE)
        human_delay(0.8, 1.2)
        return not (_ig_box_text(driver) or "").strip()
    except Exception:
        return False


def _ig_open_comment_box(driver):
    """Reels / some posts show the comment box only after the comment (speech bubble) icon is clicked."""
    box = _ig_find_comment_box(driver)
    if box:
        return box
    icon = driver.execute_script("""
        const s = [...document.querySelectorAll('svg[aria-label="Comment"], svg[aria-label="comment"]')]
                    .find(e => e.getClientRects().length);
        return s ? (s.closest('[role=button], button, a') || s) : null;""")
    if not icon:
        return None
    logger.info("  💭 Comment box hidden - clicking the comment icon")
    click_pause()
    try:
        driver.execute_script("arguments[0].click();", icon)
    except Exception:
        return None
    for _ in range(6):
        human_delay(1.0, 1.5)
        box = _ig_find_comment_box(driver)
        if box:
            return box
    return None


def ig_post_comment(driver, text: str, target_username: str, post_n: int) -> bool:
    """Post a (multi-line) comment on the current Instagram post. Returns True on success."""
    preview = text.split("\n", 1)[0][:80]
    logger.info(f"  💬 Posting comment '{preview}...' on @{target_username} post #{post_n}")

    box = _ig_open_comment_box(driver)
    if not box:
        logger.warning("  ⚠️  Comment box not found — skipping")
        return False

    try:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", box)
    except Exception:
        pass
    human_delay(0.8, 1.5)

    box = _ig_find_comment_box(driver)
    if not box:
        return False
    click_pause()
    try:
        box.click()
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", box)
        except Exception:
            pass
    human_delay(1.5, 2.5)

    if not _ig_type_multiline(driver, text):
        logger.warning("  ⚠️  Could not type the comment")
        return False
    form_pause()   # 3-7 s after the form step
    # 2027-01-01 (user): never post a garbled comment (line breaks / "WhatsApp: +91..." lost in the @mention list).
    # Read back the box; on a difference clear it and type once more; still different -> not posted.
    for attempt in (1, 2):
        typed = _ig_box_text(driver)
        if typed is None or _same_comment(typed, text):
            break
        logger.warning(f"  ⚠️  The comment box does not hold the intended text (try {attempt}): "
                       f"{_first_difference(typed, text)}")
        if attempt == 2 or not _ig_clear_box(driver):
            logger.warning("  ⛔ Comment NOT posted (the typed text was wrong) - box cleared, next college")
            _ig_clear_box(driver)
            return False
        human_delay(1.5, 2.5)
        if not _ig_type_multiline(driver, text):
            return False
        form_pause()

    posted = False
    try:
        post_btns = driver.find_elements(
            By.XPATH,
            "//button[normalize-space(text())='Post' or normalize-space(text())='post']"
            " | //div[@role='button' and "
            "(normalize-space(text())='Post' or normalize-space(text())='post')]"
        )
        for btn in post_btns:
            if btn.is_displayed():
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
                click_pause()
                driver.execute_script("arguments[0].click();", btn)
                posted = True
                logger.info("  ✓ Clicked Post button")
                break
    except Exception:
        pass

    if not posted:
        box = _ig_find_comment_box(driver)
        if box:
            try:
                box.send_keys(Keys.RETURN)
                posted = True
                logger.info("  ✓ Comment submitted via Enter")
            except Exception:
                return False

    logger.info(f"  ✅ Comment posted on @{target_username} post #{post_n}")
    logger.info("  ⏳ Staying on this screen for 5s")
    time.sleep(5)
    check_blocked(driver, "after comment", _lane())   # 'Try again later' / 'Action blocked' -> stop the run
    return True



MY_COMMENT_LINK_JS = """
const uname = arguments[0].toLowerCase(), snippet = arguments[1].toLowerCase();
const links = Array.from(document.querySelectorAll('a[href*="/c/"]'));
let best = '';
for (const a of links) {
  const href = a.getAttribute('href') || '';
  if (!/\\/(p|reel)\\/[^/]+\\/c\\/\\d+/.test(href)) continue;
  let node = a, ok = false;
  for (let d = 0; node && d < 10; d++, node = node.parentElement) {
    const t = (node.innerText || '').toLowerCase();
    if (t.includes(uname) && t.includes(snippet)) { ok = true; break; }
  }
  if (ok) { best = new URL(href, location.origin).href; break; }
}
return best;"""


def find_my_comment_url(driver, username: str, comment_text: str) -> str:
    """2026-12-26 (user): the direct link to the comment just posted (its timestamp link, '/p/<code>/c/<id>/').
    '' if Instagram does not show it yet."""
    if not username:
        return ""
    snippet = " ".join((comment_text or "").split())[:40]
    for _ in range(3):
        try:
            url = driver.execute_script(MY_COMMENT_LINK_JS, username, snippet) or ""
            if url:
                return url
        except Exception:
            pass
        time.sleep(3)
    return ""

def ig_post_poster_comment(driver, target_username: str, post_n: int) -> bool:
    """Second comment on the same post: the campaign poster image (campaign.json -> "poster"; nothing hard-coded).
    Uses the comment box's own photo/image attach control. If Instagram's web comment box has no such control,
    logs it and returns False - the text comment stays, the run continues."""
    if not (_cc.CAMPAIGN_POSTER_ENABLED and "comment" in _cc.CAMPAIGN_POSTER_TARGETS):
        return False
    pace_action("comment")                      # human speed: 60-150 s since the text comment
    box = _ig_find_comment_box(driver)
    if not box:
        logger.warning("  🖼  Poster: comment box not found — poster not posted")
        return False
    try:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", box)
        click_pause()
        box.click()
    except Exception:
        pass
    human_delay(1.5, 2.5)
    # 1) a file input in the comment form (photo/image comments)
    file_input = driver.execute_script("""
        const box = arguments[0];
        let f = box.closest('form') || box.parentElement;
        for (let i = 0; i < 6 && f; i++, f = f.parentElement) {
          const inp = [...f.querySelectorAll('input[type=file]')].find(e => !e.accept || /image/.test(e.accept));
          if (inp) return inp;
        }
        return null;""", box)
    if not file_input:
        # 2) a photo/image button next to the box that reveals the file input
        btn = driver.execute_script("""
            const box = arguments[0];
            let f = box.closest('form') || box.parentElement;
            for (let i = 0; i < 6 && f; i++, f = f.parentElement) {
              const b = [...f.querySelectorAll('[role=button], button, svg[aria-label]')].find(e =>
                  /photo|image|picture|media|gallery/i.test((e.getAttribute('aria-label') || '') + ' ' + (e.innerText || ''))
                  && !/gif|emoji|sticker/i.test(e.getAttribute('aria-label') || ''));
              if (b) return b.closest('[role=button], button') || b;
            }
            return null;""", box)
        if btn:
            click_pause()
            try:
                driver.execute_script("arguments[0].click();", btn)
            except Exception:
                pass
            human_delay(1.5, 2.5)
            file_input = driver.execute_script(
                "return [...document.querySelectorAll('input[type=file]')].find(e => !e.accept || /image/.test(e.accept)) || null;")
    if not file_input:
        logger.warning("  🖼  Poster: Instagram's web comment box has no photo/image option here — "
                       "poster NOT posted (text comment is in place)")
        return False
    try:
        file_input.send_keys(_cc.CAMPAIGN_POSTER_FILE)
    except Exception as e:
        logger.warning(f"  🖼  Poster: could not attach the image ({str(e).splitlines()[0][:80]})")
        return False
    logger.info(f"  🖼  Poster attached: {os.path.basename(_cc.CAMPAIGN_POSTER_FILE)}")
    form_pause()
    try:
        for b in driver.find_elements(By.XPATH, "//button[normalize-space(text())='Post'] | "
                                                "//div[@role='button' and normalize-space(text())='Post']"):
            if b.is_displayed():
                click_pause()
                driver.execute_script("arguments[0].click();", b)
                logger.info(f"  ✅ Poster comment posted on @{target_username} post #{post_n}")
                time.sleep(5)
                check_blocked(driver, "after poster comment", _lane())
                return True
    except Exception as e:
        logger.warning(f"  🖼  Poster: Post click failed ({str(e).splitlines()[0][:80]})")
    logger.warning("  🖼  Poster: Post button not found after attaching — poster NOT posted")
    return False


def ig_get_post_links(driver):
    """Return unique /p/ and /reel/ post URLs currently in the Instagram profile grid DOM.
    Only the profile's OWN posts: collab / shared posts published by another account
    (link /<other_user>/reel/...) are left out, so we never comment on someone else's post."""
    try:
        import re as _re
        m = _re.match(r"https?://(www\.)?instagram\.com/([^/?#]+)/?", driver.current_url or "")
        owner = (m.group(2).lower() if m else "")
        links = driver.find_elements(By.XPATH, "//a[contains(@href, '/p/') or contains(@href, '/reel/')]")
        seen, unique, foreign = set(), [], 0
        for link in links:
            href = link.get_attribute("href") or ""
            if not href or href in seen:
                continue
            seen.add(href)
            u = _re.match(r"https?://(www\.)?instagram\.com/([^/]+)/(p|reel)/", href)
            if u and owner and u.group(2).lower() != owner:
                foreign += 1                       # posted by another account
                continue
            unique.append(href)
        if foreign:
            logger.debug(f"  ignored {foreign} post(s) by other accounts in @{owner}'s grid")
        return unique
    except Exception:
        return []


def ig_load_recent_posts(driver, target_count: int):
    """Scroll the profile grid gently until target_count recent posts are collected (first-seen order)."""
    collected = []

    def _collect():
        for href in ig_get_post_links(driver):
            if href not in collected:
                collected.append(href)
        return len(collected)

    _collect()
    stale = 0
    for attempt in range(8):
        if len(collected) >= target_count:
            break
        prev = len(collected)
        px = random.randint(500, 900)
        driver.execute_script(f"window.scrollBy({{top: {px}, left: 0, behavior: 'smooth'}});")
        scroll_pause()   # grid scroll loads more posts = API read: 6-15 s (was 1.8-3.0)
        check_blocked(driver, "profile grid scroll", _lane())
        logger.info(f"  📜 Loading posts: {_collect()} collected (need {target_count})")
        stale = stale + 1 if len(collected) == prev else 0
        if stale >= 3:
            logger.info(f"  📜 No new posts after {stale} scrolls — end of grid")
            break
    return collected[:target_count]


def ig_comment_on_college_post(driver, conn, college: dict, post_url: str, post_n: int):
    """
    Open one college post, read its caption and other people's comments, optionally like it,
    then post a fresh comment written for it. Condolence / tribute posts are not commented on (another post is tried).
    Returns (liked, commented, comment_source, comment_style, comment_text, post_skip_reason).
    post_skip_reason is 'comments limited' when Instagram has limited comments on this post.
    """
    handle = college["handle"]
    open_page(driver, post_url, "post page", _lane())   # >= 6-15 s since the previous page load
    human_delay(5.0, 7.0)
    ig_dismiss_popups(driver)
    human_delay(2.0, 3.5)

    if ig_comments_limited_on_post(driver):
        logger.info(f"  🔒 Comments limited on @{handle} post #{post_n} — trying another post")
        return (False, False, "", "", "", "comments limited")

    if ig_has_already_commented(driver, college_config.IG_MY_USERNAME):
        logger.info(f"  💬 Already commented on @{handle} post #{post_n} — trying another post")
        return (False, False, "", "", "", "")

    caption = ig_get_post_caption(driver)
    logger.info(f"  📰 Caption: {caption[:150]}{'...' if len(caption) > 150 else ''}" if caption
                else "  📰 Caption: (not found)")
    other_comments = ig_get_post_comments(driver, caption)
    if other_comments:
        logger.info(f"  🗨️  {len(other_comments)} other comment(s) read for context: "
                    + " | ".join(c[:60] for c in other_comments[:4]) + (" | ..." if len(other_comments) > 4 else ""))
    if caption_matches(" ".join([caption] + other_comments), SENSITIVE_CAPTION_KEYWORDS):
        logger.info(f"  🕯️ Condolence / tribute post on @{handle} post #{post_n} — not commenting, trying another post")
        return (False, False, "", "", "", "")
    if (_cc.CAMPAIGN or {}).get("serious_posts_only"):          # 2026-12-27 user: Suneel campaign - serious posts only
        ok, why = is_serious_post(caption, other_comments)
        if not ok:
            logger.info(f"  🚫 Not a serious post on @{handle} post #{post_n} ({why}) — not commenting, trying another post")
            # 2026-12-27 user: a meme / fun post means the handle is run by students -> blocked for every campaign
            # (not for: no caption, tragedy, AI error)
            if re.search(r"meme|joke|fun\b|funny|comedy|prank|troll|relatable|gossip|romance|trend|casual|vibe",
                         why, re.I) and not re.search(r"death|tragedy|condolence|illness|AI check failed", why, re.I):
                block_handle(handle, why)
                return (False, False, "", "", "", "blocked")
            return (False, False, "", "", "", "")
        logger.info(f"  ✔ Serious post ({why})")

    context_caption = caption if caption_has_text(caption) else ""
    if not context_caption and not other_comments:
        logger.info(f"  🎬 No caption text or comments on @{handle} post #{post_n} (e.g. video only) — writing a generic comment")

    liked = False
    if IG_LIKE_BEFORE_COMMENT:
        liked = ig_like_current_post(driver, handle, post_n)
        human_delay(2.0, 4.0)

    comment_text, source, plan = get_next_comment(
        get_recent_comment_bodies(conn, COMMENT_RECENT_VARIANTS_TO_AVOID),
        context_caption,
        get_recent_comment_styles(conn, COMMENT_RECENT_STYLES_TO_AVOID),
        other_comments,
    )
    # 2026-12-30 (user): GPT Guru / Bizathon - also tag the college whose post we comment on (campaign.json
    # "tag_college_handle": true). Right after the existing @placementhubofficial tag, else on a new last line.
    if (_cc.CAMPAIGN or {}).get("tag_college_handle") and handle and f"@{handle}".lower() not in comment_text.lower():
        if comment_text.rstrip().endswith("@placementhubofficial"):
            comment_text = comment_text.rstrip() + f" @{handle}"
        else:
            comment_text = comment_text.rstrip() + f"\n@{handle}"
    logger.info(f"  📝 Comment (source: {source}, style: {plan['style_label']}):\n{comment_text}")

    if college_commented_recently(conn, handle, COLLEGE_RECOMMENT_DAYS):
        logger.info(f"  ⏭ @{handle} was just commented on by the other account — not commenting")
        return (liked, False, "", "", "", "")

    commented = False
    pace_action("comment")   # 60-150 s since the previous follow / like / comment
    second = str((_cc.CAMPAIGN or {}).get("second_comment") or "").strip()
    second_first = bool((_cc.CAMPAIGN or {}).get("second_comment_first"))
    try:
        if second and second_first:
            # 2026-12-23 (user): Instagram shows the newest comment on top - post the extra text first, so the main
            # campaign comment (posted 60-150 s later) is the one people see first
            if ig_post_comment(driver, second, handle, post_n):
                logger.info(f"  Extra comment posted first on @{handle} post #{post_n}")
                pace_action("comment")
            else:
                logger.warning(f"  Extra comment NOT posted on @{handle} post #{post_n} - posting the main comment anyway")
        commented = ig_post_comment(driver, comment_text, handle, post_n)
        if commented:
            ig_post_poster_comment(driver, handle, post_n)   # campaign poster as a second comment (if configured)
            if second and not second_first:   # campaign.json "second_comment" after the main comment
                pace_action("comment")
                if ig_post_comment(driver, second, handle, post_n):
                    logger.info(f"  Second comment posted on @{handle} post #{post_n}")
                else:
                    logger.warning(f"  Second comment NOT posted on @{handle} post #{post_n} (first comment stays)")
    except Exception as e:
        logger.warning(f"  ⚠️  Comment failed (non-fatal): {e}")

    if commented:
        mark_comment_posted()
        record_comment(conn, handle, college["college_name"], post_url, comment_text, source, plan["style"], caption)
        from college_db import record_sent_link
        record_sent_link("comment", college_config.IG_MY_USERNAME or BROWSER_KEY, handle, post_url)
        comment_url = find_my_comment_url(driver, college_config.IG_MY_USERNAME, comment_text)   # 2026-12-26
        if comment_url:
            from college_db import record_comment_url
            record_comment_url(conn, post_url, comment_url)
        logger.info(f"  🔗 Comment link: {comment_url or post_url}")
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, f"ig_college_comment_{handle}_p{post_n}.png"))
        except Exception:
            pass
        _beep()

    human_delay(2.0, 4.0)
    return (liked, commented, source, plan["style_label"], comment_text, "")


def ig_collect_college_posts(driver, conn, college: dict):
    """
    Load the profile's recent posts. Handles profiles that exist but have no posts:
    - post count 0 / 'No posts yet'  → recorded as a skip (re-checked after COLLEGE_SKIP_RECHECK_DAYS)
    - grid empty but count unknown/>0 → page reloaded once (grid may just be slow), not recorded
    Returns the list of post URLs (possibly empty).
    """
    handle = college["handle"]
    post_links = ig_load_recent_posts(driver, IG_RECENT_POSTS_WINDOW)
    if post_links:
        return post_links

    post_count = ig_profile_post_count(driver)
    if post_count == 0:
        logger.warning(f"  📭 @{handle} has no posts yet — skipping (re-check in {COLLEGE_SKIP_RECHECK_DAYS} days)")
        record_college_skip(conn, handle, college["college_name"], "no posts")
        return []

    logger.info(f"  🔄 No posts in grid (profile shows {post_count if post_count is not None else 'unknown'} posts) — reloading once...")
    open_page(driver, driver.current_url, "reload", _lane())
    human_delay(6.0, 9.0)
    ig_dismiss_popups(driver)
    post_links = ig_load_recent_posts(driver, IG_RECENT_POSTS_WINDOW)
    if post_links:
        return post_links

    if ig_profile_post_count(driver) == 0:
        logger.warning(f"  📭 @{handle} has no posts yet — skipping (re-check in {COLLEGE_SKIP_RECHECK_DAYS} days)")
        record_college_skip(conn, handle, college["college_name"], "no posts")
    else:
        logger.warning(f"  ⚠️  Posts on @{handle} did not load — skipping for this run only")
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, f"ig_college_no_grid_{handle}.png"))
        except Exception:
            pass
    return []


def run_task_college_comments(driver, conn, colleges):
    """
    Visit colleges in order: open the profile, pick one of its recent posts,
    like it (optional) and post an AI-varied Internsafar comment.
    Colleges with no posts / private / missing / no new posts are skipped and the next college is tried
    (they don't count toward any limit), until IG_COLLEGES_PER_RUN comments are posted, IG_MAX_COLLEGES_TO_VISIT
    colleges have had a comment attempt, or the list runs out. One comment per college per run. Returns summary_stats:
    {'liked', 'commented', 'skipped': {reason: count}, 'results': [{college, handle, status, post_url, source, style}]}.
    """
    logger.info("\n" + "=" * 60)
    logger.info("🎓 Instagram College Comments")
    logger.info("=" * 60)

    summary_stats = {"liked": 0, "commented": 0, "skipped": {}, "results": []}
    skipped = summary_stats["skipped"]   # reason -> count

    def _result(college, status, post_url="", source="", style=""):
        summary_stats["results"].append({
            "college": college["college_name"], "handle": college["handle"],
            "status": status, "post_url": post_url, "source": source, "style": style,
        })

    # 2026-12-21: no extra tab per run - use one tab and close the ones restored from earlier runs
    from college_utils import close_extra_tabs
    close_extra_tabs(driver, keep=1)
    human_delay(1.0, 2.0)

    try:
        logger.info("  🌐 Navigating to Instagram home to warm up session...")
        open_page(driver, "https://www.instagram.com/", "home", _lane())
        human_delay(5.0, 8.0)
        ig_dismiss_popups(driver)
        human_delay(2.0, 3.0)

        interacted_last = False   # liked / commented on the previous college → full wait before the next one
        attempted = 0             # colleges where a comment was attempted (skipped colleges are not counted)
        for idx, college in enumerate(colleges):
            handle = college["handle"]
            log_current_progress("College Loop")
            logger.info("-" * 50)
            logger.info(f"  [{idx+1}/{len(colleges)}] {college['college_name']} (@{handle})")

            if college_commented_recently(conn, handle, COLLEGE_RECOMMENT_DAYS):
                logger.info(f"  ⏭ @{handle} was commented on by the other account during this run — skipping")
                skipped["commented by other account"] = skipped.get("commented by other account", 0) + 1
                _result(college, "skipped — commented by other account")
                increment_progress(1)
                continue

            if idx > 0:
                wait_s = random.uniform(*(BETWEEN_COLLEGES_DELAY if interacted_last else SKIPPED_COLLEGE_DELAY))
                logger.info(f"  ⏳ Waiting {wait_s:.0f}s before next college...")
                time.sleep(wait_s)
            interacted_last = False

            open_page(driver, college["profile_url"], "college profile", _lane())
            human_delay(5.0, 7.0)
            if not wait_for_human_check(driver):
                logger.error("  ❌ Stopping run — Instagram human check not cleared")
                _result(college, "stopped — human check not cleared")
                break
            ig_dismiss_popups(driver)
            human_delay(2.0, 3.0)

            unavailable = ig_profile_unavailable(driver)
            if unavailable == "profile not found":
                logger.info(f"  🔄 @{handle} shows 'page isn't available' — reloading once to confirm...")
                open_page(driver, driver.current_url, "reload", _lane())
                human_delay(5.0, 7.0)
                unavailable = ig_profile_unavailable(driver)
            if unavailable:
                recheck_days = COLLEGE_NOT_FOUND_RECHECK_DAYS if unavailable == "profile not found" else COLLEGE_SKIP_RECHECK_DAYS
                logger.warning(f"  ⚠️  @{handle}: {unavailable} — skipping (re-check in {recheck_days} days)")
                record_college_skip(conn, handle, college["college_name"], unavailable)
                skipped[unavailable] = skipped.get(unavailable, 0) + 1
                _result(college, f"skipped — {unavailable}")
                increment_progress(1)
                continue

            if IG_FOLLOW_PROFILE:
                if ig_follow_profile(driver, handle):
                    interacted_last = True
                    human_delay(1.5, 3.0)

            post_links = ig_collect_college_posts(driver, conn, college)
            if not post_links:
                skipped["no posts"] = skipped.get("no posts", 0) + 1
                _result(college, "skipped — no posts")
                increment_progress(1)
                continue

            candidates = [(i, url) for i, url in enumerate(post_links) if not post_already_commented(conn, url)]
            if not candidates:
                logger.info(f"  ⏭ All {len(post_links)} recent post(s) on @{handle} already commented — skipping")
                skipped["no new posts"] = skipped.get("no new posts", 0) + 1
                _result(college, "skipped — no new posts")
                increment_progress(1)
                continue
            random.shuffle(candidates)
            candidates = candidates[:IG_MAX_POST_ATTEMPTS]

            comments_limited_hits = 0
            for attempt, (post_idx, post_url) in enumerate(candidates, start=1):
                if attempt > 1 and college_commented_recently(conn, handle, COLLEGE_RECOMMENT_DAYS):
                    skipped["commented by other account"] = skipped.get("commented by other account", 0) + 1
                    _result(college, "skipped — commented by other account")
                    break
                post_n = post_idx + 1
                logger.info(f"  🖼️  Post #{post_n} (attempt {attempt}/{len(candidates)}): {post_url}")
                liked, commented, source, style, comment_text_for_alert, post_skip = (
                    ig_comment_on_college_post(driver, conn, college, post_url, post_n)
                )
                interacted_last = interacted_last or liked or commented
                if liked:
                    summary_stats["liked"] += 1
                if post_skip == "blocked":                 # 2026-12-27: student-run handle - no more posts tried
                    skipped["blocked (student-run)"] = skipped.get("blocked (student-run)", 0) + 1
                    _result(college, "skipped — blocked (student-run handle)")
                    break
                if post_skip == "comments limited":
                    comments_limited_hits += 1
                    if comments_limited_hits >= 2:
                        logger.warning(
                            f"  🔒 @{handle}: comments limited on {comments_limited_hits} posts — "
                            f"recording status (will retry next cycle after Follow)"
                        )
                        record_college_skip(conn, handle, college["college_name"], "comments limited")
                        skipped["comments limited"] = skipped.get("comments limited", 0) + 1
                        _result(college, "skipped — comments limited")
                        break
                    continue
                if commented:
                    summary_stats["commented"] += 1
                    _result(college, "commented" + (" + liked" if liked else ""), post_url, source, style)
                    # On the very first comment of the cycle, email it for review
                    if summary_stats["commented"] == 1:
                        try:
                            _send_first_comment_alert(college, post_url, comment_text_for_alert)
                        except Exception as _alert_err:
                            logger.warning(f"  ⚠️  First-comment alert email failed: {_alert_err}")
                    break
            else:
                if comments_limited_hits >= 1:
                    logger.warning(
                        f"  🔒 @{handle}: comments limited and no commentable post left — "
                        f"recording status (will retry next cycle after Follow)"
                    )
                    record_college_skip(conn, handle, college["college_name"], "comments limited")
                    skipped["comments limited"] = skipped.get("comments limited", 0) + 1
                    _result(college, "skipped — comments limited")
                else:
                    logger.warning(f"  ⚠️  No comment posted on @{handle} after {len(candidates)} attempt(s)")
                    _result(college, f"failed — no comment after {len(candidates)} attempt(s)")

            increment_progress(1)
            attempted += 1
            if summary_stats["commented"] >= college_config.IG_COLLEGES_PER_RUN:
                logger.info(f"  🎯 Reached {summary_stats['commented']} comments — stopping run")
                break
            if attempted >= college_config.IG_MAX_COLLEGES_TO_VISIT:
                logger.warning(f"  🛑 Comment attempted on {attempted} colleges without reaching "
                               f"{college_config.IG_COLLEGES_PER_RUN} comments — stopping run")
                break
        else:
            if summary_stats["commented"] < college_config.IG_COLLEGES_PER_RUN:
                logger.warning(f"  ⚠️  No more colleges to try — {summary_stats['commented']} of "
                               f"{college_config.IG_COLLEGES_PER_RUN} comments posted. Add colleges to {COLLEGES_CSV}")

    except Exception as e:
        logger.error(f"  ❌ College comments task error: {e}")
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, "ig_college_error.png"))
        except Exception:
            pass

    logger.info(f"  🎓 College comments done — commented: {summary_stats['commented']}, liked: {summary_stats['liked']}")
    if skipped:
        logger.info("  ⏭ Skipped: " + ", ".join(f"{reason}: {n}" for reason, n in skipped.items()))
    return summary_stats


def build_summary(summary_stats, colleges_visited, login_status_msg):
    """Text banner for the log and the summary email (same layout as the job automations)."""
    ai_calls = sum(s.get('success', 0) + s.get('fail', 0) for s in _ai_key_stats.values())
    ai_fails = sum(s.get('fail', 0) for s in _ai_key_stats.values())
    ai_status = f"{ai_calls - ai_fails}/{ai_calls} Successful" if ai_calls else "Not Invoked"
    skipped_text = ", ".join(f"{reason}: {n}" for reason, n in summary_stats["skipped"].items()) or "none"
    style_counts = {}
    for style_label, _ in variants_used_list():
        style_counts[style_label] = style_counts.get(style_label, 0) + 1
    styles_text = ", ".join(f"{label}: {n}" for label, n in style_counts.items()) or "none"
    not_found = [f"@{r['handle']}" for r in summary_stats["results"] if r["status"] == "skipped — profile not found"]

    summary_banner = [
        "=" * 60,
        "       INSTAGRAM COLLEGE COMMENTS EXECUTION SUMMARY",
        "=" * 60,
        f" Browser                 : {BROWSER_NAME}",
        f" Login Status            : {login_status_msg}",
        f" Comment AI Usage        : {ai_status}",
        f" Captchas / Human Checks : {HUMAN_CHECKS['count']} (solved manually)",
        f" Input CSV               : {os.path.basename(COLLEGES_CSV)}",
        f" Target Comments / Run   : {college_config.IG_COLLEGES_PER_RUN}",
        f" Colleges Visited        : {colleges_visited}",
        f" Comments Posted         : {summary_stats['commented']}",
        f" Posts Liked             : {summary_stats['liked']}",
        f" Comment Variants Used   : {variants_used_count()}",
        f" Comment Styles Used     : {styles_text}",
        f" Colleges Skipped        : {skipped_text}",
        f" Handles Not Found       : {', '.join(not_found) or 'none'}  (fix in the input CSV)",
        "=" * 60,
    ]
    if summary_stats["results"]:
        summary_banner.append(" COLLEGE DETAILS:")
        for idx, item in enumerate(summary_stats["results"], 1):
            summary_banner.append(f"   {idx}. {item['college']} (@{item['handle']}) [{item['status']}]")
            if item["post_url"]:
                summary_banner.append(f"      Post: {item['post_url']}  (comment via {item['source']}, style: {item['style']})")
    else:
        summary_banner.append(" COLLEGE DETAILS: None this cycle")
    summary_banner.append("=" * 60)

    if variants_used_list():
        summary_banner.append(" COMMENT VARIANTS POSTED:")
        for idx, (style_label, body) in enumerate(variants_used_list(), 1):
            summary_banner.append(f"\n --- Variant {idx} ({style_label}) ---\n{body}")
        summary_banner.append("\n" + (CAMPAIGN_FOOTER if CAMPAIGN_ID != "internsafar" else COMMENT_FOOTER))
        summary_banner.append("=" * 60)
    return "\n".join(summary_banner)


def run_preview(conn, count=len(PREVIEW_SAMPLE_CAPTIONS)):
    """Generate a few comments for sample captions without opening the browser (check AI wording before a live run)."""
    logger.info("\n" + "=" * 60)
    logger.info(f"👀 PREVIEW: generating {count} comment(s) for sample captions — nothing will be posted")
    logger.info("=" * 60)
    recent = [strip_footer(c) for c in get_recent_comment_bodies(conn, COMMENT_RECENT_VARIANTS_TO_AVOID)]
    recent_styles = get_recent_comment_styles(conn, COMMENT_RECENT_STYLES_TO_AVOID)
    last_footer = ""
    for n in range(1, count + 1):
        caption = PREVIEW_SAMPLE_CAPTIONS[(n - 1) % len(PREVIEW_SAMPLE_CAPTIONS)]
        body, source, plan = generate_comment_variant(recent, caption if caption_has_text(caption) else "", recent_styles)
        recent.insert(0, body)
        recent_styles.insert(0, plan["style"])
        last_footer = CAMPAIGN_FOOTER if CAMPAIGN_ID != "internsafar" else build_footer(pick_tagline([last_footer]))
        logger.info(f"\n----- Variant {n} (source: {source}, style: {plan['style_label']}) -----\n"
                    f"Caption: {caption or '(none)'}\n\n{body}\n\n{last_footer}\n")
    return 0


# ==================== MAIN ====================


def _send_first_comment_alert(college: dict, post_url: str, comment_text: str = ""):
    """First comment of the run -> ntfy with the post link so the user can open and check it
    (the Windows version emailed it; on the Mac all Instagram alerts go to ntfy)."""
    import sys as _sys; from pathlib import Path as _P
    _sys.path.insert(0, str(next(p for p in _P(__file__).resolve().parents if p.name == "Claudes")))
    from ntfy_notifier import notify_progress
    acct = college_config.IG_MY_USERNAME or BROWSER_KEY
    return   # 2026-12-16 user: Telegram = actions for Sandeep or run status only; no per-comment alert
    notify_progress(f"Instagram: first comment of the run from @{acct}",
                    f"Account: @{acct} ({BROWSER_NAME})\nCampaign: {CAMPAIGN_NAME}\n"
                    f"College: {college.get('name') or college.get('college_name') or ''} (@{college.get('handle', '')})\n"
                    f"Post: {post_url}\n\n{(comment_text or '')[:200]}")

def main():
    logger.info("\n" + "=" * 60)
    logger.info(f"🚀 RUNNING: Instagram College Comments ({CAMPAIGN_NAME}) — {BROWSER_NAME}")
    logger.info("=" * 60)
    logger.info(f"  📝 Log file: {SUITE_LOG}")
    logger.info(f"  ⚙️  Settings: {RUN_SETTINGS_PATH}")

    import sys as _sys; from pathlib import Path as _P; _sys.path.insert(0, str(next(p for p in _P(__file__).resolve().parents if p.name == "Claudes")))
    try:
        from ntfy_notifier import notify_start, notify_done, notify_error, notify_progress
        notify_start(f"Instagram college comments started (@{college_config.IG_MY_USERNAME})",
                     f"Account: @{college_config.IG_MY_USERNAME} ({BROWSER_NAME})\nCampaign: {CAMPAIGN_NAME}\n"
                     f"Target: {college_config.IG_COLLEGES_PER_RUN} comments")
    except Exception:
        notify_start = notify_done = notify_error = notify_progress = lambda *a, **k: None
    if "--preview" not in sys.argv:
        if not guard_start(_lane()):   # a recent Instagram block (any lane) keeps every run stopped for 45 min
            return 3
        college_config.apply_daily_comments_increase()
    if "--max" in sys.argv:   # one-off cap for this run only (e.g. a test: --max 1); the settings file is not changed
        try:
            _n = max(1, int(sys.argv[sys.argv.index("--max") + 1]))
            college_config.IG_COLLEGES_PER_RUN = _n
            college_config.IG_MAX_COLLEGES_TO_VISIT = _n * 2
        except (IndexError, ValueError):
            logger.warning("  ⚠️  --max needs a number, e.g. --max 1 — ignored")
    logger.info(f"  ⚙️  Input CSV: {COLLEGES_CSV} | comments per run: {college_config.IG_COLLEGES_PER_RUN}")
    log_ai_provider_config()

    conn = init_comments_db()

    if "--preview" in sys.argv:
        return run_preview(conn)

    all_colleges = load_colleges(COLLEGES_CSV)
    colleges, recent_commented, recent_skipped = [], 0, 0
    for c in all_colleges:
        if college_commented_recently(conn, c["handle"], COLLEGE_RECOMMENT_DAYS):
            recent_commented += 1
        elif college_skipped_recently(
            conn, c["handle"], COLLEGE_SKIP_RECHECK_DAYS, COLLEGE_NOT_FOUND_RECHECK_DAYS,
        ):
            recent_skipped += 1
        else:
            colleges.append(c)
    if recent_commented:
        logger.info(f"  ⏭ Skipping {recent_commented} college(s) commented in the last {COLLEGE_RECOMMENT_DAYS} days")
    if recent_skipped:
        logger.info(f"  ⏭ Skipping {recent_skipped} college(s) with no posts / private (checked in the last "
                    f"{COLLEGE_SKIP_RECHECK_DAYS} days) / not found (last {COLLEGE_NOT_FOUND_RECHECK_DAYS} days)")
    if CAMPAIGN_SHUFFLE:
        random.shuffle(colleges)
    else:
        logger.info(f"  📋 Campaign '{CAMPAIGN_NAME}' — processing colleges in list order from the top (no shuffle)")

    if not colleges:
        logger.warning(f"  ⚠️  No colleges to process — add rows to {COLLEGES_CSV}")
        speak_text("College comments: no colleges to process.")
        return 0

    set_total_progress(len(colleges))
    log_current_progress()

    driver = get_browser_for_task()
    if not driver:
        logger.error(f"❌ Fatal: Could not launch or connect {BROWSER_NAME} for Instagram.")
        speak_text(f"College comments run failed. Could not connect to {BROWSER_NAME}.")
        notify_error(f"Instagram college comments FAILED (@{college_config.IG_MY_USERNAME})",
                     f"Account: @{college_config.IG_MY_USERNAME}\nCampaign: {CAMPAIGN_NAME}\n"
                     f"Could not open or connect to {BROWSER_NAME}; no comments posted.")
        return 1

    my_handle = get_logged_in_username(driver)
    login_status_msg = f"Logged in as @{my_handle}" if my_handle else "Logged in"
    if my_handle:
        college_config.IG_MY_USERNAME = my_handle
    elif not college_config.IG_MY_USERNAME:
        logger.warning("  ⚠️  Could not read the logged-in handle — earlier comments on a post are only "
                       "detected through the database this run")

    summary_stats = {"liked": 0, "commented": 0, "skipped": {}, "results": []}
    try:
        summary_stats = run_task_college_comments(driver, conn, colleges)
    except InstagramBlocked as e:
        logger.error(f"🛑 Instagram block ('{e}') — run stopped. No retry for 45 minutes.")
        speak_text("Instagram blocked the action. College comments stopped.")
        notify_error(f"Instagram college comments STOPPED: blocked (@{college_config.IG_MY_USERNAME})",
                     f"Account: @{college_config.IG_MY_USERNAME} ({BROWSER_NAME})\nCampaign: {CAMPAIGN_NAME}\n"
                     f"Instagram blocked the action ({e}). Run stopped; no Instagram activity for 45 minutes.")
        return 2
    finally:
        logger.info("🧹 Cleaning up and closing browser...")
        close_browser(driver)
        conn.close()

    colleges_visited = college_config._COMPLETED_TASKS
    summary_text = build_summary(summary_stats, colleges_visited, login_status_msg)
    logger.info("\n" + summary_text + "\n")
    send_report_email(summary_text, summary_stats["commented"], SUITE_LOG)
    speak_text(f"College comments finished. {summary_stats['commented']} comments posted.")
    acct = my_handle or college_config.IG_MY_USERNAME
    notify_done(f"Instagram college comments finished (@{acct}): {summary_stats['commented']} posted",
                f"@{acct}: {summary_stats['commented']} of {college_config.IG_COLLEGES_PER_RUN} comments posted.")   # status only
    return 0


if __name__ == "__main__":
    sys.exit(main())
