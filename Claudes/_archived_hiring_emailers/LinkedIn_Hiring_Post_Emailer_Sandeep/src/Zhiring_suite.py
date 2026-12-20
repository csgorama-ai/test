#!/usr/bin/env python3
# Zhiring_suite.py  (LinkedIn_Hiring_Post_Emailer_Sandeep)
"""
LinkedIn Hiring Post Emailer — Sandeep's second LinkedIn account.

Same logic as the original LinkedIn_Hiring_Post_Emailer, but uses a
send-and-rest loop to keep LinkedIn continuous uptime low:

  After every successfully sent application email:
    1. Close Firefox completely.
    2. Wait REST_SECONDS (default 5 minutes).
    3. Reopen Firefox and continue from where it left off.

  Profiles are still scanned in full to collect post links; the
  browser is only closed/reopened at the point an email is actually sent.
  Non-email outcomes (skipped, not relevant, no email in post, etc.) do
  not trigger a browser restart.

Usage:
    python Zhiring_suite.py                 normal cycle
    python Zhiring_suite.py --dry-run       everything except sending / DB writes
    python Zhiring_suite.py --test-email    sample post -> AI email -> sent to test_recipient
    python Zhiring_suite.py --test-post URL real post -> AI email -> sent to test_recipient
    python Zhiring_suite.py --check-smtp    verify Gmail app password only
"""
import sys
import time
import random
import argparse
from datetime import datetime

from Zhiring_config import (
    logger, SUITE_LOG, SETTINGS, SOURCES, LINKEDIN_FEED_URL,
    MAX_APPLICATIONS_PER_CYCLE, MAX_PROFILE_MINUTES,
    DRY_RUN_DEFAULT, TEST_RECIPIENT, SENDER_EMAIL, CV_PATH, CV_ATTACHMENT_NAME
)
from Zhiring_db import init_hiring_db, count_applications
from Zhiring_utils import (
    speak_text, cleanup_leftover_browsers as _ff_cleanup,
    check_smtp_login, send_application_email, send_summary_email, build_signature
)
from chrome_utils import get_browser_for_task, close_browser, cleanup_leftover_browsers
from Zhiring_prompts import (
    log_ai_provider_config, log_ai_call_summary, ai_call_summary_lines, extract_emails,
    judge_hiring_post, compose_application_email
)
from Zhiring_tasks import process_post, collect_post_links
from Zhiring_utils import is_fatal_driver_error


# ==================== SEND-AND-REST SETTINGS ====================
# Read from hiring_email_settings.json; fall back to safe defaults.
# rest_after_every_n_emails : close Firefox and pause after this many
#   emails sent in a row. 1 = pause after every email (current default).
#   Change to 2 (or more) whenever you want a longer uninterrupted session.
REST_SECONDS             = int(SETTINGS.get("rest_between_batches_seconds", 300))
REST_AFTER_EVERY_N_EMAILS = int(SETTINGS.get("rest_after_every_n_emails", 1))


SAMPLE_HIRING_POST = """🚀 WE'RE HIRING: Senior IT Program Manager (Remote – India)

Our client, a fast-growing telecom software company, is looking for a Senior IT Program Manager
to lead delivery of OSS/BSS and billing transformation programs for global customers.

What you'll do:
• Own end-to-end delivery of multi-million-dollar programs across distributed teams
• Manage budgets, vendors, risks and executive stakeholder reporting
• Set up PMO governance and delivery metrics

What we're looking for:
• 15+ years in IT program / delivery management, PMP preferred
• Telecom OSS/BSS or billing domain experience
• Experience leading teams across US, Europe and India

📍 Remote (India) | Full-time
📩 Interested candidates, please send your CV to careers@talentbridge-demo.io with the subject
"Senior IT Program Manager – <Your Name>".
#hiring #programmanager #telecom"""


def _enabled_sources():
    """[(name, url, is_feed)] from config/hiring_sources.json."""
    profiles = [p for p in SOURCES.get("profiles", []) if p.get("enabled", True) and p.get("url")]
    if SOURCES.get("shuffle_profiles", True):
        random.shuffle(profiles)
    sources = []
    for p in profiles:
        url = p["url"].split("?")[0].rstrip("/")
        if "/recent-activity/" not in url:
            url = f"{url}/recent-activity/all/"
        else:
            url = url + "/"
        sources.append((p.get("name") or url, url, False))
    if SOURCES.get("scan_home_feed", False):
        sources.append(("My LinkedIn feed", LINKEDIN_FEED_URL, True))
    return sources


def run_test_email():
    """No browser: judge + compose on SAMPLE_HIRING_POST and send to the test recipient."""
    logger.info(f"🧪 TEST EMAIL — sample hiring post → {TEST_RECIPIENT}")
    emails = extract_emails(SAMPLE_HIRING_POST)
    logger.info(f"  📧 Emails extracted from sample post: {emails}")
    verdict = judge_hiring_post(SAMPLE_HIRING_POST, emails)
    if verdict is None:
        logger.error("  ❌ AI verdict unavailable (DeepSeek and NVIDIA both failed)")
        return False
    logger.info(f"  🧠 Final verdict: decision={verdict['decision']} ({verdict['decision_reason']}) | "
                f"{verdict['job_title']} @ {verdict['company']} | {verdict['relevance_reason'][:200]}")
    draft = compose_application_email(SAMPLE_HIRING_POST, verdict)
    if not draft:
        logger.error("  ❌ Email composition failed")
        return False
    subject, body = draft
    subject = f"[TEST] {subject}"
    logger.info(f"  Subject : {subject}")
    logger.info(f"  Body    :\n{body}\n\n{build_signature()}")
    ok = send_application_email(TEST_RECIPIENT, subject, body)
    speak_text("Test email sent." if ok else "Test email failed.")
    return ok


def run_test_post(post_url: str, dry_run: bool):
    """Evaluate one real post; the composed email goes to the test recipient (nothing recorded)."""
    conn = init_hiring_db()
    driver = browser_win = None
    try:
        driver, browser_win = get_browser_for_task()
        if not driver:
            logger.error("❌ Could not launch or connect Firefox.")
            return False
        res = process_post(driver, conn, post_url, "test-post", dry_run=dry_run, test_recipient=TEST_RECIPIENT)
        logger.info(f"  🧪 Test-post result: {res['status']} — {res['reason']}")
        return res["status"] in ("test_sent", "dry_run")
    finally:
        if driver or browser_win:
            close_browser(driver, browser_win)
        conn.close()


def log_cycle_summary(conn, all_results, applied, dry_run, started_at, restarts,
                      title="HIRING POST EMAILER SUMMARY (SANDEEP)"):
    """Log the run summary and email it (with the log attached) to summary_email_to."""
    finished_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    lines = [f"📋 {title}", "=" * 60,
             f"  Started  : {started_at}   Finished: {finished_at}",
             f"  Rest mode: every {REST_AFTER_EVERY_N_EMAILS} email(s) → close Firefox, "
             f"pause {REST_SECONDS}s, reopen  |  restarts this cycle: {restarts}"]
    for r in all_results:
        v = r.get("verdict") or {}
        job = f" | {v.get('job_title')} @ {v.get('company')}" if v.get("job_title") else ""
        to = f" → {r['apply_email']}" if r.get("apply_email") else ""
        lines.append(f"  {r['status']:<10} {r['reason'][:60]:<60}{job}{to}")
        lines.append(f"             {r['post_url']}")
    lines.append(f"  Posts evaluated this cycle : {len(all_results)}")
    lines.append(f"  Applications this cycle    : {applied}" + ("  (dry run)" if dry_run else ""))
    lines.append(f"  Applications all-time      : {count_applications(conn)}")
    lines += ai_call_summary_lines()
    lines.append(f"  Log: {SUITE_LOG}")

    logger.info("\n" + "=" * 60)
    for line in lines:
        logger.info(line)
    logger.info("=" * 60)

    subject = (f"{'[DRY RUN] ' if dry_run else ''}{title.title()} — {applied} application"
               f"{'' if applied == 1 else 's'} — {finished_at}")
    send_summary_email(subject, "\n".join(lines), SUITE_LOG)


def run_cycle(dry_run: bool):
    """
    Main cycle. Iterates over all sources post-by-post. After every
    REST_AFTER_EVERY_N_EMAILS successfully sent emails:
      - close Firefox
      - pause REST_SECONDS
      - reopen Firefox and continue from the next pending post
    Non-sending outcomes (skipped, not relevant, no email) do not
    trigger a browser restart.
    """
    started_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    conn = init_hiring_db()
    all_results, applied, restarts = [], 0, 0
    # emails sent since the last browser restart (resets after each restart)
    sent_since_restart = 0

    try:
        sources = _enabled_sources()
        if not sources:
            logger.warning("⚠️ No enabled sources in config/hiring_sources.json")
            return
        logger.info(f"  Total sources this cycle  : {len(sources)}")
        logger.info(f"  Rest after every N emails : {REST_AFTER_EVERY_N_EMAILS}")
        logger.info(f"  Rest duration             : {REST_SECONDS}s "
                    f"({REST_SECONDS // 60}m {REST_SECONDS % 60}s)")
        logger.info(f"  Target applications       : {MAX_APPLICATIONS_PER_CYCLE}")

        # Collect all post links upfront per source, carrying the driver
        # across sources so we only restart when an email is actually sent.
        driver, browser_win = get_browser_for_task()
        if not driver:
            logger.error("❌ Fatal: Could not launch or connect Firefox.")
            speak_text("Hiring emailer could not connect to Firefox.")
            return

        deadline = time.time() + MAX_PROFILE_MINUTES * 60
        logger.info(f"  Profile time limit         : {MAX_PROFILE_MINUTES:g} min")

        for src_idx, (name, url, is_feed) in enumerate(sources):
            if applied >= MAX_APPLICATIONS_PER_CYCLE:
                logger.info(f"  🎯 Reached {applied} applications — stopping")
                break
            if time.time() >= deadline:
                logger.info(f"  ⏱️ Profile time limit ({MAX_PROFILE_MINUTES:g} min) reached — "
                            f"{len(sources) - src_idx} source(s) left for later cycles")
                break

            logger.info(f"\n{'='*60}")
            logger.info(f"  👤 SOURCE {src_idx+1}/{len(sources)}: {name}")
            logger.info(f"{'='*60}")

            try:
                links = collect_post_links(driver, conn, url, is_feed=is_feed)
            except Exception as e:
                logger.error(f"  ❌ Could not collect posts from {name}: {e}")
                if is_fatal_driver_error(driver, e):
                    logger.error("  ❌ Fatal driver error — stopping cycle")
                    break
                continue

            for post_idx, (permalink, preview, author) in enumerate(links, 1):
                if applied >= MAX_APPLICATIONS_PER_CYCLE:
                    break
                if time.time() >= deadline:
                    logger.info(f"  ⏱️ Profile time limit ({MAX_PROFILE_MINUTES:g} min) reached — "
                                f"stopping mid-source")
                    break

                logger.info(f"\n  🔎 [{post_idx}/{len(links)}] Opening post: {permalink}")
                try:
                    res = process_post(driver, conn, permalink, name,
                                       author or name, dry_run=dry_run)
                except Exception as e:
                    logger.error(f"  ❌ Error processing post: {e}")
                    if is_fatal_driver_error(driver, e):
                        logger.error("  ❌ Fatal driver error — stopping cycle")
                        # close whatever we have and bail out
                        try:
                            close_browser(driver, browser_win)
                        except Exception:
                            pass
                        driver, browser_win = None, None
                        break
                    continue

                all_results.append(res)

                if res["status"] in ("applied", "dry_run"):
                    applied += 1
                    sent_since_restart += 1
                    logger.info(f"  ✅ Application #{applied} sent "
                                f"({sent_since_restart} since last restart)")
                    try:
                        from ntfy_notifier import notify_progress
                        notify_progress("LinkedIn Hiring Emailer (Sandeep)",
                                        f"Email #{applied} sent — {plan.get('job_title','') or 'job'} @ {plan.get('company','') or '?'}")
                    except Exception:
                        pass

                    # Close Firefox and rest after every N sent emails
                    if sent_since_restart >= REST_AFTER_EVERY_N_EMAILS and applied < MAX_APPLICATIONS_PER_CYCLE:
                        logger.info(f"\n  ⏸️  {sent_since_restart} email(s) sent — closing Firefox.")
                        logger.info(f"  ⏳ Resting {REST_SECONDS}s "
                                    f"({REST_SECONDS // 60}m {REST_SECONDS % 60}s)...")
                        speak_text(f"Email sent. Resting {REST_SECONDS // 60} minutes before continuing.")
                        close_browser(driver, browser_win)
                        driver, browser_win = None, None
                        restarts += 1
                        sent_since_restart = 0
                        time.sleep(REST_SECONDS)
                        logger.info("  ▶️  Reopening Firefox to continue...")
                        driver, browser_win = get_browser_for_task()
                        if not driver:
                            logger.error("  ❌ Could not reopen Firefox — stopping cycle")
                            break
                        # After reopening, remaining posts in this source's link list
                        # are still valid URLs — navigate directly to each one.

                if driver is None:
                    break   # fatal error or reopen failed — exit source loop too

            if driver is None:
                break
            if time.time() >= deadline:
                break

        # Close browser at the end of the cycle (if still open)
        if driver or browser_win:
            logger.info("🧹 Closing browser at end of cycle...")
            close_browser(driver, browser_win)

    except KeyboardInterrupt:
        logger.info("\n⚠️  Interrupted by user")
        speak_text("Hiring emailer interrupted.")
    except Exception as e:
        logger.error(f"❌ Cycle aborted: {e}")
    finally:
        log_cycle_summary(conn, all_results, applied, dry_run, started_at, restarts)
        conn.close()

    if applied:
        speak_text(f"Hiring emailer finished. {applied} application"
                   + ("s" if applied > 1 else "")
                   + (" drafted in dry run." if dry_run else " sent."))
    else:
        speak_text("Hiring emailer finished. No new relevant hiring post with an email was found.")


def main():
    parser = argparse.ArgumentParser(description="LinkedIn Hiring Post Emailer (Sandeep)")
    parser.add_argument("--dry-run", action="store_true", help="do not send email or write to the DB")
    parser.add_argument("--test-email", action="store_true",
                        help=f"send a sample AI application to {TEST_RECIPIENT}")
    parser.add_argument("--test-post", metavar="URL",
                        help=f"evaluate one post URL; email goes to {TEST_RECIPIENT}")
    parser.add_argument("--check-smtp", action="store_true",
                        help="verify Gmail SMTP login only")
    args = parser.parse_args()
    dry_run = args.dry_run or DRY_RUN_DEFAULT

    logger.info("=" * 60)
    logger.info("🚀 LinkedIn Hiring Post Emailer (Sandeep) Starting")
    logger.info(f"   Sender  : {SENDER_EMAIL}   CV: {CV_PATH} (as {CV_ATTACHMENT_NAME})")
    logger.info(f"   Log     : {SUITE_LOG}")
    logger.info(f"   Batches : close Firefox after every {REST_AFTER_EVERY_N_EMAILS} email(s), "
                f"{REST_SECONDS}s rest, max {MAX_APPLICATIONS_PER_CYCLE} applications")
    log_ai_provider_config()
    logger.info("=" * 60)

    import sys as _sys; _sys.path.insert(0, r"E:\Claudes")
    try:
        from ntfy_notifier import notify_start, notify_done, notify_error
        notify_start("LinkedIn Hiring Emailer (Sandeep)", f"max {MAX_APPLICATIONS_PER_CYCLE} emails, rest {REST_SECONDS}s")
    except Exception:
        notify_start = notify_done = notify_error = lambda *a, **k: None

    if args.check_smtp:
        sys.exit(0 if check_smtp_login() else 1)
    if args.test_email:
        ok = run_test_email()
        log_ai_call_summary()
        sys.exit(0 if ok else 1)
    if args.test_post:
        ok = run_test_post(args.test_post, dry_run)
        log_ai_call_summary()
        cleanup_leftover_browsers()
        sys.exit(0 if ok else 1)

    run_cycle(dry_run)
    cleanup_leftover_browsers()
    notify_done("LinkedIn Hiring Emailer (Sandeep)")
    logger.info("👋 Hiring emailer (Sandeep) finished. Goodbye!")


if __name__ == "__main__":
    main()
