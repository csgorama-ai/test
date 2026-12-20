#!/usr/bin/env python3
# Zhiring_search_suite.py
"""
LinkedIn Hiring Search Emailer — searches LinkedIn posts for half the terms in
config/hiring_search_terms.json each day (odd serials on odd days, even serials
on even days; e.g. "hiring PMO") for up to max_search_minutes,
and for the first relevant post whose text contains an email ID, sends an
AI-composed application email with the CV attached.
Each cycle also reviews the next liked_posts_per_cycle recent likes
(Me → Manage → Posts and Activity → More → Reactions) that are not already
in the database, and applies the same hiring-post-with-email check.
Posts without an email ID are ignored, even if they have an apply link.
Shares the database with Zhiring_suite.py, so a post / job is never applied to twice.

Usage:
    python Zhiring_search_suite.py                  normal cycle
    python Zhiring_search_suite.py --dry-run        everything except sending / DB writes
    python Zhiring_search_suite.py --term "hiring PMO" search this term instead of the configured ones
    python Zhiring_search_suite.py --check-smtp     verify the Gmail app password (sends nothing)
"""
import sys
import time
import argparse
from datetime import datetime

from Zhiring_config import (
    logger, SUITE_LOG, SEARCH_TERMS, SEARCH_MAX_APPLICATIONS, SEARCH_MAX_MINUTES, SEARCH_MINUTES_PER_TERM,
    SEARCH_TERM_MINUTES, SEARCH_LIKED_POSTS_PER_CYCLE, SEARCH_MAX_POSTS_PER_PROFILE, DRY_RUN_DEFAULT,
    SENDER_EMAIL, CV_PATH, CV_ATTACHMENT_NAME
)
from Zhiring_db import init_hiring_db, get_run_state, set_run_state
from Zhiring_utils import (
    speak_text, get_browser_for_task, close_browser, cleanup_leftover_browsers, check_smtp_login
)
from Zhiring_prompts import log_ai_provider_config
from Zhiring_tasks import run_search, run_liked_reactions
from Zhiring_suite import log_cycle_summary


LAST_TERM_STATE_KEY = "search_last_term"


def alternate_day_terms(terms: list[str], day: int | None = None) -> tuple[list[str], str]:
    """Odd days of the month search the odd serials (1, 3, 5, ...); even days the even serials.
    Each run therefore searches about half the list; the other half runs the next day."""
    if not terms:
        return terms, "no terms"
    day_num = datetime.now().day if day is None else day
    want_odd = day_num % 2 == 1
    selected = [t for i, t in enumerate(terms, 1) if (i % 2 == 1) == want_odd]
    kind = "odd" if want_odd else "even"
    return selected, f"day {day_num} ({kind} serials, {len(selected)} of {len(terms)})"


def last_term_state_key(day: int | None = None) -> str:
    day_num = datetime.now().day if day is None else day
    return "search_last_term_odd" if day_num % 2 else "search_last_term_even"


def rotate_terms_from_last_run(terms: list[str], day: int | None = None) -> tuple[list[str], str]:
    """Today's half of the list, continuing after the term the previous run of this same
    day-parity searched last. The other half runs on the alternate day. Without a saved
    term for this half: the start of today's list (or the legacy single pointer, if it
    points at a term in today's half)."""
    day_terms, day_reason = alternate_day_terms(terms, day)
    conn = init_hiring_db()
    try:
        last = get_run_state(conn, last_term_state_key(day))
        if not (day_terms and last in day_terms):
            legacy = get_run_state(conn, LAST_TERM_STATE_KEY)
            last = legacy if day_terms and legacy in day_terms else ""
    finally:
        conn.close()
    if day_terms and last in day_terms:
        start = (day_terms.index(last) + 1) % len(day_terms)
        rotated = day_terms[start:] + day_terms[:start]
        return rotated, f"{day_reason}; continuing after '{last}'"
    return day_terms, day_reason


def run_cycle(dry_run: bool, terms: list[str], remember_terms: bool = True,
              state_key: str = LAST_TERM_STATE_KEY):
    started_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    conn = init_hiring_db()
    driver = browser_win = None
    all_results, applied = [], 0
    try:
        if not terms and SEARCH_LIKED_POSTS_PER_CYCLE <= 0:
            logger.warning("⚠️ No search terms in config/hiring_search_terms.json")
            return
        if terms:
            logger.info(f"  Search terms this cycle: {', '.join(terms)}")
        else:
            logger.warning("⚠️ No search terms in config/hiring_search_terms.json — reviewing liked posts only")

        driver, browser_win = get_browser_for_task()
        if not driver:
            logger.error("❌ Fatal: Could not launch or connect Firefox.")
            speak_text("Hiring search emailer could not connect to Firefox.")
            return

        profile_counts, profile_cap_logged = {}, set()
        deadline = time.time() + SEARCH_MAX_MINUTES * 60
        logger.info(f"  ⏱️ Searching up to {SEARCH_MINUTES_PER_TERM:g} min per term ({SEARCH_MAX_MINUTES:g} min overall) "
                    f"until {SEARCH_MAX_APPLICATIONS} application(s) are sent, whichever comes first")
        logger.info(f"  👤 At most {SEARCH_MAX_POSTS_PER_PROFILE} posts from the same profile are analyzed this cycle")
        if SEARCH_LIKED_POSTS_PER_CYCLE > 0 and applied < SEARCH_MAX_APPLICATIONS and time.time() < deadline:
            logger.info(f"\n  🔁 Liked posts — next {SEARCH_LIKED_POSTS_PER_CYCLE} recent reaction(s) not yet reviewed")
            results = run_liked_reactions(
                driver, conn, deadline, dry_run=dry_run,
                max_applications=SEARCH_MAX_APPLICATIONS - applied,
                per_cycle=SEARCH_LIKED_POSTS_PER_CYCLE,
                profile_counts=profile_counts, profile_cap_logged=profile_cap_logged,
            )
            all_results.extend(results)
            applied += sum(1 for r in results if r["status"] in ("applied", "dry_run"))

        for idx, term in enumerate(terms, 1):
            if applied >= SEARCH_MAX_APPLICATIONS or time.time() >= deadline:
                break
            term_minutes = SEARCH_TERM_MINUTES.get(term, SEARCH_MINUTES_PER_TERM)
            term_deadline = min(time.time() + term_minutes * 60, deadline)
            logger.info(f"\n  🔁 Term {idx}/{len(terms)}: '{term}' — up to {(term_deadline - time.time()) / 60:.1f} min")
            results = run_search(driver, conn, term, term_deadline, dry_run=dry_run,
                                 max_applications=SEARCH_MAX_APPLICATIONS - applied,
                                 profile_counts=profile_counts, profile_cap_logged=profile_cap_logged)
            all_results.extend(results)
            applied += sum(1 for r in results if r["status"] in ("applied", "dry_run"))
            if remember_terms and not dry_run:
                set_run_state(conn, state_key, term)
                if state_key != LAST_TERM_STATE_KEY:
                    set_run_state(conn, LAST_TERM_STATE_KEY, term)

    except KeyboardInterrupt:
        logger.info("\n⚠️  Interrupted by user")
        speak_text("Hiring search emailer interrupted.")
    except Exception as e:
        logger.error(f"❌ Cycle aborted: {e}")
    finally:
        if driver or browser_win:
            logger.info("🧹 Closing browser...")
            close_browser(driver, browser_win)
        log_cycle_summary(conn, all_results, applied, dry_run, started_at, title="HIRING SEARCH EMAILER SUMMARY")
        conn.close()

    if applied:
        speak_text(f"Hiring search emailer finished. {applied} application" + ("s" if applied > 1 else "")
                   + (" drafted in dry run." if dry_run else " sent."))
    else:
        speak_text("Hiring search emailer finished. No new relevant hiring post with an email was found.")


def main():
    parser = argparse.ArgumentParser(description="LinkedIn Hiring Search Emailer")
    parser.add_argument("--dry-run", action="store_true", help="do not send email or write to the DB")
    parser.add_argument("--term", action="append", metavar="TERM",
                        help="search term (repeatable); overrides config/hiring_search_terms.json")
    parser.add_argument("--check-smtp", action="store_true", help="verify Gmail SMTP login only")
    args = parser.parse_args()
    dry_run = args.dry_run or DRY_RUN_DEFAULT
    rotation_reason = ""
    state_key = LAST_TERM_STATE_KEY
    if args.term:
        terms = [t.strip() for t in args.term if t.strip()]
    else:
        terms, rotation_reason = rotate_terms_from_last_run(SEARCH_TERMS)
        state_key = last_term_state_key()

    logger.info("=" * 60)
    logger.info("🚀 LinkedIn Hiring Search Emailer Starting")
    logger.info(f"   Sender : {SENDER_EMAIL}   CV: {CV_PATH} (as {CV_ATTACHMENT_NAME})")
    if not args.term and terms:
        logger.info(f"   Rotation: {rotation_reason} → starting at serial "
                    f"{SEARCH_TERMS.index(terms[0]) + 1} of {len(SEARCH_TERMS)} ('{terms[0]}')")
    logger.info(f"   Terms  : {', '.join(terms) or '(none)'}   Max applications: {SEARCH_MAX_APPLICATIONS}"
                f"   Time limit: {SEARCH_MINUTES_PER_TERM:g} min/term, {SEARCH_MAX_MINUTES:g} min overall")
    logger.info(f"   Likes  : {SEARCH_LIKED_POSTS_PER_CYCLE} new recent reaction(s) each cycle "
                f"(Me → Manage → Posts and Activity → More → Reactions)")
    if SEARCH_TERM_MINUTES:
        logger.info("   Per-term minutes: " + ", ".join(f"'{t}' {m:g}" for t, m in SEARCH_TERM_MINUTES.items()))
    logger.info(f"   Log    : {SUITE_LOG}")
    log_ai_provider_config()
    logger.info("=" * 60)

    if args.check_smtp:
        sys.exit(0 if check_smtp_login() else 1)

    run_cycle(dry_run, terms, remember_terms=not args.term, state_key=state_key)
    cleanup_leftover_browsers()
    logger.info("👋 Hiring search emailer finished. Goodbye!")


if __name__ == "__main__":
    main()
