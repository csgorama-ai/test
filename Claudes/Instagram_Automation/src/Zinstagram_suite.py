# Zinstagram_suite.py
import os
import sys
import re
import time
import json
import random
try:
    import winsound   # Windows only; Mac uses afplay via ig_mac_firefox.beep()
except ImportError:
    winsound = None
from pathlib import Path

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

import Zinstagram_config
from Zinstagram_config import (
    logger, LOG_DIR, SUITE_LOG, VISUAL_POST_AVAILABLE, IG_COMMENT_TEXT,
    IG_HEART_EMPTY_PNG, IG_HEART_FILLED_PNG, IG_MY_USERNAME, IG_PROFILES_PER_RUN,
    IG_TARGET_PROFILES, IG_TARGET_LIKES_PER_RUN, IG_MAX_POST_ATTEMPTS,
    increment_progress, log_current_progress, set_total_progress
)
from ig_human_pace import (   # shared/scripts/ig_human_pace.py: human-speed pacing + Instagram block guard
    InstagramBlocked, pace_action, click_pause, form_pause, scroll_pause, open_page, type_human,
    check_blocked, guard_start,
)
from Zinstagram_utils import (
    get_browser_for_task, close_browser, human_delay, speak_text, send_report_email,
    send_first_comment_email
)
from instagram_db import init_comments_db, post_already_commented, record_comment, commented_count as db_commented_count

if VISUAL_POST_AVAILABLE:
    import pyautogui


# ==================== AI COMMENT GENERATION ====================
# Reuses the same HeyRoute + NVIDIA NIM key pool as the College Comments project.
# No reinvention: the key paths and calling convention are identical.

_claudes = next((p for p in Path(__file__).resolve().parents if p.name == "Claudes"), None)
if _claudes:
    sys.path.insert(0, str(_claudes))
    sys.path.insert(0, str(_claudes / "scripts"))

_HEYROUTE_KEY_PATH = str(_claudes / "nvidia_keys" / "heyroute.json") if _claudes else ""
_HEYROUTE_KEY = None

def _load_heyroute_key():
    global _HEYROUTE_KEY
    try:
        with open(_HEYROUTE_KEY_PATH, "r", encoding="utf-8-sig") as f:
            d = json.load(f)
        api_key = (d.get("api_key") or "").strip()
        base_url = (d.get("base_url") or "").strip()
        model    = (d.get("model")   or "").strip()
        if api_key and base_url and model:
            _HEYROUTE_KEY = {"api_key": api_key, "base_url": base_url, "model": model}
    except Exception as e:
        logger.warning(f"  ⚠️  HeyRoute key not loaded: {e}")

_load_heyroute_key()


def ig_get_post_caption(driver, max_chars: int = 600) -> str:
    """Return the caption of the currently open Instagram post, or ''."""
    try:
        for h1 in driver.find_elements(By.XPATH, "//article//h1 | //main//h1"):
            text = (h1.text or "").strip()
            if text:
                return text[:max_chars]
    except Exception:
        pass
    try:
        for meta in driver.find_elements(
            By.XPATH, "//meta[@property='og:description' or @property='og:title']"
        ):
            m = re.search(r':\s*"(.*)"', meta.get_attribute("content") or "", flags=re.S)
            if m and m.group(1).strip():
                return m.group(1).strip()[:max_chars]
    except Exception:
        pass
    return ""


def generate_ig_ai_comment(caption: str) -> str:
    """
    Generate a short, warm, contextual AI comment (1–3 sentences, 15–60 words)
    for an Instagram post. Uses HeyRoute first; falls back to NVIDIA NIM.
    Returns '' if all AI calls fail (caller should skip the second comment).
    """
    caption_block = f'\n\nPost caption:\n"""{caption.strip()}"""' if (caption or "").strip() else ""
    prompt = (
        "Write one short, warm Instagram comment (1 to 3 sentences, 15 to 60 words) "
        "that responds naturally and specifically to the post. "
        "Sound like a genuine, thoughtful person — not a bot. "
        "No emojis, no hashtags, no @mentions, no brand names, no URLs. "
        "Plain text only. Output ONLY the comment, nothing else."
        + caption_block
    )

    # Try HeyRoute first
    if _HEYROUTE_KEY:
        try:
            import httpx
            from openai import OpenAI
            client = OpenAI(
                api_key=_HEYROUTE_KEY["api_key"],
                base_url=_HEYROUTE_KEY["base_url"],
                timeout=httpx.Timeout(60, connect=10.0),
                max_retries=1,
            )
            response = client.chat.completions.create(
                model=_HEYROUTE_KEY["model"],
                messages=[{"role": "user", "content": prompt}],
                max_tokens=150,
                temperature=0.85,
            )
            text = (response.choices[0].message.content or "").strip().strip('"\'""` \n\r')
            if text:
                logger.info(f"  🤖 AI comment via HeyRoute: {text[:80]}...")
                return text
        except Exception as e:
            logger.warning(f"  ⚠️  HeyRoute AI comment failed: {e} — trying NVIDIA NIM")

    # Fallback: NVIDIA NIM key pool
    try:
        from nvidia_llm import nvidia_chat
        text, key_id = nvidia_chat(prompt, log_fn=logger.info, max_tokens=150, temperature=0.85)
        text = (text or "").strip().strip('"\'""` \n\r')
        if text:
            logger.info(f"  🤖 AI comment via NVIDIA ({key_id}): {text[:80]}...")
            return text
    except Exception as e:
        logger.warning(f"  ⚠️  NVIDIA NIM AI comment also failed: {e}")

    return ""


# ==================== INSTAGRAM HELPERS ====================

IG_LANE = "jain35"   # account name for the block-state file / log lines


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
    """Dismiss Instagram notification / cookie / login popups."""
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


def ig_is_already_liked(driver):
    """
    Return True if the current Instagram post is already liked.
    Tries DOM selectors first, then falls back to PNG image matching.
    """
    # DOM check 1: element with aria-label='Unlike'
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
        spans = driver.find_elements(By.XPATH, "//span[@aria-label='Unlike']")
        for span in spans:
            if span.is_displayed():
                return True
    except Exception:
        pass

    # DOM check 2: JS scan for Unlike svg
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

    # PNG fallback: look for filled heart on screen (already liked)
    if VISUAL_POST_AVAILABLE and os.path.exists(IG_HEART_FILLED_PNG):
        try:
            loc = pyautogui.locateOnScreen(IG_HEART_FILLED_PNG, confidence=0.75)
            if loc:
                logger.info("  🖼️  PNG: filled heart detected — already liked")
                return True
        except Exception:
            pass

    return False


def ig_find_like_button(driver):
    """Find the visible Like button on the open Instagram post page."""
    # Pattern 1: button/div with inner svg aria-label='Like' height='24'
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

    # Pattern 2: span aria-label='Like'
    try:
        for span in driver.find_elements(By.XPATH, "//span[@aria-label='Like']"):
            if span.is_displayed():
                return span
    except Exception:
        pass

    # Pattern 3: heart SVG path data
    try:
        btns = driver.find_elements(
            By.XPATH,
            "//*[@role='button' or local-name()='button']"
            "[.//svg//*[contains(@d,'34.6') or contains(@d,'M34.6') or contains(@d,'M16.792')]]"
        )
        for btn in btns:
            if btn.is_displayed():
                return btn
    except Exception:
        pass

    # Pattern 4: JS scan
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

    # Pattern 5: PNG fallback — locate empty heart, click near it
    if VISUAL_POST_AVAILABLE and os.path.exists(IG_HEART_EMPTY_PNG):
        try:
            loc = pyautogui.locateOnScreen(IG_HEART_EMPTY_PNG, confidence=0.75)
            if loc:
                logger.info("  🖼️  PNG: empty heart found via image match")
                # Return None here — caller will use pyautogui.click on the centre
                return ("png_click", pyautogui.center(loc))
        except Exception:
            pass

    return None


def ig_has_already_commented(driver, username: str) -> bool:
    """Return True if username has already commented on the current post."""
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


def ig_post_comment(driver, text: str, target_username: str, post_n: int) -> bool:
    """Post a comment on the current Instagram post. Returns True on success."""
    logger.info(f"  💬 Posting comment '{text}' on @{target_username} post #{post_n}")

    box = _ig_find_comment_box(driver)
    if not box:
        logger.warning("  ⚠️  Comment box not found — skipping")
        return False

    try:
        box = _ig_find_comment_box(driver)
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

    box = _ig_find_comment_box(driver)
    if not box:
        return False
    try:
        type_human(box, text, refind=lambda: _ig_find_comment_box(driver))   # key by key, 60-140 ms/key
    except Exception as e:
        logger.warning(f"  ⚠️  Could not type: {e}")
        return False
    form_pause()   # 3-7 s after the form step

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

    human_delay(2.5, 4.0)
    check_blocked(driver, "after comment", IG_LANE)   # 'Try again later' / 'Action blocked' -> stop the run
    logger.info(f"  ✅ Comment '{text}' posted on @{target_username} post #{post_n}")
    return True


def ig_get_post_links(driver):
    """Return unique /p/ and /reel/ post URLs currently in the Instagram profile grid DOM."""
    try:
        links = driver.find_elements(By.XPATH, "//a[contains(@href, '/p/') or contains(@href, '/reel/')]")
        seen, unique = set(), []
        for link in links:
            href = link.get_attribute("href") or ""
            if href and href not in seen:
                seen.add(href)
                unique.append(href)
        return unique
    except Exception:
        return []


def ig_scroll_until_n_posts(driver, target_count: int):
    """
    Always pre-scroll the profile grid at least 3 pages to go deep,
    then keep scrolling until target_count posts are loaded.
    Randomises scroll amount per step for natural-looking movement.
    Instagram virtualises the grid (scrolled-past posts leave the DOM), so links
    are accumulated across scrolls in first-seen order instead of re-read each time.
    """
    collected = []

    def _collect():
        for href in ig_get_post_links(driver):
            if href not in collected:
                collected.append(href)
        return len(collected)

    _collect()

    # Mandatory pre-scroll: 3–6 pages regardless of how many posts are visible
    pre_pages = random.randint(3, 6)
    logger.info(f"  🎲 IG pre-scroll: {pre_pages} page(s)")
    for i in range(pre_pages):
        px = random.randint(700, 1400)
        driver.execute_script(f"window.scrollBy({{top: {px}, left: 0, behavior: 'smooth'}});")
        scroll_pause()   # grid scroll loads more posts = API read: 6-15 s (was 1.8-3.0)
        check_blocked(driver, "profile grid scroll", IG_LANE)
        logger.info(f"  📜 Scroll {i+1}/{pre_pages}: {_collect()} posts collected")

    # Now keep scrolling until we have enough for target_count
    stale = 0
    for attempt in range(20):
        prev = len(collected)
        logger.info(f"  📜 Loading posts: {_collect()} collected (need {target_count})")
        if len(collected) >= target_count:
            return collected
        stale = stale + 1 if len(collected) == prev else 0
        if stale >= 5:
            logger.info(f"  📜 No new posts after {stale} scrolls — end of grid")
            break
        px = random.randint(700, 1400)
        driver.execute_script(f"window.scrollBy({{top: {px}, left: 0, behavior: 'smooth'}});")
        scroll_pause()   # 6-15 s (was 2.0-3.5)
        check_blocked(driver, "profile grid scroll", IG_LANE)
    _collect()
    return collected


def ig_like_and_comment_post(driver, post_url: str, target_username: str, post_n: int):
    """
    Open one Instagram post, like it, then post the emoji comment + AI comment.
    Rule: if already liked → skip BOTH like AND comment.
    Returns (liked, commented, ai_comment_text).
    """
    open_page(driver, post_url, "post page", IG_LANE)   # >= 6-15 s since the previous page load
    human_delay(5.0, 7.0)
    ig_dismiss_popups(driver)
    human_delay(2.0, 3.5)

    # Check already liked — if yes, skip BOTH like and comment
    if ig_is_already_liked(driver):
        logger.info(f"  ⏭ Already liked @{target_username} post #{post_n} — skipping like + comment")
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, f"ig_already_liked_{target_username}_p{post_n}.png"))
        except Exception:
            pass
        human_delay(1.0, 2.0)
        return (False, False, "")

    # Like the post
    like_result = ig_find_like_button(driver)
    liked = False
    if like_result is None:
        logger.warning(f"  ⚠️  Like button not found on @{target_username} post #{post_n}")
    elif isinstance(like_result, tuple) and like_result[0] == "png_click":
        # PNG-based click fallback
        cx, cy = like_result[1]
        if VISUAL_POST_AVAILABLE:
            pyautogui.click(cx, cy)
            human_delay(3.0, 5.0)
            liked = ig_is_already_liked(driver)
            logger.info(f"  👍 PNG-click like: {'✅ confirmed' if liked else '⚠️ not confirmed'}")
    else:
        like_btn = like_result
        logger.info(f"  👍 Clicking Like on @{target_username} post #{post_n}...")
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", like_btn)
        human_delay(1.5, 2.5)
        pace_action("like")   # 60-150 s since the previous like / comment
        try:
            like_btn.click()
        except Exception:
            driver.execute_script("arguments[0].click();", like_btn)
        human_delay(3.0, 5.0)
        check_blocked(driver, "after like", IG_LANE)
        liked = ig_is_already_liked(driver)
        logger.info(f"  {'✅ Like confirmed' if liked else '⚠️ Like not confirmed'}")

    if not liked:
        logger.warning(f"  ⚠️  Like not confirmed on @{target_username} post #{post_n} — skipping comment too")
        return (False, False, "")

    try:
        driver.save_screenshot(os.path.join(LOG_DIR, f"ig_like_{target_username}_p{post_n}.png"))
    except Exception:
        pass

    # Comment (only if like was confirmed)
    commented = False
    human_delay(2.0, 4.0)
    if ig_has_already_commented(driver, IG_MY_USERNAME):
        logger.info(f"  💬 Already commented on @{target_username} post #{post_n} — skipping")
    else:
        try:
            pace_action("emoji comment")   # 60-150 s since the like
            commented = ig_post_comment(driver, IG_COMMENT_TEXT, target_username, post_n)
        except Exception as e:
            logger.warning(f"  ⚠️  Comment failed (non-fatal): {e}")

        # Second comment: AI-generated descriptive text, posted after the emoji
        ai_text = ""
        if commented:
            human_delay(4.0, 6.0)
            caption = ig_get_post_caption(driver)
            ai_text = generate_ig_ai_comment(caption)
            if ai_text:
                try:
                    pace_action("AI comment")   # 60-150 s since the emoji comment
                    ai_commented = ig_post_comment(driver, ai_text, target_username, post_n)
                    if ai_commented:
                        logger.info(f"  ✅ AI comment posted on @{target_username} post #{post_n}")
                    else:
                        logger.warning(f"  ⚠️  AI comment posting failed on @{target_username} post #{post_n}")
                        ai_text = ""
                except Exception as e:
                    logger.warning(f"  ⚠️  AI comment failed (non-fatal): {e}")
                    ai_text = ""
            else:
                logger.info(f"  ℹ️  AI comment skipped (generation failed) on @{target_username} post #{post_n}")

    # Beep feedback
    _beep()

    human_delay(2.0, 4.0)
    return (True, commented, ai_text)


def run_task_instagram(driver, conn):
    """
    Instagram Like + Comment.
    Uses the EXISTING Firefox (same driver) in a new tab.
    Rule: if already liked → skip BOTH like AND comment, and try another post
    on the same profile (up to IG_MAX_POST_ATTEMPTS).
    Like and comment always go together or not at all.
    Stops once IG_TARGET_LIKES_PER_RUN posts are liked.
    Returns (liked_count, commented_count).
    """
    logger.info("\n" + "=" * 60)
    logger.info("📸 Instagram Like & Comment")
    logger.info("=" * 60)

    liked_count           = 0
    commented_count       = 0
    first_comment_sent    = False   # only one alert email per cycle

    # Open a fresh tab for Instagram
    logger.info("  ➕ Opening new tab for Instagram...")
    driver.execute_script("window.open('');")
    human_delay(1.0, 2.0)
    driver.switch_to.window(driver.window_handles[-1])

    try:
        logger.info("  🌐 Navigating to Instagram home to warm up session...")
        open_page(driver, "https://www.instagram.com/", "home", IG_LANE)
        human_delay(5.0, 8.0)
        ig_dismiss_popups(driver)
        human_delay(2.0, 3.0)

        profiles = list(IG_TARGET_PROFILES)
        random.shuffle(profiles)
        profiles = profiles[:IG_PROFILES_PER_RUN]

        for idx, target_url in enumerate(profiles):
            target_username = target_url.rstrip("/").split("/")[-1]
            target_n = random.randint(15, 35)  # go deep — earlier posts are already liked
            log_current_progress("Instagram Loop")

            logger.info("-" * 50)
            logger.info(f"  [{idx+1}/{len(profiles)}] @{target_username} — will target post #{target_n}")

            if idx > 0:
                driver.execute_script("window.open('');")
                human_delay(0.5, 1.0)
                driver.switch_to.window(driver.window_handles[-1])

            open_page(driver, target_url, "profile", IG_LANE)
            human_delay(5.0, 7.0)
            ig_dismiss_popups(driver)
            human_delay(2.0, 3.0)

            post_links = ig_scroll_until_n_posts(driver, target_n)
            if not post_links:
                logger.warning(f"  ⚠️  No posts found on @{target_username} — skipping")
                increment_progress(1)
                continue

            if len(post_links) < target_n:
                logger.warning(f"  ⚠️  Only {len(post_links)} posts — starting from last one")
                target_n = len(post_links)

            # Target post first, then other deep posts, then the recent ones
            others = [i for i in range(len(post_links)) if i != target_n - 1]
            deep   = [i for i in others if i >= 10]
            recent = [i for i in others if i < 10]
            random.shuffle(deep)
            random.shuffle(recent)
            candidates = ([target_n - 1] + deep + recent)[:IG_MAX_POST_ATTEMPTS]

            # Filter out posts already commented on in previous runs (DB check)
            db_filtered = [i for i in candidates if not post_already_commented(conn, post_links[i])]
            if not db_filtered:
                logger.info(f"  ⏭ All candidate posts on @{target_username} already commented (DB) — skipping")
                increment_progress(1)
                continue
            if len(db_filtered) < len(candidates):
                logger.info(f"  ℹ️  {len(candidates) - len(db_filtered)} post(s) skipped (already in DB), "
                            f"{len(db_filtered)} remaining")
            candidates = db_filtered

            for attempt, post_idx in enumerate(candidates, start=1):
                post_url = post_links[post_idx]
                post_n = post_idx + 1
                logger.info(f"  🖼️  Post #{post_n} (attempt {attempt}/{len(candidates)}): {post_url}")
                liked, commented, ai_text = ig_like_and_comment_post(driver, post_url, target_username, post_n)
                if liked:
                    liked_count += 1
                    if commented:
                        commented_count += 1
                        # Record in DB so this post is never commented on again
                        record_comment(conn, target_username, post_url, IG_COMMENT_TEXT, ai_text)
                        # Send first-comment alert email (once per cycle)
                        if not first_comment_sent:
                            try:
                                send_first_comment_email(post_url, target_username, IG_COMMENT_TEXT, ai_text)
                            except Exception as _e:
                                logger.warning(f"  ⚠️  First-comment alert failed: {_e}")
                            first_comment_sent = True
                    break
            else:
                logger.warning(f"  ⚠️  No unliked post found on @{target_username} after {len(candidates)} attempt(s)")

            increment_progress(1)
            if liked_count >= IG_TARGET_LIKES_PER_RUN:
                logger.info(f"  🎯 Reached {liked_count} likes — stopping run")
                break

    except Exception as e:
        logger.error(f"  ❌ Instagram task error: {e}")
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, "ig_error.png"))
        except Exception:
            pass

    logger.info(f"  📸 Instagram done — liked: {liked_count}, commented: {commented_count}, "
                f"total in DB: {db_commented_count(conn) if conn else '?'}")
    return (liked_count, commented_count)


# ==================== MAIN ====================

def main():
    logger.info("\n" + "=" * 60)
    logger.info("🚀 RUNNING: Instagram Like & Comment")
    logger.info("=" * 60)
    logger.info(f"  📝 Log file: {SUITE_LOG}")

    import sys as _sys; from pathlib import Path as _P; _sys.path.insert(0, str(next(p for p in _P(__file__).resolve().parents if p.name == "Claudes")))
    try:
        from ntfy_notifier import notify_start, notify_done, notify_error
        notify_start("Instagram Like & Comment", f"@{IG_MY_USERNAME} — {len(IG_TARGET_PROFILES)} profiles")
    except Exception:
        notify_start = notify_done = notify_error = lambda *a, **k: None

    if not guard_start(IG_LANE):   # a recent Instagram block (any lane) keeps every run stopped for 45 min
        return 3

    set_total_progress(min(IG_PROFILES_PER_RUN, len(IG_TARGET_PROFILES)))
    log_current_progress()

    driver, browser_win = get_browser_for_task()
    if not driver:
        logger.error("❌ Fatal: Could not launch or connect Firefox for Instagram.")
        speak_text("Instagram run failed. Could not connect to Firefox.")
        notify_error("Instagram Like & Comment", "Fatal: Could not connect to Firefox")
        return 1

    liked_count, commented_count = 0, 0
    conn = init_comments_db()
    blocked_reason = ""
    try:
        liked_count, commented_count = run_task_instagram(driver, conn)
    except InstagramBlocked as e:
        blocked_reason = str(e)
        logger.error(f"🛑 Instagram block ('{e}') — run stopped. No retry for 45 minutes.")
        speak_text("Instagram blocked the action. Instagram run stopped.")
        notify_error("Instagram Like & Comment", f"Instagram block: {e} — run stopped")
    finally:
        logger.info("🧹 Cleaning up and closing browser...")
        close_browser(driver, browser_win)
        conn.close()

    if blocked_reason:
        return 2   # stopped by an Instagram block; the 45-minute cool-down is recorded in shared/ig_block_state.json
    profiles_processed = Zinstagram_config._COMPLETED_TASKS
    logger.info("\n" + "=" * 60)
    logger.info(f"📊 SUMMARY — Instagram profiles: {profiles_processed}, liked: {liked_count}, commented: {commented_count}")
    logger.info("=" * 60)
    send_report_email(profiles_processed, liked_count, commented_count, SUITE_LOG)
    speak_text(f"Instagram finished. {liked_count} liked, {commented_count} commented.")
    notify_done("Instagram Like & Comment", f"{liked_count} liked, {commented_count} commented")
    return 0


if __name__ == "__main__":
    sys.exit(main())
