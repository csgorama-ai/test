# excis_suite.py
# Comment on recent Instagram posts of @excis_compliance (Firefox / jain35).
# Image-only posts: DeepSeek vision OCR extracts on-image text for the comment.
import os
import re
import sys
import time
import random
import winsound
import urllib.request

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from excis_config import (
    logger, LOG_DIR, SUITE_LOG, IG_MY_USERNAME, IG_TARGET_HANDLE, IG_TARGET_URL,
    IG_COMMENTS_PER_RUN, IG_RECENT_POSTS_WINDOW, IG_MAX_POST_ATTEMPTS,
    IG_LIKE_BEFORE_COMMENT, IG_CAPTION_MAX_CHARS, IG_CONTEXT_COMMENTS_MAX,
    IG_CONTEXT_COMMENT_MAX_CHARS, IG_COMMENT_UI_PREFIXES, SENSITIVE_CAPTION_KEYWORDS,
    BETWEEN_POSTS_DELAY, COMMENT_RECENT_VARIANTS_TO_AVOID, BRAND_NAME,
    set_total_progress, log_current_progress, increment_progress, mark_run_date,
)
from excis_utils import get_browser_for_task, close_browser, human_delay, speak_text, send_report_email
from excis_db import (
    init_comments_db, post_already_commented, record_comment,
    get_recent_comment_bodies, commented_count as db_commented_count,
)
from excis_prompts import (
    log_ai_provider_config, generate_comment, caption_has_text, caption_matches,
    extract_text_from_image_bytes,
)


# ==================== INSTAGRAM HELPERS ====================

def ig_dismiss_popups(driver):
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
                driver.execute_script("arguments[0].click();", btn)
                logger.info("  âœ“ Dismissed IG popup")
                human_delay(1.0, 1.5)
        except Exception:
            pass


def ig_profile_unavailable(driver):
    try:
        body = (driver.find_element(By.TAG_NAME, "body").text or "").lower()
        if "sorry, this page isn't available" in body:
            return "profile not found"
        if any(x in body for x in (
            "this account is private", "this profile is private",
            "follow to see their photos and videos",
        )):
            return "private account"
    except Exception:
        pass
    return None


def ig_comments_limited_on_post(driver):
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
    return any(m in body for m in markers)


def ig_is_already_liked(driver) -> bool:
    try:
        filled = driver.find_elements(
            By.XPATH,
            "//*[@aria-label='Unlike' or @aria-label='Unlike this photo' or @aria-label='Unlike this reel']"
            " | //svg[@aria-label='Unlike']",
        )
        for el in filled:
            if el.is_displayed():
                return True
    except Exception:
        pass
    return False


def ig_like_current_post(driver, handle: str, post_n: int) -> bool:
    if ig_is_already_liked(driver):
        logger.info(f"  ðŸ‘ Already liked @{handle} post #{post_n}")
        return True
    try:
        btns = driver.find_elements(
            By.XPATH,
            "//*[@aria-label='Like' or @aria-label='Like this photo' or @aria-label='Like this reel']"
            " | //svg[@aria-label='Like']",
        )
        like_btn = None
        for el in btns:
            if el.is_displayed():
                like_btn = el
                break
        if not like_btn:
            logger.warning(f"  âš ï¸  Like button not found on @{handle} post #{post_n}")
            return False
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", like_btn)
        human_delay(0.8, 1.5)
        try:
            like_btn.click()
        except Exception:
            driver.execute_script("arguments[0].click();", like_btn)
        human_delay(2.0, 3.5)
        liked = ig_is_already_liked(driver)
        logger.info(f"  {'âœ… Like confirmed' if liked else 'âš ï¸ Like not confirmed'}")
        return liked
    except Exception as e:
        logger.warning(f"  âš ï¸  Like failed on @{handle} post #{post_n}: {e}")
        return False


def ig_get_post_caption(driver) -> str:
    try:
        for h1 in driver.find_elements(By.XPATH, "//article//h1 | //main//h1"):
            text = (h1.text or "").strip()
            if text:
                return text[:IG_CAPTION_MAX_CHARS]
    except Exception:
        pass
    try:
        for meta in driver.find_elements(
            By.XPATH, "//meta[@property='og:description' or @property='og:title']"
        ):
            m = re.search(r':\s*"(.*)"', meta.get_attribute("content") or "", flags=re.S)
            if m and m.group(1).strip():
                return m.group(1).strip()[:IG_CAPTION_MAX_CHARS]
    except Exception:
        pass
    return ""


def ig_get_post_comments(driver, caption: str = "") -> list:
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
    brand_lower = BRAND_NAME.lower()
    comments = []
    for text in texts:
        text = re.sub(r"\s+", " ", text).strip()
        lower = text.lower()
        if len(text) < 3 or re.fullmatch(r"[\d,.]+[kmwdh]?|\d+\s*(likes?|weeks?|days?|hours?|minutes?)", lower):
            continue
        if lower.startswith(IG_COMMENT_UI_PREFIXES) or brand_lower in lower:
            continue
        if "â€¢" in text:
            continue
        if caption_lower and lower in caption_lower:
            continue
        comments.append(text[:IG_CONTEXT_COMMENT_MAX_CHARS])
        if len(comments) >= IG_CONTEXT_COMMENTS_MAX:
            break
    return comments


def ig_get_post_image_bytes(driver) -> tuple[bytes, str]:
    """
    Download the main post image (or screenshot the article media) for DeepSeek OCR.
    Returns (bytes, mime) or (b'', '').
    """
    # Prefer the largest <img> inside the post article
    try:
        src = driver.execute_script("""
            const root = document.querySelector('article') || document.querySelector('main') || document.body;
            const imgs = Array.from(root.querySelectorAll('img'));
            let best = null, bestArea = 0;
            for (const img of imgs) {
                const w = img.naturalWidth || img.width || 0;
                const h = img.naturalHeight || img.height || 0;
                const area = w * h;
                const src = img.currentSrc || img.src || '';
                if (!src || src.startsWith('data:')) continue;
                if (area > bestArea && w >= 200 && h >= 200) {
                    best = src; bestArea = area;
                }
            }
            return best || '';
        """) or ""
        if src:
            logger.info(f"  ðŸ–¼ï¸  Downloading post image for OCR: {src[:90]}...")
            req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
                ctype = (resp.headers.get("Content-Type") or "image/jpeg").split(";")[0].strip()
                if data:
                    return data, ctype if ctype.startswith("image/") else "image/jpeg"
    except Exception as e:
        logger.warning(f"  âš ï¸  Could not download post image: {e}")

    # Fallback: screenshot the article / main media region
    try:
        el = None
        for xpath in ("//article", "//main", "//div[@role='presentation']"):
            try:
                cand = driver.find_element(By.XPATH, xpath)
                if cand.is_displayed():
                    el = cand
                    break
            except Exception:
                pass
        path = os.path.join(LOG_DIR, f"excis_ocr_{int(time.time())}.png")
        if el is not None:
            el.screenshot(path)
        else:
            driver.save_screenshot(path)
        with open(path, "rb") as f:
            data = f.read()
        if data:
            logger.info(f"  ðŸ–¼ï¸  Using screenshot for OCR: {path}")
            return data, "image/png"
    except Exception as e:
        logger.warning(f"  âš ï¸  Screenshot OCR fallback failed: {e}")
    return b"", ""


def ig_has_already_commented(driver, username: str) -> bool:
    if not username:
        return False
    try:
        driver.execute_script("window.scrollBy(0, 600);")
        time.sleep(1.5)
        author_links = driver.find_elements(
            By.XPATH,
            "//ul//li//a[contains(@href, '/" + username + "/') or "
            "normalize-space(text())='" + username + "']"
        )
        for link in author_links:
            href = (link.get_attribute("href") or "").lower().rstrip("/")
            text = (link.text or "").strip().lower()
            if href.endswith("/" + username.lower()) or text == username.lower():
                logger.info(f"  ðŸ” Already commented as @{username} â€” skipping")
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
            logger.info(f"  ðŸ” Already commented as @{username} (JS scan) â€” skipping")
            return True
    except Exception as e:
        logger.debug(f"  ig_has_already_commented error: {e}")
    return False


def _ig_find_comment_box(driver):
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
    """Post a comment via Firefox send_keys (same approach as Instagram_Automation)."""
    preview = text.split("\n", 1)[0][:80]
    logger.info(f"  ðŸ’¬ Posting comment '{preview}...' on @{target_username} post #{post_n}")

    box = _ig_find_comment_box(driver)
    if not box:
        logger.warning("  âš ï¸  Comment box not found â€” skipping")
        return False

    try:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", box)
    except Exception:
        pass
    human_delay(0.8, 1.5)

    box = _ig_find_comment_box(driver)
    if not box:
        return False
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
        # Firefox: type line-by-line; Shift+Enter for newlines (Enter submits)
        lines = text.split("\n")
        for i, line in enumerate(lines):
            box.send_keys(line)
            if i < len(lines) - 1:
                box.send_keys(Keys.SHIFT, Keys.ENTER)
            human_delay(0.2, 0.5)
    except Exception as e:
        logger.warning(f"  âš ï¸  Could not type: {e}")
        return False
    human_delay(2.0, 3.5)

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
                human_delay(0.3, 0.6)
                driver.execute_script("arguments[0].click();", btn)
                posted = True
                logger.info("  âœ“ Clicked Post button")
                break
    except Exception:
        pass

    if not posted:
        box = _ig_find_comment_box(driver)
        if box:
            try:
                box.send_keys(Keys.RETURN)
                posted = True
                logger.info("  âœ“ Comment submitted via Enter")
            except Exception:
                return False

    logger.info(f"  âœ… Comment posted on @{target_username} post #{post_n}")
    logger.info("  â³ Staying on this screen for 5s")
    time.sleep(5)
    return True


def ig_get_post_links(driver):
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


def ig_load_recent_posts(driver, target_count: int):
    collected = []

    def _collect():
        for href in ig_get_post_links(driver):
            if href not in collected:
                collected.append(href)
        return len(collected)

    _collect()
    stale = 0
    for _ in range(8):
        if len(collected) >= target_count:
            break
        prev = len(collected)
        px = random.randint(500, 900)
        driver.execute_script(f"window.scrollBy({{top: {px}, left: 0, behavior: 'smooth'}});")
        human_delay(1.8, 3.0)
        logger.info(f"  ðŸ“œ Loading posts: {_collect()} collected (need {target_count})")
        stale = stale + 1 if len(collected) == prev else 0
        if stale >= 3:
            logger.info(f"  ðŸ“œ No new posts after {stale} scrolls â€” end of grid")
            break
    return collected[: max(target_count, len(collected))]


def resolve_post_context(driver, caption: str) -> tuple[str, str]:
    """
    Build context for the AI comment.
    Prefer caption text; if missing/thin, OCR the post image via DeepSeek vision.
    Returns (context_text, source) where source is 'caption', 'image_ocr', 'caption+ocr', or 'none'.
    """
    has_caption = caption_has_text(caption)
    if has_caption:
        logger.info(f"  ðŸ“° Caption: {caption[:150]}{'...' if len(caption) > 150 else ''}")
        return caption.strip()[:IG_CAPTION_MAX_CHARS], "caption"

    logger.info("  ðŸ“° Caption: (none / too thin) â€” scanning image with DeepSeek vision")
    img_bytes, mime = ig_get_post_image_bytes(driver)
    ocr_text = extract_text_from_image_bytes(img_bytes, mime) if img_bytes else ""
    if ocr_text.strip():
        return ocr_text.strip()[:IG_CAPTION_MAX_CHARS], "image_ocr"
    return "", "none"


def ig_comment_on_post(driver, conn, post_url: str, post_n: int):
    """
    Open one Excis post, resolve caption or image OCR, optionally like, then comment.
    Returns (liked, commented, comment_text, context_source, skip_reason).
    """
    handle = IG_TARGET_HANDLE
    driver.get(post_url)
    human_delay(5.0, 7.0)
    ig_dismiss_popups(driver)
    human_delay(2.0, 3.5)

    if ig_comments_limited_on_post(driver):
        logger.info(f"  ðŸ”’ Comments limited on @{handle} post #{post_n} â€” trying another post")
        return (False, False, "", "", "comments limited")

    if ig_has_already_commented(driver, IG_MY_USERNAME):
        logger.info(f"  ðŸ’¬ Already commented on @{handle} post #{post_n} â€” trying another post")
        # Still record so we never revisit this URL
        record_comment(conn, handle, post_url, "(already commented on Instagram)", "", "already_on_ig")
        return (False, False, "", "", "already commented")

    caption = ig_get_post_caption(driver)
    context, context_source = resolve_post_context(driver, caption)
    other_comments = ig_get_post_comments(driver, caption or context)
    if other_comments:
        logger.info(
            f"  ðŸ—¨ï¸  {len(other_comments)} other comment(s) for context: "
            + " | ".join(c[:60] for c in other_comments[:3])
        )

    if caption_matches(" ".join([caption, context] + other_comments), SENSITIVE_CAPTION_KEYWORDS):
        logger.info(f"  ðŸ•¯ï¸ Condolence / tribute post â€” not commenting, trying another")
        return (False, False, "", "", "sensitive")

    if context_source == "none" and not other_comments:
        logger.info("  ðŸŽ¬ No caption, OCR text or comments â€” writing a generic comment")

    liked = False
    if IG_LIKE_BEFORE_COMMENT:
        liked = ig_like_current_post(driver, handle, post_n)
        human_delay(2.0, 4.0)

    comment_text, source = generate_comment(
        context,
        get_recent_comment_bodies(conn, COMMENT_RECENT_VARIANTS_TO_AVOID),
        other_comments,
    )
    logger.info(f"  ðŸ“ Comment (AI: {source}, context: {context_source}):\n{comment_text}")

    commented = False
    try:
        commented = ig_post_comment(driver, comment_text, handle, post_n)
    except Exception as e:
        logger.warning(f"  âš ï¸  Comment failed (non-fatal): {e}")

    if commented:
        record_comment(conn, handle, post_url, comment_text, context, context_source)
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, f"excis_comment_{handle}_p{post_n}.png"))
        except Exception:
            pass
        try:
            winsound.Beep(800, 300)
            winsound.Beep(1200, 300)
        except Exception:
            pass

    human_delay(2.0, 4.0)
    return (liked, commented, comment_text, context_source, "")


def run_excis_comments(driver, conn):
    """
    Open @excis_compliance, pick recent posts not already in the DB, and comment
    up to IG_COMMENTS_PER_RUN times (starts at 1 for due diligence).
    """
    logger.info("\n" + "=" * 60)
    logger.info(f"ðŸ“¸ Excis Instagram Comments â€” @{IG_TARGET_HANDLE}")
    logger.info("=" * 60)
    logger.info(f"  Account : @{IG_MY_USERNAME} (Firefox)")
    logger.info(f"  Target  : {IG_TARGET_URL}")
    logger.info(f"  Per run : {IG_COMMENTS_PER_RUN} comment(s)")

    commented_count = 0
    liked_count = 0
    results = []

    logger.info("  âž• Opening new tab for Instagram...")
    driver.execute_script("window.open('');")
    human_delay(1.0, 2.0)
    driver.switch_to.window(driver.window_handles[-1])

    try:
        logger.info("  ðŸŒ Navigating to Instagram home to warm up session...")
        driver.get("https://www.instagram.com/")
        human_delay(5.0, 8.0)
        ig_dismiss_popups(driver)
        human_delay(2.0, 3.0)

        driver.get(IG_TARGET_URL)
        human_delay(5.0, 7.0)
        ig_dismiss_popups(driver)
        human_delay(2.0, 3.0)

        skip = ig_profile_unavailable(driver)
        if skip:
            logger.error(f"  âŒ @{IG_TARGET_HANDLE}: {skip}")
            return {"commented": 0, "liked": 0, "results": [], "error": skip}

        need = max(IG_RECENT_POSTS_WINDOW, IG_COMMENTS_PER_RUN * IG_MAX_POST_ATTEMPTS)
        post_links = ig_load_recent_posts(driver, need)
        if not post_links:
            logger.warning(f"  âš ï¸  No posts found on @{IG_TARGET_HANDLE}")
            return {"commented": 0, "liked": 0, "results": [], "error": "no posts"}

        logger.info(f"  ðŸ“‹ {len(post_links)} recent post(s) in grid")
        # Prefer newest posts first; skip ones already in DB
        candidates = [u for u in post_links if not post_already_commented(conn, u)]
        skipped_db = len(post_links) - len(candidates)
        if skipped_db:
            logger.info(f"  â­ {skipped_db} post(s) already in DB â€” skipped")
        if not candidates:
            logger.info("  âœ… All visible recent posts already commented (DB) â€” nothing to do")
            return {"commented": 0, "liked": 0, "results": [], "error": ""}

        set_total_progress(min(IG_COMMENTS_PER_RUN, len(candidates)))
        log_current_progress()

        for post_url in candidates:
            if commented_count >= IG_COMMENTS_PER_RUN:
                break
            post_n = post_links.index(post_url) + 1 if post_url in post_links else commented_count + 1
            logger.info("-" * 50)
            logger.info(f"  ðŸ–¼ï¸  Post #{post_n}: {post_url}")

            liked, commented, comment_text, context_source, skip_reason = ig_comment_on_post(
                driver, conn, post_url, post_n,
            )
            if liked:
                liked_count += 1
            if commented:
                commented_count += 1
                results.append({
                    "post_url": post_url,
                    "comment": comment_text,
                    "context_source": context_source,
                    "liked": liked,
                })
                increment_progress(1)
                if commented_count < IG_COMMENTS_PER_RUN:
                    delay = random.uniform(*BETWEEN_POSTS_DELAY)
                    logger.info(f"  â³ Waiting {delay:.0f}s before next post...")
                    time.sleep(delay)
            elif skip_reason in ("already commented", "comments limited", "sensitive"):
                logger.info(f"  â†’ skip reason: {skip_reason}")
            else:
                logger.warning("  âš ï¸  Comment did not go through â€” trying next post")

    except Exception as e:
        logger.error(f"  âŒ Excis task error: {e}")
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, "excis_error.png"))
        except Exception:
            pass

    logger.info(
        f"  ðŸ“¸ Excis done â€” commented: {commented_count}/{IG_COMMENTS_PER_RUN}, "
        f"liked: {liked_count}, total in DB: {db_commented_count(conn) if conn else '?'}"
    )
    return {"commented": commented_count, "liked": liked_count, "results": results, "error": ""}


# ==================== MAIN ====================

def main():
    logger.info("\n" + "=" * 60)
    logger.info("ðŸš€ RUNNING: Excis Instagram Comments")
    logger.info("=" * 60)
    logger.info(f"  ðŸ“ Log file: {SUITE_LOG}")
    log_ai_provider_config()

    try:
        sys.path.insert(0, str(next(p for p in __import__("pathlib").Path(__file__).resolve().parents if p.name == "Claudes")))
        from ntfy_notifier import notify_start, notify_done, notify_error
        notify_start(
            "Excis Instagram Comments",
            f"@{IG_MY_USERNAME} â†’ @{IG_TARGET_HANDLE} Ã— {IG_COMMENTS_PER_RUN}",
        )
    except Exception:
        notify_start = notify_done = notify_error = lambda *a, **k: None

    conn = init_comments_db()
    driver, browser_win = get_browser_for_task()
    if not driver:
        logger.error("âŒ Fatal: Could not launch or connect Firefox.")
        speak_text("Excis comments failed. Could not connect to Firefox.")
        try:
            notify_error("Excis Instagram Comments", "Could not connect to Firefox")
        except Exception:
            pass
        return 1

    try:
        summary = run_excis_comments(driver, conn)
        mark_run_date()
        n = summary.get("commented", 0)
        try:
            send_report_email(summary, SUITE_LOG)
        except Exception as e:
            logger.warning(f"  âš ï¸  Report email failed: {e}")
        speak_text(f"Excis comments finished. Posted {n}.")
        try:
            notify_done(
                "Excis Instagram Comments",
                f"Commented {n}/{IG_COMMENTS_PER_RUN} on @{IG_TARGET_HANDLE}",
            )
        except Exception:
            pass
        return 0 if not summary.get("error") else 1
    except Exception as e:
        logger.error(f"âŒ Fatal suite error: {e}")
        try:
            send_report_email(
                {"commented": 0, "liked": 0, "results": [], "error": str(e)[:300]},
                SUITE_LOG,
            )
        except Exception:
            pass
        try:
            notify_error("Excis Instagram Comments", str(e)[:200])
        except Exception:
            pass
        return 1
    finally:
        close_browser(driver, browser_win)
        try:
            conn.close()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
