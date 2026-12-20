"""
post_test_tweet.py
==================
Posts ONE plain test tweet (no @handles, no campaign) through the same X posting code the campaigns use,
to prove the Mac setup end to end: Firefox profile login, clipboard paste, Post button.
Does not read or change the campaign database. Delete the tweet from X afterwards if you like.

Usage:
    python post_test_tweet.py                        (post the default test tweet)
    python post_test_tweet.py --text "My own words"  (post your own text)
    python post_test_tweet.py --dry-run              (print only; nothing posted)
"""

import sys
import os
import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from x_poster import diag_log, diag_paths_hint, post_tweet, beep_success, speak_text

SLUG = "mac_test_tweet"
DEFAULT_TEXT = "InternSafar: free internships for students across India. Test post from the new setup."
TWEET_TAIL = ""
MUST_CONTAIN = []   # no @handles in a test tweet


def build_tweet_body(text: str) -> str:
    """Append date and time so X never rejects a repeat test as a duplicate tweet."""
    stamp = datetime.datetime.now().strftime("%d %b %Y %I:%M %p")
    return f"{text}\n\n[{stamp}]"


def log_progress(msg: str):
    ts = datetime.datetime.now().strftime('%H:%M:%S')
    print(f"[{ts}] {msg}", flush=True)


def main(argv: list) -> int:
    args = [a.lower() for a in argv]
    dry_run = "--dry-run" in args
    text = DEFAULT_TEXT
    if "--text" in args:
        idx = args.index("--text")
        if idx + 1 < len(argv) and argv[idx + 1].strip():
            text = argv[idx + 1].strip()

    tweet_body = build_tweet_body(text)

    log_progress("=== Test Tweet (no handles, no campaign) ===")
    log_progress(f"Dry run: {dry_run}")
    print("-" * 60, flush=True)
    print(tweet_body, flush=True)
    print("-" * 60, flush=True)

    if dry_run:
        log_progress("DRY RUN: nothing posted.")
        return 0

    slug = f"{SLUG}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
    diag_log(f"START slug={slug!r} chars={len(tweet_body)}")
    success, error, count_attempt = post_tweet(tweet_body, TWEET_TAIL, MUST_CONTAIN, slug)

    if success:
        diag_log(f"DONE OK slug={slug!r}")
        log_progress("POSTED OK. Check your X profile for the tweet.")
        beep_success()
        speak_text("Test tweet posted.")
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
