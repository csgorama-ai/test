#!/usr/bin/env python3
# Zhiring_suite.py
"""
LinkedIn Hiring Post Emailer — scans hiring posts from configured LinkedIn
profiles (and optionally the home feed), and for a relevant post that contains
an email ID, sends an AI-composed application email with the CV attached.
At most max_applications_per_cycle applications per cycle (hiring_email_settings.json).

Usage:
    python Zhiring_suite.py                 normal cycle
    python Zhiring_suite.py --dry-run       everything except sending / DB writes
    python Zhiring_suite.py --test-email    sample post -> AI email -> sent to test_recipient (no browser)
    python Zhiring_suite.py --test-post URL real post -> AI email -> sent to test_recipient
    python Zhiring_suite.py --check-smtp    verify the Gmail app password (sends nothing)
"""
import sys
import time
import random
import argparse
from datetime import datetime

from Zhiring_config import (
    logger, SUITE_LOG, SOURCES, LINKEDIN_FEED_URL, MAX_APPLICATIONS_PER_CYCLE, MAX_PROFILE_MINUTES,
    DRY_RUN_DEFAULT, TEST_RECIPIENT, SENDER_EMAIL, CV_PATH, CV_ATTACHMENT_NAME
)
from Zhiring_db import init_hiring_db, count_applications
from Zhiring_utils import (
    speak_text, get_browser_for_task, close_browser, cleanup_leftover_browsers,
    check_smtp_login, send_application_email, send_summary_email, build_signature
)
from Zhiring_prompts import (
    log_ai_provider_config, log_ai_call_summary, ai_call_summary_lines, extract_emails,
    judge_hiring_post, compose_application_email
)
from Zhiring_tasks import run_source, process_post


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


def log_cycle_summary(conn, all_results, applied, dry_run, started_at, title="HIRING POST EMAILER SUMMARY"):
    """Log the run summary and email it (with the log attached) to summary_email_to."""
    finished_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    lines = [f"📋 {title}", "=" * 60, f"  Started : {started_at}   Finished: {finished_at}"]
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
    started_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    conn = init_hiring_db()
    driver = browser_win = None
    all_results, applied = [], 0
    try:
        sources = _enabled_sources()
        if not sources:
            logger.warning("⚠️ No enabled sources in config/hiring_sources.json")
            return
        logger.info(f"  Sources this cycle: {', '.join(name for name, _, _ in sources)}")

        driver, browser_win = get_browser_for_task()
        if not driver:
            logger.error("❌ Fatal: Could not launch or connect Firefox.")
            speak_text("Hiring post emailer could not connect to Firefox.")
            try:
                from ntfy_notifier import notify_error
                notify_error("LinkedIn Hiring Post Emailer", "Fatal: Could not connect to Firefox")
            except Exception:
                pass
            return

        deadline = time.time() + MAX_PROFILE_MINUTES * 60
        for idx, (name, url, is_feed) in enumerate(sources):
            if applied >= MAX_APPLICATIONS_PER_CYCLE:
                break
            if time.time() >= deadline:
                logger.info(f"  ⏱️ Profile time limit ({MAX_PROFILE_MINUTES:g} min) reached — "
                            f"{len(sources) - idx} source(s) left for later cycles")
                break
            results = run_source(driver, conn, name, url, is_feed, dry_run=dry_run,
                                 max_applications=MAX_APPLICATIONS_PER_CYCLE - applied, deadline=deadline)
            all_results.extend(results)
            applied += sum(1 for r in results if r["status"] in ("applied", "dry_run"))

    except KeyboardInterrupt:
        logger.info("\n⚠️  Interrupted by user")
        speak_text("Hiring post emailer interrupted.")
    except Exception as e:
        logger.error(f"❌ Cycle aborted: {e}")
    finally:
        if driver or browser_win:
            logger.info("🧹 Closing browser...")
            close_browser(driver, browser_win)

        log_cycle_summary(conn, all_results, applied, dry_run, started_at)
        conn.close()

    if applied:
        speak_text(f"Hiring post emailer finished. {applied} application" + ("s" if applied > 1 else "")
                   + (" drafted in dry run." if dry_run else " sent."))
    else:
        speak_text("Hiring post emailer finished. No new relevant hiring post with an email was found.")


def main():
    parser = argparse.ArgumentParser(description="LinkedIn Hiring Post Emailer")
    parser.add_argument("--dry-run", action="store_true", help="do not send email or write to the DB")
    parser.add_argument("--test-email", action="store_true", help=f"send a sample AI application to {TEST_RECIPIENT}")
    parser.add_argument("--test-post", metavar="URL", help=f"evaluate one post URL; email goes to {TEST_RECIPIENT}")
    parser.add_argument("--check-smtp", action="store_true", help="verify Gmail SMTP login only")
    args = parser.parse_args()
    dry_run = args.dry_run or DRY_RUN_DEFAULT

    logger.info("=" * 60)
    logger.info("🚀 LinkedIn Hiring Post Emailer Starting")
    logger.info(f"   Sender : {SENDER_EMAIL}   CV: {CV_PATH} (as {CV_ATTACHMENT_NAME})")
    logger.info(f"   Log    : {SUITE_LOG}")
    log_ai_provider_config()
    logger.info("=" * 60)

    import sys as _sys; _sys.path.insert(0, r"E:\Claudes")
    try:
        from ntfy_notifier import notify_start, notify_done, notify_error
        notify_start("LinkedIn Hiring Post Emailer", f"sender: {SENDER_EMAIL}")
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
    notify_done("LinkedIn Hiring Post Emailer")
    logger.info("👋 Hiring post emailer finished. Goodbye!")


if __name__ == "__main__":
    main()
