"""
run_state_campaign.py
=====================
Posts campaign tweets to EVERY remaining handle of one state ('state' column in handles/*.csv),
one after another, with a random pause between tweets (batch_delay_min/max_seconds in config.json).

- Same rules as run_campaign_tweet.py: each (campaign, handle) pair is tagged at most once, handles already
  tagged are skipped, failures are retried up to max_attempts_per_handle, one report email for the whole run.
- Every tweet gets fresh wording (HeyRoute first, see llm_rewriter.py) and never repeats an earlier tweet.
- Stops early after MAX_CONSECUTIVE_FAILURES failed tweets in a row (e.g. Firefox / X login problem).

Usage:
    python run_state_campaign.py --state Maharashtra                      (post to all remaining Maharashtra handles)
    python run_state_campaign.py --state Maharashtra --campaign <id>      (only this campaign file)
    python run_state_campaign.py --state Maharashtra --max 5              (stop after 5 tweets)
    python run_state_campaign.py --state Maharashtra --dry-run            (generate and print the next tweet only)
    python run_state_campaign.py --state Maharashtra --status             (handles of this state per campaign)
"""

import sys
import os
import time
import random
import sqlite3
import datetime
import traceback

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from campaign_paths import DB_PATH, CAMPAIGNS_DIR, BATCH_DELAY_MIN_SECONDS, BATCH_DELAY_MAX_SECONDS
from x_poster import diag_log
from run_campaign_tweet import (
    LOCK_PATH,
    log_progress,
    load_campaigns,
    ensure_tables,
    sync_campaign_targets,
    next_target_for,
    acquire_lock,
    release_lock,
    run_cycle,
    send_batch_report,
)

MAX_CONSECUTIVE_FAILURES = 3


def _arg_value(argv: list, name: str):
    args = [a.lower() for a in argv]
    if name not in args:
        return None
    idx = args.index(name)
    return argv[idx + 1] if idx + 1 < len(argv) else ""


def print_state_status(campaigns: list, state: str):
    conn = sqlite3.connect(DB_PATH)
    for c in campaigns:
        rows = conn.execute("""
            SELECT h.handle, h.display_name, t.status, t.attempts, t.posted_at
            FROM campaign_targets t JOIN handles h ON h.id = t.handle_id
            WHERE t.campaign_id = ? AND LOWER(TRIM(h.state)) = LOWER(TRIM(?))
            ORDER BY t.id ASC
        """, (c["id"], state)).fetchall()
        counts = {}
        for r in rows:
            counts[r[2]] = counts.get(r[2], 0) + 1
        target = next_target_for(conn, c["id"], state)
        log_progress(f"[{c['id']}] {'ACTIVE' if c['active'] else 'inactive'} | {c['name']} | state: {state}")
        log_progress(f"    handles: {len(rows)} | posted: {counts.get('posted', 0)} | "
                     f"pending: {counts.get('pending', 0)} | failed: {counts.get('failed', 0)}")
        log_progress(f"    next: @{target[1]}" if target else "    next: (none due)")
        for handle, name, status, attempts, posted_at in rows:
            log_progress(f"    {status:<8} @{handle} ({name or 'no name'})"
                         + (f" posted {posted_at}" if posted_at else f" attempts {attempts}"))
    conn.close()


def _has_next(campaigns: list, state: str) -> bool:
    conn = sqlite3.connect(DB_PATH)
    try:
        return any(next_target_for(conn, c["id"], state) for c in campaigns if c["active"])
    finally:
        conn.close()


def run_state_batch(campaigns: list, state: str, max_tweets: int, dry_run: bool) -> int:
    posted, failed, consecutive_failures, reports = [], [], 0, []
    started = datetime.datetime.now()
    n = 0
    while max_tweets <= 0 or n < max_tweets:
        n += 1
        if os.path.exists(LOCK_PATH):
            os.utime(LOCK_PATH, None)
        log_progress("=" * 60)
        log_progress(f"Tweet {n}" + (f" of max {max_tweets}" if max_tweets > 0 else "") + f" | state: {state}")
        report = {"started": datetime.datetime.now(), "outcome": "UNKNOWN", "state": state}
        try:
            run_cycle(campaigns, report, dry_run=dry_run, state=state)
        except Exception as e:
            tb = traceback.format_exc()
            report.update(outcome="ERROR", error=f"{e}\n\n{tb}")
            diag_log(f"STATE BATCH CYCLE ERROR state={state!r}: {e}\n{tb}")
            log_progress(f"CYCLE ERROR: {e}")

        outcome = report["outcome"]
        if outcome in ("NOTHING DUE", "NO ACTIVE CAMPAIGN") or dry_run:
            if outcome == "NO ACTIVE CAMPAIGN":
                reports.append(report)
            break
        reports.append(report)

        if outcome == "POSTED":
            posted.append(report["handle"])
            consecutive_failures = 0
        else:
            failed.append(report.get("handle") or "?")
            consecutive_failures += 1
            if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                log_progress(f"STOPPING: {consecutive_failures} failures in a row. Check Firefox / X login, then rerun.")
                break

        if max_tweets > 0 and n >= max_tweets:
            break
        if not _has_next(campaigns, state):
            break
        delay = random.randint(BATCH_DELAY_MIN_SECONDS, max(BATCH_DELAY_MIN_SECONDS, BATCH_DELAY_MAX_SECONDS))
        resume_at = (datetime.datetime.now() + datetime.timedelta(seconds=delay)).strftime('%H:%M:%S')
        log_progress(f"Waiting {delay // 60}m {delay % 60}s before the next tweet (resumes at {resume_at})...")
        time.sleep(delay)

    log_progress("=" * 60)
    if reports and not dry_run:
        send_batch_report(reports, campaigns, started, state=state)
    if dry_run:
        log_progress("Dry run finished: nothing posted, database status unchanged.")
        return 0
    log_progress(f"State batch finished | state: {state} | posted: {len(posted)} | failed: {len(failed)}")
    if posted:
        log_progress("    posted: " + ", ".join(f"@{h}" for h in posted))
    if failed:
        log_progress("    failed: " + ", ".join(f"@{h}" for h in failed))
    diag_log(f"STATE BATCH DONE state={state!r} posted={len(posted)} failed={len(failed)}")
    return 1 if failed and not posted else 0


def main(argv: list) -> int:
    args = [a.lower() for a in argv]
    state = (_arg_value(argv, "--state") or "").strip()
    if not state:
        print("Usage: python run_state_campaign.py --state <state name, e.g. Maharashtra> "
              "[--campaign <id>] [--max N] [--dry-run] [--status]")
        return 1
    only = _arg_value(argv, "--campaign")
    max_raw = _arg_value(argv, "--max")
    try:
        max_tweets = int(max_raw) if max_raw is not None else 0
    except ValueError:
        print("--max needs a number, e.g. --max 5")
        return 1

    ensure_tables()
    campaigns = load_campaigns()
    if only:
        campaigns = [c for c in campaigns if c["id"].lower() == only.lower()]
        if not campaigns:
            log_progress(f"Campaign '{only}' not found in {CAMPAIGNS_DIR}")
            return 1
    for c in campaigns:
        if c["active"]:
            added = sync_campaign_targets(c)
            if added:
                log_progress(f"[{c['id']}] added {added} new handle(s)")

    if "--status" in args:
        print_state_status(campaigns, state)
        return 0

    if not acquire_lock():
        log_progress(f"Another run is in progress ({LOCK_PATH}). Exiting.")
        return 0
    try:
        return run_state_batch(campaigns, state, max_tweets, dry_run="--dry-run" in args)
    finally:
        release_lock()


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main(sys.argv[1:]))
