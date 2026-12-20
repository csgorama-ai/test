"""
post_amazon_complaint_tweet.py
==============================
Posts a fixed one-off complaint tweet tagging @AmazonHelp and @amazonIN about
a poor IFB washing machine installation technician experience.

Usage:
    python post_amazon_complaint_tweet.py              (post the tweet)
    python post_amazon_complaint_tweet.py --dry-run    (print only; nothing posted)
"""

import sys
import os
import datetime
import traceback

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from campaign_paths import LOGS_DIR
from x_poster import diag_log, diag_paths_hint, post_tweet, beep_success, speak_text

SLUG = "amazon_complaint_ifb_installation"

TWEET_BODY_TEMPLATE = (
    "@AmazonHelp @amazonIN\n"
    "I'm extremely disappointed with the installation technician sent for the installation of the IFB washing machine. "
    "I want to give the lowest possible rating. Where can I do that? "
    "I was chatting with the help and they said they cannot do anything about it. "
    "Don't give me a reply or redirect me back to your chat support."
)

TWEET_TAIL = ""   # No hashtags for this complaint tweet

MUST_CONTAIN = ["@AmazonHelp", "@amazonIN"]


def build_tweet_body() -> str:
    """Append current date and time so each daily post is treated as a new tweet by X."""
    stamp = datetime.datetime.now().strftime("%d %b %Y %I:%M %p")
    return f"{TWEET_BODY_TEMPLATE}\n\n[{stamp}]"


def log_progress(msg: str):
    ts = datetime.datetime.now().strftime('%H:%M:%S')
    print(f"[{ts}] {msg}", flush=True)


def main(argv: list) -> int:
    dry_run = "--dry-run" in [a.lower() for a in argv]

    tweet_body = build_tweet_body()

    log_progress("=== Amazon Complaint Tweet ===")
    log_progress(f"Dry run: {dry_run}")
    print("-" * 60, flush=True)
    print(tweet_body, flush=True)
    print("-" * 60, flush=True)

    if dry_run:
        log_progress("DRY RUN: nothing posted.")
        return 0

    slug = f"{SLUG}_{datetime.datetime.now().strftime('%Y%m%d')}"
    diag_log(f"START slug={slug!r} chars={len(tweet_body)}")
    success, error, count_attempt = post_tweet(tweet_body, TWEET_TAIL, MUST_CONTAIN, slug)

    if success:
        diag_log(f"DONE OK slug={slug!r}")
        log_progress("POSTED OK.")
        beep_success()
        speak_text("Amazon complaint tweet posted.")
        return 0

    diag_log(f"FAILED slug={slug!r}: {error}")
    log_progress(f"FAILED: {error}")
    log_progress(diag_paths_hint())
    return 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main(sys.argv[1:]))
