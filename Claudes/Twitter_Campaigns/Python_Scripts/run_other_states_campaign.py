"""
run_other_states_campaign.py
============================
Posts one cycle of tweets (tweets_per_cycle in config.json) for ONE campaign, with a pause between tweets.

- config.json: handles_per_tweet (tag N handles in each tweet), priority_states (e.g. ["Punjab"] first).
- The campaign file may leave some out via skip_states / skip_handles_tagged_by (marked 'skipped' in the DB).
- Same rules as run_campaign_tweet.py: each (campaign, handle) pair is tagged at most once, failures are
  retried up to max_attempts_per_handle, one report email for the whole cycle.
- Stops early after MAX_CONSECUTIVE_FAILURES failed tweets in a row (e.g. Firefox / X login problem).
- Wording comes from the prepared pool (prepare_wordings.py); {HANDLE} is filled with "@a and @b" when
  tagging two handles. Empty pool falls back to a live rewrite (llm_rewriter.py).

Usage:
    python run_other_states_campaign.py --campaign <id>               (post one cycle of tweets)
    python run_other_states_campaign.py --campaign <id> --max 3       (stop after 3 tweets this cycle)
    python run_other_states_campaign.py --campaign <id> --dry-run     (generate and print the next tweet only)
    python run_other_states_campaign.py --campaign <id> --status      (progress, skipped handles)
"""

import sys
import os
import json
import time
import random
import sqlite3
import datetime
import traceback

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from campaign_paths import (
    DB_PATH,
    CAMPAIGNS_DIR,
    MIN_DAYS_BETWEEN_TAGS,
    CYCLE_DELAY_MIN_SECONDS,
    CYCLE_DELAY_MAX_SECONDS,
    TWEETS_PER_CYCLE,
    HANDLES_PER_TWEET,
    PRIORITY_STATES,
)
from x_poster import diag_log, diag_paths_hint, post_tweet, beep_success, speak_text
from llm_rewriter import HANDLE_TOKEN, rewrite_message, message_urls
from run_campaign_tweet import (
    LOCK_PATH,
    log_progress,
    load_campaigns,
    ensure_tables,
    sync_campaign_targets,
    next_target_for,
    next_targets_for,
    format_handle_mention,
    cm_handles_for_targets,
    get_used_templates,
    record_attempt,
    acquire_lock,
    release_lock,
    send_batch_report,
)
from prepare_wordings import ensure_prepared_table, next_prepared_wording, mark_prepared_used, pool_counts

MAX_CONSECUTIVE_FAILURES = 3


def disable_quick_edit():
    """Clicking inside a console with QuickEdit on starts a selection that freezes the script's output
    and swallows the next key press; turn it off for this window."""
    if os.name != "nt":
        return
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-10)  # STD_INPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            # ENABLE_EXTENDED_FLAGS (0x80) on, ENABLE_QUICK_EDIT_MODE (0x40) off
            kernel32.SetConsoleMode(handle, (mode.value | 0x0080) & ~0x0040)
    except Exception:
        pass


def _arg_value(argv: list, name: str):
    args = [a.lower() for a in argv]
    if name not in args:
        return None
    idx = args.index(name)
    return argv[idx + 1] if idx + 1 < len(argv) else ""


def load_skip_rules(campaign_id: str) -> tuple:
    """(skip_states, skip_handles_tagged_by) from the campaign's JSON file."""
    with open(os.path.join(CAMPAIGNS_DIR, f"{campaign_id}.json"), encoding="utf-8-sig") as f:
        data = json.load(f)
    skip_states = [str(s).strip() for s in (data.get("skip_states") or []) if str(s).strip()]
    skip_tagged_by = [str(c).strip() for c in (data.get("skip_handles_tagged_by") or []) if str(c).strip()]
    return skip_states, skip_tagged_by


def mark_skipped(campaign_id: str, skip_states: list, skip_tagged_by: list) -> int:
    """Mark pending targets of left-out states / already-tagged handles as 'skipped'. Returns number marked."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    marked = 0
    for state in skip_states:
        cursor.execute("""
            UPDATE campaign_targets SET status = 'skipped', last_error = ?
            WHERE campaign_id = ? AND status = 'pending'
              AND handle_id IN (SELECT id FROM handles WHERE LOWER(TRIM(state)) = LOWER(TRIM(?)))
        """, (f"state {state} left out", campaign_id, state))
        marked += cursor.rowcount
    for other_id in skip_tagged_by:
        cursor.execute("""
            UPDATE campaign_targets SET status = 'skipped', last_error = ?
            WHERE campaign_id = ? AND status = 'pending'
              AND handle_id IN (SELECT handle_id FROM campaign_targets WHERE campaign_id = ? AND status = 'posted')
        """, (f"already tagged by {other_id}", campaign_id, other_id))
        marked += cursor.rowcount
    conn.commit()
    conn.close()
    return marked


def print_campaign_status(campaign: dict, skip_states: list, skip_tagged_by: list):
    conn = sqlite3.connect(DB_PATH)
    counts = dict(conn.execute("""
        SELECT status, COUNT(*) FROM campaign_targets WHERE campaign_id = ? GROUP BY status
    """, (campaign["id"],)).fetchall())
    targets = next_targets_for(conn, campaign["id"], HANDLES_PER_TWEET, PRIORITY_STATES)
    punjab_pending = conn.execute("""
        SELECT COUNT(*) FROM campaign_targets t JOIN handles h ON h.id = t.handle_id
        WHERE t.campaign_id = ? AND t.status = 'pending'
          AND LOWER(TRIM(COALESCE(h.state, ''))) = 'punjab'
    """, (campaign["id"],)).fetchone()[0]
    log_progress(f"[{campaign['id']}] {'ACTIVE' if campaign['active'] else 'inactive'} | {campaign['name']}")
    log_progress(f"    left out: states {skip_states or '-'} | already tagged by {skip_tagged_by or '-'}")
    log_progress(f"    handles: {sum(counts.values())} | posted: {counts.get('posted', 0)} | "
                 f"pending: {counts.get('pending', 0)} | failed: {counts.get('failed', 0)} | "
                 f"skipped: {counts.get('skipped', 0)}")
    log_progress(f"    tweets per cycle: {TWEETS_PER_CYCLE} | handles per tweet: {HANDLES_PER_TWEET}")
    log_progress(f"    priority states: {PRIORITY_STATES or '-'} | Punjab pending: {punjab_pending}")
    unused, used, _ = pool_counts(campaign["id"])
    log_progress(f"    prepared wordings: unused {unused} | used {used}")
    if targets:
        cms_preview = cm_handles_for_targets(targets, already_tagged=[t[1] for t in targets])
        next_line = "    next: " + " + ".join(f"@{t[1]}" for t in targets)
        if cms_preview:
            next_line += " + CM " + " + ".join(f"@{c}" for c in cms_preview)
        log_progress(next_line)
    else:
        log_progress("    next: (none due)")
    for handle, state, err in conn.execute("""
        SELECT h.handle, h.state, t.last_error FROM campaign_targets t JOIN handles h ON h.id = t.handle_id
        WHERE t.campaign_id = ? AND t.status = 'skipped' ORDER BY t.id ASC
    """, (campaign["id"],)).fetchall():
        log_progress(f"    skipped  @{handle} ({state or 'no state'}): {err or ''}")
    conn.close()


def rotate_campaign_if_finished(campaign_id: str) -> int:
    """Small handle database: when no handle is left pending, start a new round from the top.
    Posted handles go back to pending, except ones tagged within MIN_DAYS_BETWEEN_TAGS (they stay
    'posted' and are rotated at the next round end). Failed handles (max attempts) stay out.
    Returns the number of handles put back to pending."""
    conn = sqlite3.connect(DB_PATH)
    try:
        pending = conn.execute(
            "SELECT COUNT(*) FROM campaign_targets WHERE campaign_id = ? AND status = 'pending'",
            (campaign_id,)).fetchone()[0]
        if pending:
            return 0   # handles still waiting (resting or due) - not the end of the round
        cutoff = (datetime.datetime.now() - datetime.timedelta(days=MIN_DAYS_BETWEEN_TAGS)).strftime('%Y-%m-%d %H:%M:%S')
        cur = conn.execute("""
            UPDATE campaign_targets SET status = 'pending', attempts = 0, last_error = NULL
            WHERE campaign_id = ? AND status = 'posted' AND (posted_at IS NULL OR posted_at < ?)
        """, (campaign_id, cutoff))
        conn.commit()
        rotated = cur.rowcount or 0
    finally:
        conn.close()
    if rotated:
        log_progress(f"[{campaign_id}] end of handle list reached - new round: {rotated} handle(s) back to pending.")
        diag_log(f"ROTATE campaign={campaign_id!r} rotated={rotated}")
    return rotated


def run_prepared_cycle(campaign: dict, report: dict, dry_run: bool = False) -> int:
    """One tweet, like run_cycle in run_campaign_tweet.py, but the wording comes from the prepared pool.
    Tags handles_per_tweet handles (priority_states first). Fills `report` for the email."""
    if not campaign["active"]:
        report["outcome"] = "NO ACTIVE CAMPAIGN"
        report["error"] = f"Campaign {campaign['id']} is not active in {CAMPAIGNS_DIR}"
        log_progress(report["error"])
        return 0

    conn = sqlite3.connect(DB_PATH)
    try:
        targets = next_targets_for(conn, campaign["id"], HANDLES_PER_TWEET, PRIORITY_STATES)
    finally:
        conn.close()
    if not targets and not dry_run and rotate_campaign_if_finished(campaign["id"]):
        conn = sqlite3.connect(DB_PATH)
        try:
            targets = next_targets_for(conn, campaign["id"], HANDLES_PER_TWEET, PRIORITY_STATES)
        finally:
            conn.close()
    if not targets:
        report["outcome"] = "NOTHING DUE"
        report["error"] = (f"The campaign is finished, or its next handles are resting "
                           f"({MIN_DAYS_BETWEEN_TAGS} days after being tagged).")
        log_progress(f"Nothing due: {report['error']}")
        return 0

    handles = [t[1] for t in targets]
    states = [(t[4] if len(t) > 4 else "") or "" for t in targets]
    cm_handles = cm_handles_for_targets(targets, already_tagged=handles)
    all_tags = handles + cm_handles
    mention = format_handle_mention(all_tags)
    handle_label = " + ".join(f"@{h}" for h in handles)
    if cm_handles:
        handle_label += " + CM " + " + ".join(f"@{c}" for c in cm_handles)
    report.update(
        campaign=campaign,
        handle=handle_label,
        display_name=", ".join((t[2] or "") for t in targets),
        attempts=max(t[3] for t in targets),
        handles=handles,
        cm_handles=cm_handles,
    )
    log_progress(f"Campaign: {campaign['name']} [{campaign['id']}]")
    log_progress(f"Next handle(s): {handle_label}  (priority={PRIORITY_STATES or '-'})")
    for row in targets:
        target_id, handle, display_name, attempts = row[0], row[1], row[2], row[3]
        state = (row[4] if len(row) > 4 else "") or ""
        log_progress(f"    @{handle} ({display_name or 'no name'}) [{state or 'no state'}], "
                     f"previous attempts: {attempts}")
    if cm_handles:
        unique_states = []
        for s in states:
            s = (s or "").strip()
            if s and s not in unique_states:
                unique_states.append(s)
        log_progress(f"    CM tag(s) for state(s) {unique_states or '-'}: "
                     + ", ".join(f"@{c}" for c in cm_handles))
    elif any((s or "").strip() for s in states):
        log_progress("    CM tag(s): none (no CM_X_Handle for these state(s) in CSV)")

    # 2026-12-16 user: a fixed rotation of 50 clearly different NVIDIA-made wordings (wording_rotation.py); the
    # prepared pool in order gave near-identical consecutive tweets. No rotation -> the prepared pool as before.
    import wording_rotation as WR
    rotation = WR.next_wording(campaign["id"])
    prepared = None if rotation else next_prepared_wording(campaign["id"])
    if rotation:
        rot_pos, wording_id, body_template, llm_source = rotation
        llm_source = f"rotation {rot_pos} (prepared #{wording_id}, {llm_source})"
    elif prepared:
        wording_id, body_template, llm_source = prepared
        llm_source = f"prepared #{wording_id} ({llm_source})"
    else:
        log_progress("No prepared wording left - writing one now (run prepare_wordings.py to refill the pool).")
        diag_log(f"prepared pool empty campaign={campaign['id']!r}, live rewrite")
        wording_id = None
        body_template, llm_source = rewrite_message(campaign, get_used_templates(campaign["id"]))
    body_text = body_template.replace(HANDLE_TOKEN, mention)
    tail_text = " ".join(random.sample(campaign["hashtags"], len(campaign["hashtags"])))
    tweet_text = f"{body_text}\n\n{tail_text}" if tail_text else body_text
    report.update(source=llm_source, tweet_text=tweet_text)
    log_progress(f"Wording source: {llm_source} | {len(tweet_text)} chars | tags: {mention}")
    print("-" * 60 + f"\n{tweet_text}\n" + "-" * 60, flush=True)

    if dry_run:
        report["outcome"] = "DRY RUN"
        log_progress("Dry run: nothing posted, database status unchanged.")
        return 0

    slug = f"{campaign['id']}_{'_'.join(handles)}"
    diag_log(f"START campaign={campaign['id']!r} handles={handles!r} cms={cm_handles!r} "
             f"source={llm_source!r} chars={len(tweet_text)}")
    must_contain = [f"@{h}" for h in all_tags] + message_urls(campaign["message"])
    success, error, count_attempt = post_tweet(body_text, tail_text, must_contain, slug)
    for row in targets:
        target_id, handle = row[0], row[1]
        record_attempt(campaign["id"], target_id, handle, success, body_template, tweet_text, llm_source,
                       error, count_attempt)

    if success:
        if rotation:
            WR.advance(campaign["id"])                       # next wording next time; wraps after the last
        elif wording_id is not None:
            mark_prepared_used(wording_id, "+".join(handles))
        report["outcome"] = "POSTED"
        diag_log(f"DONE OK campaign={campaign['id']!r} handles={handles!r} cms={cm_handles!r}")
        log_progress(f"POSTED OK: {handle_label}")
        beep_success()
        speak_text("Campaign tweet posted.")
        return 0
    report.update(outcome="FAILED", error=error)
    diag_log(f"FAILED campaign={campaign['id']!r} handles={handles!r}: {error}")
    log_progress(f"FAILED {handle_label}: {error}")
    log_progress(diag_paths_hint())
    return 1


def _has_next(campaign: dict) -> bool:
    conn = sqlite3.connect(DB_PATH)
    try:
        return next_target_for(conn, campaign["id"]) is not None
    finally:
        conn.close()


LAST_RESULT = {}   # 2026-12-16: counts for the end-of-run Telegram (status only)


def run_other_states_batch(campaign: dict, max_tweets: int, dry_run: bool) -> int:
    posted, failed, consecutive_failures, reports = [], [], 0, []
    started = datetime.datetime.now()
    n = 0
    while n < max_tweets:
        n += 1
        if os.path.exists(LOCK_PATH):
            os.utime(LOCK_PATH, None)
        log_progress("=" * 60)
        log_progress(f"Tweet {n} of {max_tweets} | campaign: {campaign['id']}")
        report = {"started": datetime.datetime.now(), "outcome": "UNKNOWN"}
        try:
            run_prepared_cycle(campaign, report, dry_run=dry_run)
        except Exception as e:
            tb = traceback.format_exc()
            report.update(outcome="ERROR", error=f"{e}\n\n{tb}")
            diag_log(f"OTHER STATES BATCH CYCLE ERROR campaign={campaign['id']!r}: {e}\n{tb}")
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

        if n >= max_tweets:
            break
        if not _has_next(campaign):
            break
        delay = random.randint(CYCLE_DELAY_MIN_SECONDS, max(CYCLE_DELAY_MIN_SECONDS, CYCLE_DELAY_MAX_SECONDS))
        resume_at = (datetime.datetime.now() + datetime.timedelta(seconds=delay)).strftime('%H:%M:%S')
        log_progress(f"Waiting {delay // 60}m {delay % 60}s before the next tweet (resumes at {resume_at})...")
        time.sleep(delay)

    log_progress("=" * 60)
    if reports and not dry_run:
        send_batch_report(reports, [campaign], started)
    if dry_run:
        log_progress("Dry run finished: nothing posted, database status unchanged.")
        return 0
    log_progress(f"Cycle finished | campaign: {campaign['id']} | posted: {len(posted)} | failed: {len(failed)}")
    LAST_RESULT.update(posted=len(posted), failed=len(failed))
    if posted:
        log_progress("    posted: " + ", ".join(f"@{h}" for h in posted))
    if failed:
        log_progress("    failed: " + ", ".join(f"@{h}" for h in failed))
    diag_log(f"OTHER STATES BATCH DONE campaign={campaign['id']!r} posted={len(posted)} failed={len(failed)}")
    return 1 if failed and not posted else 0


def main(argv: list) -> int:
    args = [a.lower() for a in argv]
    only = (_arg_value(argv, "--campaign") or "").strip()
    if not only:
        print("Usage: python run_other_states_campaign.py --campaign <campaign file name without .json> "
              "[--max N] [--dry-run] [--status]")
        return 1
    max_raw = _arg_value(argv, "--max")
    try:
        max_tweets = int(max_raw) if max_raw is not None else TWEETS_PER_CYCLE
    except ValueError:
        print("--max needs a number, e.g. --max 5")
        return 1

    ensure_tables()
    ensure_prepared_table()

    import sys as _sys; _sys.path.insert(0, os.path.join(os.path.dirname(SCRIPT_DIR), "shared"))
    try:
        from ntfy_notifier import notify_start
        notify_start("Twitter Campaign", f"{only} — max {max_tweets} tweets")
    except Exception:
        pass
    campaigns = [c for c in load_campaigns() if c["id"].lower() == only.lower()]
    if not campaigns:
        log_progress(f"Campaign '{only}' not found in {CAMPAIGNS_DIR}")
        return 1
    campaign = campaigns[0]
    skip_states, skip_tagged_by = load_skip_rules(campaign["id"])
    if campaign["active"]:
        added = sync_campaign_targets(campaign)
        if added:
            log_progress(f"[{campaign['id']}] added {added} new handle(s)")
        marked = mark_skipped(campaign["id"], skip_states, skip_tagged_by)
        if marked:
            log_progress(f"[{campaign['id']}] marked {marked} handle(s) as skipped")

    if "--status" in args:
        print_campaign_status(campaign, skip_states, skip_tagged_by)
        return 0

    if not acquire_lock():
        log_progress(f"Another run is in progress ({LOCK_PATH}). Exiting.")
        return 0
    try:
        return run_other_states_batch(campaign, max_tweets, dry_run="--dry-run" in args)
    finally:
        release_lock()
        # 2026-12-16 user: close the browser when the job is over - this project's own Firefox profile only
        try:
            import subprocess as _sp
            from campaign_paths import FIREFOX_PROFILE_DIR, MARIONETTE_PORT
            _sp.run(["pkill", "-f", "--", f"-profile {FIREFOX_PROFILE_DIR}"], capture_output=True)
            _sp.run(["pkill", "-f", f"geckodriver.*--marionette-port {MARIONETTE_PORT}"], capture_output=True)
            log_progress("Firefox (this project's profile) closed - job over.")
        except Exception:
            pass
        try:
            import sys as _sys; _sys.path.insert(0, os.path.join(os.path.dirname(SCRIPT_DIR), "shared"))
            from ntfy_notifier import notify_done
            # 2026-12-16 user: status only - "N posted, N failed" (+ OK / FAILED); no campaign id, no handles
            if LAST_RESULT:
                ok = LAST_RESULT["posted"] > 0 or LAST_RESULT["failed"] == 0
                notify_done(f"Twitter InternSafar: {LAST_RESULT['posted']} posted, {LAST_RESULT['failed']} failed",
                            "OK" if ok else "FAILED - nothing posted")
            elif "--status" not in args and "--dry-run" not in args:
                notify_done("Twitter InternSafar: 0 posted, run stopped", "FAILED - see Launchers/logs/scheduled_twitter.log")
        except Exception:
            pass


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    disable_quick_edit()
    sys.exit(main(sys.argv[1:]))
