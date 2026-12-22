# college_suite_dm.py
# Instagram direct messages for colleges where commenting is blocked / failed.
# Shares campaigns/placementhub_bcc_2026 DB with the comment suites.
# Records messaging_went_through (1/0) per college in college_messages.
# Each DM starts with an AI intro about the institute (from recent posts), then the competition pitch.
# Usage: python college_suite_dm.py [--preview]
import os
import sys
import time
import random
try:
    import winsound   # Windows only; Mac uses afplay via ig_mac_firefox.beep()
except ImportError:
    winsound = None
os.environ["COLLEGE_BROWSER"] = "avast"
os.environ["COLLEGE_RUN_SETTINGS"] = "run_settings_dm.json"
os.environ["COLLEGE_LOG_PREFIX"] = "college_messages"

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains

import college_config
from college_config import (
    logger, LOG_DIR, SUITE_LOG, COLLEGES_CSV, RUN_SETTINGS_PATH, BROWSER_NAME, IS_MAC,
    CAMPAIGN_NAME, CAMPAIGN_BODY, CAMPAIGN_FOOTER, CAMPAIGN_FALLBACKS,
    MESSAGES_PER_RUN, IG_FOLLOW_PROFILE, IG_RECENT_POSTS_WINDOW,
    COLLEGE_SKIP_RECHECK_DAYS, COLLEGE_NOT_FOUND_RECHECK_DAYS,
    BETWEEN_COLLEGES_DELAY, SKIPPED_COLLEGE_DELAY,
    increment_progress, log_current_progress, set_total_progress,
)
if "--max" in sys.argv:   # one-off cap for this run only (e.g. a test: --max 1); run_settings_dm.json is not changed
    try:
        MESSAGES_PER_RUN = max(1, int(sys.argv[sys.argv.index("--max") + 1]))
    except (IndexError, ValueError):
        pass
from ig_human_pace import (   # shared/scripts/ig_human_pace.py: human-speed pacing + Instagram block guard
    InstagramBlocked, pace_action, click_pause, form_pause, open_page, type_human, check_blocked, guard_start,
)
from college_utils import (
    get_browser_for_task, close_browser, human_delay, speak_text, send_report_email,
    load_colleges, wait_for_human_check, get_logged_in_username, HUMAN_CHECKS,
)
from college_db import (
    init_comments_db, college_skipped_recently, get_skip_reason,
    college_message_succeeded, college_already_messaged, record_college_message,
    get_recent_message_bodies, record_appreciation, appreciations_sent_today, colleges_due_competition,
    record_competition, get_recent_appreciations,
)
from college_suite import (
    ig_dismiss_popups, ig_profile_unavailable, ig_follow_profile,
    ig_load_recent_posts, ig_get_post_caption,
)
from college_prompts import log_ai_provider_config, build_campaign_dm, compose_appreciation_dm


DM_LANE = "placementhub"   # DM suite runs the PlacementHub account (lane 'avast' on Windows)


def _beep():
    try:
        if sys.platform == "darwin":
            import ig_mac_firefox
            ig_mac_firefox.beep()
        elif winsound:
            winsound.Beep(800, 250)
            winsound.Beep(1200, 250)
    except Exception:
        pass


DM_CAPTIONS_TO_READ = 3   # recent posts whose captions feed the personalized intro


def build_dm_pitch():
    """Fixed competition body + footer (the part after the personalized institute intro)."""
    body = (CAMPAIGN_BODY or "").strip()
    if not body and CAMPAIGN_FALLBACKS:
        body = random.choice(CAMPAIGN_FALLBACKS).strip()
    footer = (CAMPAIGN_FOOTER or "").strip()
    if body and footer:
        return f"{body}\n\n{footer}"
    return body or footer


def ig_collect_post_captions(driver, handle: str, limit: int = DM_CAPTIONS_TO_READ) -> list:
    """Open a few recent posts on the current profile and return their captions."""
    profile_url = driver.current_url
    post_links = ig_load_recent_posts(driver, max(limit, min(4, IG_RECENT_POSTS_WINDOW)))
    captions = []
    for post_url in post_links[:limit]:
        try:
            open_page(driver, post_url, "post page", DM_LANE)   # >= 6-15 s since the previous page load
            human_delay(3.5, 5.5)
            ig_dismiss_popups(driver)
            caption = (ig_get_post_caption(driver) or "").strip()
            if caption:
                captions.append(caption)
                logger.info(f"  📰 Caption for intro: {caption[:120]}{'...' if len(caption) > 120 else ''}")
            else:
                logger.info("  📰 Caption: (none)")
        except Exception as e:
            logger.debug(f"  caption read error on {post_url}: {e}")
    try:
        open_page(driver, profile_url, "college profile", DM_LANE)
        human_delay(3.5, 5.0)
        ig_dismiss_popups(driver)
    except Exception:
        pass
    logger.info(f"  📰 Collected {len(captions)} caption(s) from @{handle} for DM intro")
    return captions


def colleges_for_messaging(conn, all_colleges):
    """
    Colleges not yet attempted for DMs, in CSV order.
    Any prior college_messages row (success or failure) advances the sequence so the
    next cycle continues from the next unprocessed college (e.g. 1–5 done → start at 6th).
    Private / not-found profiles are left out.
    """
    eligible = []
    already_tried = skipped_block = 0
    for c in all_colleges:
        if college_already_messaged(conn, c["handle"]):
            already_tried += 1
            continue
        block = college_skipped_recently(
            conn, c["handle"], COLLEGE_SKIP_RECHECK_DAYS, COLLEGE_NOT_FOUND_RECHECK_DAYS,
        )
        if block in ("private account", "profile not found"):
            skipped_block += 1
            continue
        eligible.append(c)
    if already_tried:
        logger.info(f"  ⏭ Skipping {already_tried} college(s) already attempted for DMs (continuing sequence)")
    if skipped_block:
        logger.info(f"  ⏭ Skipping {skipped_block} private / not-found college(s)")
    return eligible


def ig_click_message_button(driver, handle: str) -> str:
    """
    Open the DM composer from the profile. Returns '' on success, else a short failure reason.
    """
    try:
        clicked = driver.execute_script("""
            const nodes = Array.from(document.querySelectorAll('button, div[role="button"]'));
            for (const el of nodes) {
                if (!(el.offsetWidth || el.offsetHeight || el.getClientRects().length)) continue;
                const txt = (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                if (txt === 'message') {
                    el.setAttribute('data-college-msg-btn', '1');
                    return 'message';
                }
            }
            return '';
        """)
        if clicked == "message":
            btn = driver.find_element(By.CSS_SELECTOR, "[data-college-msg-btn='1']")
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
            click_pause()
            try:
                btn.click()
            except Exception:
                driver.execute_script("arguments[0].click();", btn)
            human_delay(3.0, 5.0)
            check_blocked(driver, "after Message click", DM_LANE)
            if _ig_wait_dm_box(driver, handle, 12, shot=False):
                return ""
            logger.info("  💬 'Message' did not open the chat - opening it by its direct link")
            return _ig_open_chat_link(driver, handle)
    except Exception as e:
        logger.debug(f"  Message button click error: {e}")
    finally:
        try:
            driver.execute_script("""
                document.querySelectorAll('[data-college-msg-btn]').forEach(
                    el => el.removeAttribute('data-college-msg-btn'));
            """)
        except Exception:
            pass

    # Fallback: profile Options (⋯) → Send message
    try:
        options = driver.execute_script("""
            const nodes = Array.from(document.querySelectorAll('button, div[role="button"], svg'));
            for (const el of nodes) {
                const label = ((el.getAttribute('aria-label') || '') + ' ' +
                               (el.innerText || '')).trim().toLowerCase();
                if (label === 'options' || label === 'more options') {
                    const clickable = el.closest('button, div[role="button"]') || el;
                    clickable.setAttribute('data-college-opts-btn', '1');
                    return true;
                }
            }
            return false;
        """)
        if options:
            btn = driver.find_element(By.CSS_SELECTOR, "[data-college-opts-btn='1']")
            click_pause()
            try:
                btn.click()
            except Exception:
                driver.execute_script("arguments[0].click();", btn)
            human_delay(1.5, 2.5)
            send_item = driver.execute_script("""
                const nodes = Array.from(document.querySelectorAll('button, div[role="button"], span, div'));
                for (const el of nodes) {
                    const txt = (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                    if (txt === 'send message') {
                        const clickable = el.closest('button, div[role="button"]') || el;
                        clickable.setAttribute('data-college-sendmsg', '1');
                        return true;
                    }
                }
                return false;
            """)
            if send_item:
                item = driver.find_element(By.CSS_SELECTOR, "[data-college-sendmsg='1']")
                click_pause()
                try:
                    item.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", item)
                human_delay(3.0, 5.0)
                return ""
    except Exception as e:
        logger.debug(f"  Options→Send message error: {e}")
    finally:
        try:
            driver.execute_script("""
                document.querySelectorAll('[data-college-opts-btn],[data-college-sendmsg]').forEach(el => {
                    el.removeAttribute('data-college-opts-btn');
                    el.removeAttribute('data-college-sendmsg');
                });
            """)
        except Exception:
            pass

    logger.info(f"  💬 Message button not found on @{handle} - opening the chat by its direct link")
    return _ig_open_chat_link(driver, handle)


def _ig_open_chat_link(driver, handle: str) -> str:
    """Open the chat with https://ig.me/m/<handle> (-> instagram.com/direct/t/...). On the Mac (Brave) the profile's
    'Message' button often did nothing or was not found (2026-12-11); the link opened the chat for every test
    profile, followed or not. One normal page load (human pace)."""
    try:
        open_page(driver, f"https://ig.me/m/{handle}", "chat link", DM_LANE)
        human_delay(4.0, 6.0)
        ig_dismiss_popups(driver)
    except InstagramBlocked:
        raise
    except Exception as e:
        logger.warning(f"  Chat link failed for @{handle}: {str(e).splitlines()[0][:80]}")
        return "message button missing"
    if _ig_wait_dm_box(driver, handle, 20):
        return ""
    blocked = ig_messaging_blocked(driver)
    logger.warning(f"  Chat did not open for @{handle} {('(' + blocked + ')') if blocked else ''}")
    return blocked or "message button missing"


def ig_messaging_blocked(driver) -> str:
    """Return a block reason if Instagram refuses DMs on this screen, else ''."""
    try:
        body = (driver.find_element(By.TAG_NAME, "body").text or "").lower()
    except Exception:
        return ""
    markers = (
        ("don't allow new message requests", "messaging not allowed"),
        ("do not allow new message requests", "messaging not allowed"),
        ("isn't receiving messages", "messaging not allowed"),
        ("can't message this account", "messaging not allowed"),
        ("cannot message this account", "messaging not allowed"),
        ("you can't message", "messaging not allowed"),
        ("try again later", "try again later"),
    )
    for needle, reason in markers:
        if needle in body:
            return reason
    return ""


def _ig_find_dm_box(driver):
    xpaths = (
        "//div[@role='textbox' and @contenteditable='true']",
        "//textarea[contains(@placeholder,'Message') or contains(@aria-label,'Message')]",
        "//textarea[contains(@placeholder,'message') or contains(@aria-label,'message')]",
    )
    for xp in xpaths:
        try:
            for el in driver.find_elements(By.XPATH, xp):
                if el.is_displayed():
                    return el
        except Exception:
            pass
    return None


def _ig_wait_dm_box(driver, handle: str, timeout: float = 25.0, shot: bool = True):
    """The chat box after 'Message': on the Mac (Brave) the chat panel / inbox page can take 10-20 s to load
    (2026-12-10: 10 colleges 'DM text box not found' when it was looked for once). Polls, clears popups
    ('Turn on notifications' / 'Not now') midway, and saves a screenshot when it never appears."""
    end = time.time() + timeout
    popups_done = False
    while time.time() < end:
        box = _ig_find_dm_box(driver)
        if box:
            return box
        if not popups_done and time.time() > end - timeout / 2:
            try:
                ig_dismiss_popups(driver)
                for b in driver.find_elements(By.XPATH, "//button[normalize-space()='Not Now' or normalize-space()='Not now']"):
                    if b.is_displayed():
                        driver.execute_script("arguments[0].click();", b)
            except Exception:
                pass
            popups_done = True
        time.sleep(1.5)
    if not shot:
        return None
    try:
        driver.save_screenshot(os.path.join(LOG_DIR, f"ig_dm_box_missing_{handle}.png"))
        logger.info(f"  📷 no chat box after {timeout:.0f}s at {driver.current_url[:80]} - screenshot ig_dm_box_missing_{handle}.png")
    except Exception:
        pass
    return None


def _ig_type_dm(driver, text: str) -> bool:
    box = _ig_find_dm_box(driver)
    if not box:
        return False
    click_pause()
    try:
        box.click()
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", box)
        except Exception:
            return False
    human_delay(0.8, 1.5)

    if IS_MAC:
        # Firefox: geckodriver send_keys handles emoji (no CDP). Key by key, 60-140 ms/key; newline = Shift+Enter.
        try:
            type_human(box, text, refind=lambda: _ig_find_dm_box(driver))
            return True
        except Exception as e:
            logger.warning(f"  ⚠️  Could not type the DM: {e}")
            return False

    lines = text.split("\n")
    for i, line in enumerate(lines):
        box = _ig_find_dm_box(driver)
        if not box:
            return False
        try:
            box.send_keys(line)
        except Exception:
            try:
                driver.execute_cdp_cmd("Input.insertText", {"text": line})
            except Exception:
                return False
        if i < len(lines) - 1:
            try:
                box.send_keys(Keys.SHIFT + Keys.ENTER)
            except Exception:
                try:
                    driver.execute_cdp_cmd("Input.insertText", {"text": "\n"})
                except Exception:
                    pass
        human_delay(0.2, 0.5)
    return True


def ig_send_dm_text(driver, text: str, handle: str) -> str:
    """Type and send the DM. Returns '' on success, else a short failure reason."""
    blocked = ig_messaging_blocked(driver)
    if blocked:
        logger.warning(f"  🚫 @{handle}: {blocked}")
        return blocked

    box = _ig_wait_dm_box(driver, handle)
    if not box:
        logger.warning(f"  ⚠️  DM text box not found for @{handle}")
        return "dm box missing"

    logger.info(f"  💬 Sending DM to @{handle} ({len(text)} chars)...")
    pace_action("DM")   # 60-150 s since the previous follow / DM
    if not _ig_type_dm(driver, text):
        return "could not type message"
    form_pause()   # 3-7 s after the form step

    sent = False
    try:
        for btn in driver.find_elements(
            By.XPATH,
            "//div[@role='button' and (normalize-space()='Send' or normalize-space()='send')]"
            " | //button[normalize-space()='Send' or normalize-space()='send']",
        ):
            if btn.is_displayed():
                click_pause()
                driver.execute_script("arguments[0].click();", btn)
                sent = True
                logger.info("  ✓ Clicked Send")
                break
    except Exception:
        pass

    if not sent:
        box = _ig_find_dm_box(driver)
        if not box:
            return "send failed"
        try:
            box.send_keys(Keys.RETURN)
            sent = True
            logger.info("  ✓ Message submitted via Enter")
        except Exception:
            return "send failed"

    human_delay(3.0, 5.0)
    check_blocked(driver, "after DM send", DM_LANE)   # 'Try again later' / 'Action blocked' -> stop the run
    blocked = ig_messaging_blocked(driver)
    if blocked:
        logger.warning(f"  🚫 @{handle}: {blocked} after send attempt")
        return blocked

    logger.info(f"  ✅ DM appears sent to @{handle}")
    return ""


def ig_send_dm_poster(driver, handle: str) -> str:
    """Send the campaign poster (campaign.json -> "poster") in the open DM thread via Instagram's own
    photo attach control. Returns '' on success, else a short failure reason. Nothing about the image is hard-coded."""
    import college_config as _cc
    blocked = ig_messaging_blocked(driver)
    if blocked:
        logger.warning(f"  🚫 @{handle}: {blocked}")
        return blocked
    if not _ig_wait_dm_box(driver, handle):
        logger.warning(f"  ⚠️  DM thread not ready for @{handle}")
        return "dm box missing"
    logger.info(f"  🖼  Sending poster DM to @{handle}: {os.path.basename(_cc.CAMPAIGN_POSTER_FILE)}")
    pace_action("DM")   # 60-150 s since the previous follow / DM
    box = _ig_find_dm_box(driver)
    # ONLY the chat composer's own photo control (the page also has a 'Create new post' uploader - never use it)
    composer_js = """
        const box = arguments[0];
        let c = box;
        for (let i = 0; i < 6 && c; i++, c = c.parentElement) {
          if (c.querySelector('svg[aria-label]') && c.querySelectorAll('svg[aria-label]').length >= 2) break;
        }
        return c || box.parentElement;"""
    composer = driver.execute_script(composer_js, box)
    # the thread can be the full inbox page or the small chat panel: count large images on the whole page
    # (tested 2026-12-10: counting inside the chat panel missed the delivered poster)
    count_js = """
        return [...document.querySelectorAll('img')].filter(i => {
          const r = i.getBoundingClientRect();
          return r.width > 150 && r.height > 150;
        }).length;"""
    imgs_before = driver.execute_script(count_js)
    diag_js = """
        const im = [...document.querySelectorAll('img')];
        const big = im.filter(i => { const r = i.getBoundingClientRect(); return r.width > 150 && r.height > 150; });
        return {all: im.length, big: big.length, blob: im.filter(i => (i.src || '').startsWith('blob:')).length,
                bigsrc: big.slice(-3).map(i => (i.src || '').slice(0, 40) + ' ' + Math.round(i.getBoundingClientRect().width)),
                rows: document.querySelectorAll('[role=row]').length, canv: document.querySelectorAll('canvas').length};"""
    logger.info(f"  🔎 poster check before: {driver.execute_script(diag_js)}")
    # the chat composer's input takes media (accept has audio/.mp4 and multiple=true); the 'image/jpeg' one is the feed uploader
    file_input = driver.execute_script(
        "return [...document.querySelectorAll('input[type=file]')].find(e => /audio|\\.mp4/i.test(e.accept || '') && e.multiple)"
        " || [...arguments[0].querySelectorAll('input[type=file]')].find(e => /audio|\\.mp4|\\.png/i.test(e.accept || '')) || null;",
        composer)
    if not file_input:
        btn = driver.execute_script("""
            return [...arguments[0].querySelectorAll('svg[aria-label]')].find(e =>
                /photo|video|image|gallery|attach/i.test(e.getAttribute('aria-label'))) || null;""", composer)
        if not btn:
            logger.warning(f"  🖼  No photo button in the DM chat bar for @{handle}")
            return "poster attach missing"
        logger.info(f"  🖼  Chat photo button: {btn.get_attribute('aria-label')}")
        # the photo button's own hidden file input sits next to it inside the composer
        file_input = driver.execute_script("""
            const b = arguments[0];
            for (let p = b.parentElement, i = 0; p && i < 6; p = p.parentElement, i++) {
              const f = p.querySelector('input[type=file]');
              if (f) return f;
            }
            return null;""", btn)
    if not file_input:
        logger.warning(f"  🖼  Chat photo button has no file input for @{handle}")
        return "poster attach missing"
    try:
        file_input.send_keys(_cc.CAMPAIGN_POSTER_FILE)
    except Exception as e:
        logger.warning(f"  🖼  Could not attach the poster: {str(e).splitlines()[0][:80]}")
        return "poster attach failed"
    form_pause()   # 3-7 s: preview in the chat bar
    # wrong uploader opened ('New photo post' dialog)? -> close it, report failure, never continue that flow
    if driver.execute_script("return /new photo post|create new post|crop/i.test(document.body.innerText.slice(0, 3000));"):
        logger.warning("  🖼  The feed-post uploader opened instead of the chat photo - closing it, poster NOT sent")
        try:
            driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
        except Exception:
            pass
        return "poster went to wrong uploader"
    logger.info("  🖼  Poster attached in the chat bar")
    try:
        driver.save_screenshot(os.path.join(LOG_DIR, f"ig_dm_poster_preview_{handle}.png"))
    except Exception:
        pass
    # Send = the composer's paper-plane icon (svg aria-label "Send"), not a text button; fallback Enter in the box
    sent = False
    send_btn = driver.execute_script("""
        const box = arguments[0];
        let c = box;
        for (let i = 0; i < 8 && c; i++, c = c.parentElement) {
          const s = [...c.querySelectorAll('svg[aria-label]')].find(e => /^send$/i.test(e.getAttribute('aria-label')));
          if (s) return s.closest('[role=button],button') || s.parentElement;
        }
        const t = [...document.querySelectorAll('div[role=button],button')].find(e =>
            /^send$/i.test((e.innerText || '').trim()) && e.offsetParent);
        return t || null;""", _ig_find_dm_box(driver) or box)
    if send_btn:
        try:
            click_pause()
            ActionChains(driver).move_to_element(send_btn).click().perform()
            sent = True
            logger.info("  ✓ Clicked the chat Send icon (poster)")
        except Exception as e:
            logger.info(f"  Send icon click failed ({str(e).splitlines()[0][:60]}) - trying Enter")
    if not sent:
        box = _ig_find_dm_box(driver)
        if box:
            try:
                click_pause()
                box.click()
                box.send_keys(Keys.RETURN)
                logger.info("  ✓ Poster submitted via Enter")
            except Exception:
                pass
    human_delay(6.0, 9.0)   # upload
    check_blocked(driver, "after poster DM", DM_LANE)
    blocked = ig_messaging_blocked(driver)
    if blocked:
        logger.warning(f"  🚫 @{handle}: {blocked} after poster send")
        return blocked
    logger.info(f"  🔎 poster check after: {driver.execute_script(diag_js)}")
    imgs_after = imgs_before
    for _ in range(4):   # upload can take a while
        imgs_after = driver.execute_script(count_js)
        if imgs_after > imgs_before:
            break
        human_delay(4.0, 6.0)
    if imgs_after <= imgs_before:
        logger.warning(f"  🖼  No new image visible in the chat with @{handle} - poster NOT confirmed")
        return "poster not confirmed"
    logger.info(f"  ✅ Poster DM appears sent to @{handle}")
    return ""


def ig_message_college(driver, conn, college: dict):
    """
    Open profile → optional Follow → read recent post captions → AI intro + competition pitch → DM.
    Returns (went_through: bool, status: str, message: str).
    """
    handle = college["handle"]
    open_page(driver, college["profile_url"], "college profile", DM_LANE)
    human_delay(5.0, 7.0)
    if not wait_for_human_check(driver):
        return False, "human check not cleared", ""
    ig_dismiss_popups(driver)
    human_delay(2.0, 3.0)

    unavailable = ig_profile_unavailable(driver)
    if unavailable:
        logger.warning(f"  ⚠️  @{handle}: {unavailable}")
        return False, unavailable, ""

    if IG_FOLLOW_PROFILE:
        ig_follow_profile(driver, handle)
        human_delay(1.5, 3.0)

    import college_config as _cc
    poster_dm = _cc.CAMPAIGN_POSTER_ENABLED and "dm" in _cc.CAMPAIGN_POSTER_TARGETS
    if poster_dm and not _cc.CAMPAIGN_POSTER_DM_WITH_TEXT:
        # campaign.json -> poster.dm_with_text false: the DM is the poster only (no AI text)
        record = f"[poster] {os.path.basename(_cc.CAMPAIGN_POSTER_FILE)}"
        open_err = ig_click_message_button(driver, handle)
        if open_err:
            return False, open_err, record
        ig_dismiss_popups(driver)
        human_delay(1.5, 2.5)
        send_err = ig_send_dm_poster(driver, handle)
        if send_err:
            return False, send_err, record
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, f"ig_college_dm_poster_{handle}.png"))
        except Exception:
            pass
        _beep()
        return True, "sent", record

    captions = ig_collect_post_captions(driver, handle, DM_CAPTIONS_TO_READ) if _cc.CAMPAIGN_DM_AI_INTRO else []
    recent_dms = get_recent_message_bodies(conn, 5)
    message, intro_source, intro = build_campaign_dm(
        college["college_name"], handle, captions, recent_dms,
    )
    logger.info(f"  📝 Personalized DM (intro via {intro_source}):\n{message}\n")

    open_err = ig_click_message_button(driver, handle)
    if open_err:
        return False, open_err, message
    ig_dismiss_popups(driver)
    human_delay(1.5, 2.5)

    send_err = ig_send_dm_text(driver, message, handle)
    if send_err:
        return False, send_err, message
    if poster_dm:   # poster.dm_with_text true: text first, then the poster in the same thread
        gap = random.uniform(60, 150)   # human speed: 60-150 s between two messages (AGENTS.md section 3)
        logger.info(f"  ⏳ Waiting {gap:.0f}s before the poster DM...")
        main_tab = driver.current_window_handle
        end_wait = time.time() + gap
        while time.time() < end_wait:   # keep the session alive; stay on the chat tab (2026-12-10: an Instagram
            time.sleep(min(20, max(0.5, end_wait - time.time())))   # 'login_sync' tab took over during the wait)
            try:
                if driver.current_window_handle != main_tab or len(driver.window_handles) > 1:
                    driver.switch_to.window(main_tab)
                driver.execute_script("return 1")
            except Exception as e:
                logger.warning(f"  ⚠  Browser session lost while waiting for the poster DM: {str(e).splitlines()[0][:80]}")
                return True, "sent (text only - session lost before poster)", message
        poster_err = ig_send_dm_poster(driver, handle)
        if not poster_err:
            message += f"\n[poster] {os.path.basename(_cc.CAMPAIGN_POSTER_FILE)}"

    try:
        driver.save_screenshot(os.path.join(LOG_DIR, f"ig_college_dm_{handle}.png"))
    except Exception:
        pass
    _beep()
    return True, "sent", message


def ig_most_recent_post(driver, handle: str, max_age_days: int):
    """Newest of the first 3 grid posts (a pinned post can sit first in the grid), by the post's own date.
    Returns (post_url, caption, iso_date) or None (no post with a caption, or newest older than max_age_days)."""
    from datetime import datetime, timezone
    profile_url = driver.current_url
    best = None
    for post_url in ig_load_recent_posts(driver, 3)[:3]:
        try:
            open_page(driver, post_url, "post page", DM_LANE)   # >= 6-15 s since the previous page load
            human_delay(3.5, 5.5)
            ig_dismiss_popups(driver)
            when = driver.execute_script(
                "const t = document.querySelector('main time[datetime], article time[datetime], time[datetime]');"
                "return t ? t.getAttribute('datetime') : '';") or ""
            caption = (ig_get_post_caption(driver) or "").strip()
            logger.info(f"  📰 {when[:10] or '?'} {post_url} | {caption[:90]}")
            if caption and (best is None or when > best[2]):
                best = (post_url, caption, when)
        except Exception as e:
            logger.debug(f"  post read error on {post_url}: {e}")
    try:
        open_page(driver, profile_url, "college profile", DM_LANE)
        human_delay(3.5, 5.0)
        ig_dismiss_popups(driver)
    except Exception:
        pass
    if best and best[2]:
        try:
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(best[2].replace("Z", "+00:00"))).days
            if age > max_age_days:
                logger.info(f"  📰 Newest post of @{handle} is {age} days old (limit {max_age_days})")
                return None
        except Exception:
            pass
    return best


def ig_appreciate_college(driver, conn, college: dict):
    """DM cycle day 1: open profile -> optional Follow -> most recent post -> DeepSeek appreciation DM.
    Returns (went_through, status, message, post_url). status 'ai unavailable' = nothing sent, retry next cycle."""
    import college_config as _cc
    handle = college["handle"]
    open_page(driver, college["profile_url"], "college profile", DM_LANE)
    human_delay(5.0, 7.0)
    if not wait_for_human_check(driver):
        return False, "human check not cleared", "", ""
    ig_dismiss_popups(driver)
    human_delay(2.0, 3.0)
    unavailable = ig_profile_unavailable(driver)
    if unavailable:
        logger.warning(f"  ⚠️  @{handle}: {unavailable}")
        return False, unavailable, "", ""
    if IG_FOLLOW_PROFILE:
        ig_follow_profile(driver, handle)
        human_delay(1.5, 3.0)
    post = ig_most_recent_post(driver, handle, _cc.DM_POST_MAX_AGE_DAYS)
    if not post:   # user 2026-12-10: no recent post -> still send a warm general greeting
        logger.info(f"  📰 @{handle}: no recent post with a caption - sending a general greeting instead")
        post = ("", "", "")
    post_url, caption, _when = post
    try:
        text, key_id = compose_appreciation_dm(college["college_name"], handle, caption, get_recent_appreciations(conn, 5))
    except Exception as e:
        logger.warning(f"  ⚠  Appreciation DM not written for @{handle}: {str(e)[:120]}")
        return False, "ai unavailable", "", post_url
    if key_id != "deepseek_key.json":   # user 2026-12-10: the appreciation is written by DeepSeek
        logger.warning(f"  ⚠  Appreciation came from {key_id}, not DeepSeek - not sent")
        return False, "ai unavailable", "", post_url
    logger.info(f"  📝 Appreciation DM (DeepSeek) for {post_url}:\n{text}\n")
    open_err = ig_click_message_button(driver, handle)
    if open_err:
        return False, open_err, text, post_url
    ig_dismiss_popups(driver)
    human_delay(1.5, 2.5)
    send_err = ig_send_dm_text(driver, text, handle)
    if send_err:
        return False, send_err, text, post_url
    try:
        driver.save_screenshot(os.path.join(LOG_DIR, f"ig_college_dm_appreciation_{handle}.png"))
    except Exception:
        pass
    _beep()
    return True, "appreciation sent", text, post_url


import re as _re_sl
_SESSION_LOST = _re_sl.compile(r"invalid session id|not connected to devtools|disconnected|no such window|"
                               r"target window already closed|chrome not reachable", _re_sl.I)


def _idle(driver, secs: float):
    """Wait without letting the browser connection go idle. On the Mac the DevTools link to Brave dropped
    after ~2 min of silence ('not connected to DevTools', 2026-12-10/11, three runs) - one tiny script call
    every 15 s keeps it open. Pacing is unchanged (same total wait)."""
    end = time.time() + secs
    while time.time() < end:
        time.sleep(min(15, max(0.2, end - time.time())))
        try:
            driver.execute_script("return 1")
        except Exception:
            pass


def run_task_college_messages(driver, conn, colleges, step="single"):
    logger.info("\n" + "=" * 60)
    logger.info(f"📨 Instagram College Direct Messages - step: {step}")
    logger.info("=" * 60)

    summary = {"sent": 0, "failed": 0, "skipped": {}, "results": [], "messages": []}
    skipped = summary["skipped"]

    def _result(college, status, went_through=False, message=""):
        summary["results"].append({
            "college": college["college_name"], "handle": college["handle"],
            "status": status, "messaging_went_through": int(went_through),
        })
        if message and went_through:
            summary["messages"].append((college["handle"], message))

    # 2026-12-21: no extra tab per run - use one tab and close the ones restored from earlier runs
    from college_utils import close_extra_tabs
    close_extra_tabs(driver, keep=1)
    human_delay(1.0, 2.0)

    try:
        open_page(driver, "https://www.instagram.com/", "home", DM_LANE)
        human_delay(5.0, 8.0)
        ig_dismiss_popups(driver)

        interacted_last = False
        reconnects = 0
        for idx, college in enumerate(colleges):
            handle = college["handle"]
            log_current_progress("DM Loop")
            logger.info("-" * 50)
            logger.info(f"  [{idx+1}/{len(colleges)}] {college['college_name']} (@{handle})")

            if step != "competition" and college_message_succeeded(conn, handle):
                skipped["already messaged"] = skipped.get("already messaged", 0) + 1
                _result(college, "skipped — already messaged", True)
                increment_progress(1)
                continue

            if idx > 0:
                wait_s = random.uniform(*(BETWEEN_COLLEGES_DELAY if interacted_last else SKIPPED_COLLEGE_DELAY))
                logger.info(f"  ⏳ Waiting {wait_s:.0f}s before next college...")
                _idle(driver, wait_s)

            post_url = ""
            for attempt in (1, 2):
                try:
                    if step == "appreciation":   # DM cycle day 1
                        went_through, status, message, post_url = ig_appreciate_college(driver, conn, college)
                    else:                         # day 2 (competition text + poster) or the single DM
                        went_through, status, message = ig_message_college(driver, conn, college)
                    break
                except InstagramBlocked:
                    raise
                except Exception as e:
                    if not _SESSION_LOST.search(str(e)) or reconnects >= 3 or attempt == 2:
                        raise
                    # Mac: the link to Brave sometimes drops (2026-12-10/11) - reconnect and redo this college
                    reconnects += 1
                    logger.warning(f"  🔌 Browser session lost ({str(e).splitlines()[0][:60]}) - reconnecting "
                                   f"({reconnects}/3) and retrying @{handle}")
                    try:
                        close_browser(driver)
                    except Exception:
                        pass
                    time.sleep(8)
                    driver = get_browser_for_task()
                    if not driver:
                        raise RuntimeError("could not reconnect to the browser")
                    summary["driver"] = driver
                    open_page(driver, "https://www.instagram.com/", "home", DM_LANE)
                    human_delay(5.0, 8.0)
                    ig_dismiss_popups(driver)
            if step == "appreciation" and status == "ai unavailable":
                pass   # nothing sent: not recorded, the college stays first in line for the next cycle
            elif step == "competition":
                record_competition(conn, handle, went_through, status)
                if went_through:
                    record_college_message(conn, handle, college["college_name"], message or "", True, "sent")
            else:
                # Always record so the next cycle continues from the next college (no re-picks)
                record_college_message(conn, handle, college["college_name"], message or "", went_through, status)
                if step == "appreciation" and went_through:
                    record_appreciation(conn, handle, college["college_name"], post_url, message)
            if went_through:
                try:
                    thread_url = driver.current_url if "/direct/" in (driver.current_url or "") else \
                        f"https://www.instagram.com/{handle}/"
                except Exception:
                    thread_url = f"https://www.instagram.com/{handle}/"
                from college_db import record_sent_link
                import college_config as _cc2
                record_sent_link("dm" if step == "single" else f"dm_{step}",
                                 _cc2.IG_MY_USERNAME or "internsafar2026", handle, thread_url)
                logger.info(f"  🔗 DM link: {thread_url}")
            interacted_last = True
            if went_through:
                summary["sent"] += 1
                _result(college, "messaged", True, message)
            else:
                summary["failed"] += 1
                skipped[status] = skipped.get(status, 0) + 1
                _result(college, f"failed — {status}", False, message)

            increment_progress(1)
            if summary["sent"] >= MESSAGES_PER_RUN:
                logger.info(f"  🎯 Reached {summary['sent']} messages — stopping run")
                break
    except Exception as e:
        logger.error(f"  ❌ College DM task error: {e}")
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, "ig_college_dm_error.png"))
        except Exception:
            pass

    logger.info(f"  📨 College DMs done — sent: {summary['sent']}, failed: {summary['failed']}")
    if skipped:
        logger.info("  ⏭ Outcomes: " + ", ".join(f"{k}: {v}" for k, v in skipped.items()))
    return summary


def build_summary(summary, login_status_msg, pitch_preview: str):
    skipped_text = ", ".join(f"{k}: {v}" for k, v in summary["skipped"].items()) or "none"
    lines = [
        "=" * 60,
        "       INSTAGRAM COLLEGE DIRECT MESSAGES SUMMARY",
        "=" * 60,
        f" Browser                 : {BROWSER_NAME}",
        f" Login Status            : {login_status_msg}",
        f" Campaign                : {CAMPAIGN_NAME}",
        f" Captchas / Human Checks : {HUMAN_CHECKS['count']} (solved manually)",
        f" Target Messages / Run   : {MESSAGES_PER_RUN}",
        f" Messages Sent           : {summary['sent']}",
        f" Messages Failed         : {summary['failed']}",
        f" Outcomes                : {skipped_text}",
        "=" * 60,
        " COMPETITION PITCH (after personalized intro):",
        pitch_preview,
        "=" * 60,
    ]
    if summary["results"]:
        lines.append(" COLLEGE DETAILS:")
        for idx, item in enumerate(summary["results"], 1):
            flag = "messaging_went_through=1" if item["messaging_went_through"] else "messaging_went_through=0"
            lines.append(f"   {idx}. {item['college']} (@{item['handle']}) [{item['status']}] ({flag})")
    else:
        lines.append(" COLLEGE DETAILS: None this cycle")
    if summary.get("messages"):
        lines.append("=" * 60)
        lines.append(" MESSAGES SENT:")
        for idx, (handle, msg) in enumerate(summary["messages"], 1):
            lines.append(f"\n --- DM {idx} (@{handle}) ---\n{msg}")
    lines.append("=" * 60)
    return "\n".join(lines)


def main():
    global MESSAGES_PER_RUN
    logger.info("\n" + "=" * 60)
    logger.info(f"🚀 RUNNING: Instagram College DMs ({CAMPAIGN_NAME}) — {BROWSER_NAME}")
    logger.info("=" * 60)
    logger.info(f"  📝 Log file: {SUITE_LOG}")
    logger.info(f"  ⚙️  Settings: {RUN_SETTINGS_PATH}")
    logger.info(f"  ⚙️  Messages per run: {MESSAGES_PER_RUN}")

    import sys as _sys
    from pathlib import Path as _P; _sys.path.insert(0, str(next(p for p in _P(__file__).resolve().parents if p.name == "Claudes")))
    try:
        from ntfy_notifier import notify_start, notify_done, notify_error
        notify_start(f"Instagram college messages (@{college_config.IG_MY_USERNAME}, {CAMPAIGN_NAME[:40]})",
                     f"{MESSAGES_PER_RUN} messages target")
    except Exception:
        notify_start = notify_done = notify_error = lambda *a, **k: None

    pitch = build_dm_pitch()
    if not pitch:
        logger.error("❌ No campaign body/footer to send as a DM")
        return 1
    log_ai_provider_config()
    logger.info(
        "  📝 Each DM = AI institute intro (from recent post captions) "
        "+ competition pitch below:\n"
        f"{pitch}\n"
    )

    if "--preview" in sys.argv:
        sample_name = "Sample Institute of Technology"
        sample_handle = "sample_college"
        sample_captions = [
            "Our students won first prize at the national level hackathon.",
            "Industrial visit of Mechanical Engineering students to a manufacturing plant.",
        ]
        msg, src, intro = build_campaign_dm(sample_name, sample_handle, sample_captions, [])
        logger.info(f"👀 PREVIEW sample DM (intro via {src}):\n{msg}\n")
        logger.info("👀 PREVIEW only — no browser, no messages sent")
        return 0

    if not guard_start(DM_LANE):   # a recent Instagram block (any lane) keeps every run stopped for 45 min
        return 3

    conn = init_comments_db()
    all_colleges = load_colleges(COLLEGES_CSV)
    step = "single"
    if college_config.DM_SEQUENCE_ENABLED:   # campaign.json "dm_sequence": 2-day cycle
        cap = MESSAGES_PER_RUN if "--max" in sys.argv else college_config.DM_CYCLE_SIZE
        due = colleges_due_competition(conn, college_config.DM_CYCLE_SIZE)
        if due:
            step = "competition"
            by_handle = {c["handle"]: c for c in all_colleges}
            colleges = [by_handle.get(h) or {"handle": h, "college_name": n, "profile_url": f"https://www.instagram.com/{h}/"}
                        for h, n in due]
            MESSAGES_PER_RUN = min(cap, len(colleges))
            logger.info(f"  📋 DM cycle day 2: competition DM + poster to {len(colleges)} college(s) appreciated earlier")
        else:
            left = college_config.DM_CYCLE_SIZE - appreciations_sent_today(conn)
            if left <= 0 and "--max" not in sys.argv:
                logger.info("  ✅ Today's appreciation DMs are done - the competition DMs go out on the next run tomorrow")
                conn.close()
                return 0
            step = "appreciation"
            colleges = colleges_for_messaging(conn, all_colleges)
            MESSAGES_PER_RUN = min(cap, max(left, 1))
            logger.info(f"  📋 DM cycle day 1: appreciation DM to up to {MESSAGES_PER_RUN} new college(s) "
                        f"({len(colleges)} eligible)")
    else:
        colleges = colleges_for_messaging(conn, all_colleges)
        logger.info(f"  📋 {len(colleges)} college(s) eligible for messaging (CSV order, comments-limited first)")

    if not colleges:
        logger.warning("  ⚠️  No colleges left to message")
        speak_text("College messages: nothing to send.")
        conn.close()
        return 0

    set_total_progress(min(len(colleges), MESSAGES_PER_RUN * 3))
    log_current_progress()

    driver = get_browser_for_task()
    if not driver:
        logger.error(f"❌ Fatal: Could not launch or connect {BROWSER_NAME} for Instagram.")
        notify_error(f"Instagram college messages (@{college_config.IG_MY_USERNAME}, {CAMPAIGN_NAME[:40]})",
                     f"Fatal: Could not connect to {BROWSER_NAME}")
        conn.close()
        return 1

    my_handle = get_logged_in_username(driver)
    login_status_msg = f"Logged in as @{my_handle}" if my_handle else "Logged in"

    summary = {"sent": 0, "failed": 0, "skipped": {}, "results": [], "messages": []}
    try:
        summary = run_task_college_messages(driver, conn, colleges, step)
        driver = summary.get("driver") or driver   # a reconnect may have replaced it
    except InstagramBlocked as e:
        logger.error(f"🛑 Instagram block ('{e}') — run stopped. No retry for 45 minutes.")
        speak_text("Instagram blocked the action. College messages stopped.")
        notify_error(f"Instagram college messages (@{college_config.IG_MY_USERNAME}, {CAMPAIGN_NAME[:40]})", f"Instagram block: {e} — run stopped")
        return 2
    finally:
        logger.info("🧹 Cleaning up and closing browser...")
        close_browser(driver)
        conn.close()

    summary_text = build_summary(summary, login_status_msg, pitch)
    logger.info("\n" + summary_text + "\n")
    send_report_email(summary_text, summary["sent"], SUITE_LOG)
    speak_text(f"College messages finished. {summary['sent']} messages sent.")
    notify_done(f"Instagram college messages (@{college_config.IG_MY_USERNAME}, {CAMPAIGN_NAME[:40]})",
                f"{summary['sent']} {step} DM(s) sent, {summary['failed']} failed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
