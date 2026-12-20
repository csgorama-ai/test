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
import winsound

os.environ["COLLEGE_BROWSER"] = "avast"
os.environ["COLLEGE_RUN_SETTINGS"] = "run_settings_dm.json"
os.environ["COLLEGE_LOG_PREFIX"] = "college_messages"

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

import college_config
from college_config import (
    logger, LOG_DIR, SUITE_LOG, COLLEGES_CSV, RUN_SETTINGS_PATH, BROWSER_NAME,
    CAMPAIGN_NAME, CAMPAIGN_BODY, CAMPAIGN_FOOTER, CAMPAIGN_FALLBACKS,
    MESSAGES_PER_RUN, IG_FOLLOW_PROFILE, IG_RECENT_POSTS_WINDOW,
    COLLEGE_SKIP_RECHECK_DAYS, COLLEGE_NOT_FOUND_RECHECK_DAYS,
    BETWEEN_COLLEGES_DELAY, SKIPPED_COLLEGE_DELAY,
    increment_progress, log_current_progress, set_total_progress,
)
from college_utils import (
    get_browser_for_task, close_browser, human_delay, speak_text, send_report_email,
    load_colleges, wait_for_human_check, get_logged_in_username, HUMAN_CHECKS,
)
from college_db import (
    init_comments_db, college_skipped_recently, get_skip_reason,
    college_message_succeeded, college_already_messaged, record_college_message,
    get_recent_message_bodies,
)
from college_suite import (
    ig_dismiss_popups, ig_profile_unavailable, ig_follow_profile,
    ig_load_recent_posts, ig_get_post_caption,
)
from college_prompts import log_ai_provider_config, build_campaign_dm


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
            driver.get(post_url)
            human_delay(3.5, 5.5)
            ig_dismiss_popups(driver)
            caption = (ig_get_post_caption(driver) or "").strip()
            if caption:
                captions.append(caption)
                logger.info(f"  ðŸ“° Caption for intro: {caption[:120]}{'...' if len(caption) > 120 else ''}")
            else:
                logger.info("  ðŸ“° Caption: (none)")
        except Exception as e:
            logger.debug(f"  caption read error on {post_url}: {e}")
    try:
        driver.get(profile_url)
        human_delay(3.5, 5.0)
        ig_dismiss_popups(driver)
    except Exception:
        pass
    logger.info(f"  ðŸ“° Collected {len(captions)} caption(s) from @{handle} for DM intro")
    return captions


def colleges_for_messaging(conn, all_colleges):
    """
    Colleges not yet attempted for DMs, in CSV order.
    Any prior college_messages row (success or failure) advances the sequence so the
    next cycle continues from the next unprocessed college (e.g. 1â€“5 done â†’ start at 6th).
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
        logger.info(f"  â­ Skipping {already_tried} college(s) already attempted for DMs (continuing sequence)")
    if skipped_block:
        logger.info(f"  â­ Skipping {skipped_block} private / not-found college(s)")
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
            human_delay(0.6, 1.2)
            try:
                btn.click()
            except Exception:
                driver.execute_script("arguments[0].click();", btn)
            human_delay(3.0, 5.0)
            return ""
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

    # Fallback: profile Options (â‹¯) â†’ Send message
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
                try:
                    item.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", item)
                human_delay(3.0, 5.0)
                return ""
    except Exception as e:
        logger.debug(f"  Optionsâ†’Send message error: {e}")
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

    logger.warning(f"  âš ï¸  Message button not found on @{handle}")
    return "message button missing"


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


def _ig_type_dm(driver, text: str) -> bool:
    box = _ig_find_dm_box(driver)
    if not box:
        return False
    try:
        box.click()
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", box)
        except Exception:
            return False
    human_delay(0.8, 1.5)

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
        logger.warning(f"  ðŸš« @{handle}: {blocked}")
        return blocked

    box = _ig_find_dm_box(driver)
    if not box:
        logger.warning(f"  âš ï¸  DM text box not found for @{handle}")
        return "dm box missing"

    logger.info(f"  ðŸ’¬ Sending DM to @{handle} ({len(text)} chars)...")
    if not _ig_type_dm(driver, text):
        return "could not type message"
    human_delay(1.0, 2.0)

    sent = False
    try:
        for btn in driver.find_elements(
            By.XPATH,
            "//div[@role='button' and (normalize-space()='Send' or normalize-space()='send')]"
            " | //button[normalize-space()='Send' or normalize-space()='send']",
        ):
            if btn.is_displayed():
                driver.execute_script("arguments[0].click();", btn)
                sent = True
                logger.info("  âœ“ Clicked Send")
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
            logger.info("  âœ“ Message submitted via Enter")
        except Exception:
            return "send failed"

    human_delay(3.0, 5.0)
    blocked = ig_messaging_blocked(driver)
    if blocked:
        logger.warning(f"  ðŸš« @{handle}: {blocked} after send attempt")
        return blocked

    logger.info(f"  âœ… DM appears sent to @{handle}")
    return ""


def ig_message_college(driver, conn, college: dict):
    """
    Open profile â†’ optional Follow â†’ read recent post captions â†’ AI intro + competition pitch â†’ DM.
    Returns (went_through: bool, status: str, message: str).
    """
    handle = college["handle"]
    driver.get(college["profile_url"])
    human_delay(5.0, 7.0)
    if not wait_for_human_check(driver):
        return False, "human check not cleared", ""
    ig_dismiss_popups(driver)
    human_delay(2.0, 3.0)

    unavailable = ig_profile_unavailable(driver)
    if unavailable:
        logger.warning(f"  âš ï¸  @{handle}: {unavailable}")
        return False, unavailable, ""

    if IG_FOLLOW_PROFILE:
        ig_follow_profile(driver, handle)
        human_delay(1.5, 3.0)

    captions = ig_collect_post_captions(driver, handle, DM_CAPTIONS_TO_READ)
    recent_dms = get_recent_message_bodies(conn, 5)
    message, intro_source, intro = build_campaign_dm(
        college["college_name"], handle, captions, recent_dms,
    )
    logger.info(f"  ðŸ“ Personalized DM (intro via {intro_source}):\n{message}\n")

    open_err = ig_click_message_button(driver, handle)
    if open_err:
        return False, open_err, message
    ig_dismiss_popups(driver)
    human_delay(1.5, 2.5)

    send_err = ig_send_dm_text(driver, message, handle)
    if send_err:
        return False, send_err, message

    try:
        driver.save_screenshot(os.path.join(LOG_DIR, f"ig_college_dm_{handle}.png"))
    except Exception:
        pass
    try:
        winsound.Beep(800, 250)
        winsound.Beep(1200, 250)
    except Exception:
        pass
    return True, "sent", message


def run_task_college_messages(driver, conn, colleges):
    logger.info("\n" + "=" * 60)
    logger.info("ðŸ“¨ Instagram College Direct Messages")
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

    logger.info("  âž• Opening new tab for Instagram...")
    driver.execute_script("window.open('');")
    human_delay(1.0, 2.0)
    driver.switch_to.window(driver.window_handles[-1])

    try:
        driver.get("https://www.instagram.com/")
        human_delay(5.0, 8.0)
        ig_dismiss_popups(driver)

        interacted_last = False
        for idx, college in enumerate(colleges):
            handle = college["handle"]
            log_current_progress("DM Loop")
            logger.info("-" * 50)
            logger.info(f"  [{idx+1}/{len(colleges)}] {college['college_name']} (@{handle})")

            if college_message_succeeded(conn, handle):
                skipped["already messaged"] = skipped.get("already messaged", 0) + 1
                _result(college, "skipped â€” already messaged", True)
                increment_progress(1)
                continue

            if idx > 0:
                wait_s = random.uniform(*(BETWEEN_COLLEGES_DELAY if interacted_last else SKIPPED_COLLEGE_DELAY))
                logger.info(f"  â³ Waiting {wait_s:.0f}s before next college...")
                time.sleep(wait_s)

            went_through, status, message = ig_message_college(driver, conn, college)
            # Always record so the next cycle continues from the next college (no re-picks)
            record_college_message(conn, handle, college["college_name"], message or "", went_through, status)
            interacted_last = True
            if went_through:
                summary["sent"] += 1
                _result(college, "messaged", True, message)
            else:
                summary["failed"] += 1
                skipped[status] = skipped.get(status, 0) + 1
                _result(college, f"failed â€” {status}", False, message)

            increment_progress(1)
            if summary["sent"] >= MESSAGES_PER_RUN:
                logger.info(f"  ðŸŽ¯ Reached {summary['sent']} messages â€” stopping run")
                break
    except Exception as e:
        logger.error(f"  âŒ College DM task error: {e}")
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, "ig_college_dm_error.png"))
        except Exception:
            pass

    logger.info(f"  ðŸ“¨ College DMs done â€” sent: {summary['sent']}, failed: {summary['failed']}")
    if skipped:
        logger.info("  â­ Outcomes: " + ", ".join(f"{k}: {v}" for k, v in skipped.items()))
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
    logger.info("\n" + "=" * 60)
    logger.info(f"ðŸš€ RUNNING: Instagram College DMs ({CAMPAIGN_NAME}) â€” {BROWSER_NAME}")
    logger.info("=" * 60)
    logger.info(f"  ðŸ“ Log file: {SUITE_LOG}")
    logger.info(f"  âš™ï¸  Settings: {RUN_SETTINGS_PATH}")
    logger.info(f"  âš™ï¸  Messages per run: {MESSAGES_PER_RUN}")

    import sys as _sys
    from pathlib import Path as _P; _sys.path.insert(0, str(next(p for p in _P(__file__).resolve().parents if p.name == "Claudes")))
    try:
        from ntfy_notifier import notify_start, notify_done, notify_error
        notify_start(f"IG College DMs ({CAMPAIGN_NAME[:20]})",
                     f"{MESSAGES_PER_RUN} messages target")
    except Exception:
        notify_start = notify_done = notify_error = lambda *a, **k: None

    pitch = build_dm_pitch()
    if not pitch:
        logger.error("âŒ No campaign body/footer to send as a DM")
        return 1
    log_ai_provider_config()
    logger.info(
        "  ðŸ“ Each DM = AI institute intro (from recent post captions) "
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
        logger.info(f"ðŸ‘€ PREVIEW sample DM (intro via {src}):\n{msg}\n")
        logger.info("ðŸ‘€ PREVIEW only â€” no browser, no messages sent")
        return 0

    conn = init_comments_db()
    all_colleges = load_colleges(COLLEGES_CSV)
    colleges = colleges_for_messaging(conn, all_colleges)
    logger.info(f"  ðŸ“‹ {len(colleges)} college(s) eligible for messaging (CSV order, comments-limited first)")

    if not colleges:
        logger.warning("  âš ï¸  No colleges left to message")
        speak_text("College messages: nothing to send.")
        conn.close()
        return 0

    set_total_progress(min(len(colleges), MESSAGES_PER_RUN * 3))
    log_current_progress()

    driver = get_browser_for_task()
    if not driver:
        logger.error(f"âŒ Fatal: Could not launch or connect {BROWSER_NAME} for Instagram.")
        notify_error(f"IG College DMs ({CAMPAIGN_NAME[:20]})",
                     f"Fatal: Could not connect to {BROWSER_NAME}")
        conn.close()
        return 1

    my_handle = get_logged_in_username(driver)
    login_status_msg = f"Logged in as @{my_handle}" if my_handle else "Logged in"

    summary = {"sent": 0, "failed": 0, "skipped": {}, "results": [], "messages": []}
    try:
        summary = run_task_college_messages(driver, conn, colleges)
    finally:
        logger.info("ðŸ§¹ Cleaning up and closing browser...")
        close_browser(driver)
        conn.close()

    summary_text = build_summary(summary, login_status_msg, pitch)
    logger.info("\n" + summary_text + "\n")
    send_report_email(summary_text, summary["sent"], SUITE_LOG)
    speak_text(f"College messages finished. {summary['sent']} messages sent.")
    notify_done(f"IG College DMs ({CAMPAIGN_NAME[:20]})",
                f"{summary['sent']} messages sent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
