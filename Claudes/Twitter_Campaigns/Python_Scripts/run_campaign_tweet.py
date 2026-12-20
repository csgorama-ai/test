"""
run_campaign_tweet.py
=====================
Posts ONE campaign tweet per run, tagging the next handle, then quits.

- Campaign messages live in campaigns/*.json (one file per message; files starting with '_' are ignored).
- Handle lists live in handles/*.csv (column 'handle'); each campaign says which files it uses.
- Every (campaign, handle) pair is tagged at most once. Active campaigns take turns, and a handle
  tagged by any campaign is rested for min_days_between_tags_same_handle days (config.json).

Usage:
    python run_campaign_tweet.py                     (post the next tweet)
    python run_campaign_tweet.py --dry-run           (generate and print only; nothing posted or marked)
    python run_campaign_tweet.py --status            (progress per campaign)
    python run_campaign_tweet.py --campaign <id>     (only use this campaign file, e.g. internsafar_merchandiser_navi_mumbai)
"""

import sys
import os
import re
import csv
import glob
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
    LOGS_DIR,
    CAMPAIGNS_DIR,
    HANDLES_DIR,
    MAX_ATTEMPTS_PER_HANDLE,
    MIN_DAYS_BETWEEN_TAGS,
)
from x_poster import diag_log, diag_paths_hint, post_tweet, beep_success, speak_text
from llm_rewriter import HANDLE_TOKEN, rewrite_message, normalize, message_urls
from report_email import send_report_email

LOCK_PATH = os.path.join(LOGS_DIR, "run_campaign_tweet.lock")
LOCK_STALE_MINUTES = 30


def log_progress(msg: str):
    ts = datetime.datetime.now().strftime('%H:%M:%S')
    print(f"[{ts}] {msg}", flush=True)


def _now_str() -> str:
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


# ── Campaign files ──────────────────────────────────────────────────────────

def _as_text(value) -> str:
    """A message/variant may be written as one string or as a list of paragraphs."""
    if isinstance(value, list):
        return "\n\n".join(str(p).strip() for p in value if str(p).strip())
    return str(value or "").strip()


def load_campaigns() -> list:
    campaigns = []
    for path in sorted(glob.glob(os.path.join(CAMPAIGNS_DIR, "*.json"))):
        cid = os.path.splitext(os.path.basename(path))[0]
        if cid.startswith("_"):
            continue
        try:
            with open(path, encoding="utf-8-sig") as f:
                data = json.load(f)
            message = _as_text(data.get("message"))
            if message.count(HANDLE_TOKEN) != 1:
                raise ValueError(f"message must contain {HANDLE_TOKEN} exactly once")
            variants = [[_as_text(v) for v in group] for group in (data.get("variants") or [])]
            campaigns.append({
                "id": cid,
                "name": (data.get("name") or cid).strip(),
                "active": bool(data.get("active", True)),
                "message": message,
                "hashtags": [h.strip() for h in (data.get("hashtags") or []) if h.strip()],
                "must_keep": [str(g) for g in (data.get("must_keep") or []) if str(g).strip()],
                "handles_files": data.get("handles_files") or ["*.csv"],
                "variants": variants,
            })
        except Exception as e:
            log_progress(f"SKIPPING campaign file {os.path.basename(path)}: {e}")
            diag_log(f"campaign file invalid {path!r}: {e}")
    return campaigns


# ── Database ────────────────────────────────────────────────────────────────

def ensure_tables():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS handles (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        handle TEXT UNIQUE COLLATE NOCASE,
                        display_name TEXT,
                        category TEXT,
                        state TEXT,
                        source_file TEXT,
                        added_at TIMESTAMP
                    )''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS campaign_targets (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        campaign_id TEXT,
                        handle_id INTEGER,
                        status TEXT DEFAULT 'pending',
                        attempts INTEGER DEFAULT 0,
                        last_error TEXT,
                        tweet_text TEXT,
                        llm_source TEXT,
                        posted_at TIMESTAMP,
                        added_at TIMESTAMP,
                        UNIQUE (campaign_id, handle_id)
                    )''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS post_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        campaign_id TEXT,
                        handle TEXT,
                        success INTEGER,
                        body_template TEXT,
                        tweet_text TEXT,
                        llm_source TEXT,
                        error TEXT,
                        attempted_at TIMESTAMP
                    )''')
    conn.commit()
    conn.close()


def sync_campaign_targets(campaign: dict) -> int:
    """Add handles from the campaign's CSV files (file order kept). Returns number of new targets."""
    paths = []
    for pattern in campaign["handles_files"]:
        for p in sorted(glob.glob(os.path.join(HANDLES_DIR, pattern))):
            if p not in paths:
                paths.append(p)
    if not paths:
        log_progress(f"[{campaign['id']}] no handle files match {campaign['handles_files']} in {HANDLES_DIR}")
        return 0

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    now_str = _now_str()
    added = 0
    for path in paths:
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                handle = (row.get("handle") or "").strip().lstrip("@")
                if not re.fullmatch(r"\w{1,15}", handle):
                    if handle:
                        diag_log(f"CSV skip invalid handle={handle!r} file={os.path.basename(path)!r}")
                    continue
                cursor.execute("""
                    INSERT OR IGNORE INTO handles (handle, display_name, category, state, source_file, added_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (handle, (row.get("display_name") or row.get("name") or "").strip(), (row.get("category") or "").strip(),
                      (row.get("state") or "").strip(), os.path.basename(path), now_str))
                handle_id = cursor.execute("SELECT id FROM handles WHERE handle = ?", (handle,)).fetchone()[0]
                cursor.execute("""
                    INSERT OR IGNORE INTO campaign_targets (campaign_id, handle_id, added_at) VALUES (?, ?, ?)
                """, (campaign["id"], handle_id, now_str))
                added += cursor.rowcount
    conn.commit()
    conn.close()
    return added


def _rest_cutoff() -> str:
    return (datetime.datetime.now() - datetime.timedelta(days=MIN_DAYS_BETWEEN_TAGS)).strftime('%Y-%m-%d %H:%M:%S')


def next_target_for(conn, campaign_id: str, state: str = None, exclude_target_ids=None):
    """First pending handle of this campaign that no campaign has tagged within the rest period.
    With `state`, only handles whose CSV 'state' column matches it (case-insensitive).
    `exclude_target_ids` skips targets already picked for the same tweet.
    Returns (target_id, handle, display_name, attempts, state)."""
    exclude_target_ids = [int(i) for i in (exclude_target_ids or []) if i is not None]
    sql = """
        SELECT t.id, h.handle, h.display_name, t.attempts, h.state
        FROM campaign_targets t JOIN handles h ON h.id = t.handle_id
        WHERE t.campaign_id = ? AND t.status = 'pending'
          AND (? IS NULL OR LOWER(TRIM(h.state)) = LOWER(TRIM(?)))
          AND NOT EXISTS (
              SELECT 1 FROM campaign_targets t2
              WHERE t2.handle_id = t.handle_id AND t2.status = 'posted' AND t2.posted_at >= ?
          )
    """
    params = [campaign_id, state, state, _rest_cutoff()]
    if exclude_target_ids:
        placeholders = ",".join("?" * len(exclude_target_ids))
        sql += f" AND t.id NOT IN ({placeholders})"
        params.extend(exclude_target_ids)
    sql += " ORDER BY t.id ASC LIMIT 1"
    return conn.execute(sql, params).fetchone()


def next_targets_for(conn, campaign_id: str, count: int = 1, priority_states=None):
    """Up to `count` pending targets. Priority states (e.g. Punjab) are drained first, then original id order."""
    count = max(1, int(count or 1))
    picked = []
    picked_ids = []
    for state in (priority_states or []):
        while len(picked) < count:
            row = next_target_for(conn, campaign_id, state=state, exclude_target_ids=picked_ids)
            if not row:
                break
            picked.append(row)
            picked_ids.append(row[0])
    while len(picked) < count:
        row = next_target_for(conn, campaign_id, state=None, exclude_target_ids=picked_ids)
        if not row:
            break
        picked.append(row)
        picked_ids.append(row[0])
    return picked


def format_handle_mention(handles: list) -> str:
    """Build the @mention text that replaces {HANDLE} — one handle, or ' @a and @b ' for two+."""
    tagged = []
    seen = set()
    for h in handles:
        h = (h or "").strip().lstrip("@")
        if not h:
            continue
        key = h.lower()
        if key in seen:
            continue
        seen.add(key)
        tagged.append(f"@{h}")
    if not tagged:
        return ""
    if len(tagged) == 1:
        return tagged[0]
    if len(tagged) == 2:
        return f"{tagged[0]} and {tagged[1]}"
    return ", ".join(tagged[:-1]) + f" and {tagged[-1]}"


_CM_BY_STATE_CACHE = None


def load_cm_handles_by_state(csv_path: str = None) -> dict:
    """Map lowercased state name -> CM X handle (no @). Uses CM_X_Handle; skips blank/unverified rows."""
    global _CM_BY_STATE_CACHE
    from campaign_paths import CM_HANDLES_CSV
    path = csv_path or CM_HANDLES_CSV
    if _CM_BY_STATE_CACHE is not None and csv_path is None:
        return _CM_BY_STATE_CACHE
    mapping = {}
    if not path or not os.path.isfile(path):
        return mapping
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            state = (row.get("State") or "").strip()
            handle = (row.get("CM_X_Handle") or "").strip().lstrip("@")
            if state and handle:
                mapping[state.lower()] = handle
    if csv_path is None:
        _CM_BY_STATE_CACHE = mapping
    return mapping


def cm_handles_for_targets(targets: list, already_tagged: list = None) -> list:
    """CM handles for the unique states of the chosen targets, excluding handles already in the tweet."""
    from campaign_paths import TAG_STATE_CM
    if not TAG_STATE_CM:
        return []
    skip = {(h or "").strip().lstrip("@").lower() for h in (already_tagged or []) if h}
    cms = []
    seen_states = set()
    cm_map = load_cm_handles_by_state()
    for row in targets:
        # row: (id, handle, display_name, attempts, state)
        state = (row[4] if len(row) > 4 else "") or ""
        key = state.strip().lower()
        if not key or key in seen_states:
            continue
        seen_states.add(key)
        cm = cm_map.get(key)
        if not cm:
            continue
        if cm.lower() in skip:
            continue
        cms.append(cm)
        skip.add(cm.lower())
    return cms


def pick_next(campaigns: list, state: str = None):
    """Active campaigns take turns: the one that posted least recently goes first."""
    conn = sqlite3.connect(DB_PATH)
    last_posted = {}
    for c in campaigns:
        row = conn.execute("SELECT MAX(attempted_at) FROM post_history WHERE campaign_id = ? AND success = 1",
                           (c["id"],)).fetchone()
        last_posted[c["id"]] = row[0] or ""
    ordered = sorted(campaigns, key=lambda c: (last_posted[c["id"]], c["id"]))
    for c in ordered:
        target = next_target_for(conn, c["id"], state)
        if target:
            conn.close()
            return c, target
    conn.close()
    return None, None


def get_used_templates(campaign_id: str) -> set:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("""
        SELECT body_template FROM post_history
        WHERE campaign_id = ? AND success = 1 AND body_template IS NOT NULL
    """, (campaign_id,)).fetchall()
    conn.close()
    return {normalize(r[0]) for r in rows}


def record_attempt(campaign_id: str, target_id: int, handle: str, success: bool, body_template: str,
                   tweet_text: str, llm_source: str, error: str, count_attempt: bool):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    now_str = _now_str()
    cursor.execute("""
        INSERT INTO post_history (campaign_id, handle, success, body_template, tweet_text, llm_source, error, attempted_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (campaign_id, handle, 1 if success else 0, body_template, tweet_text, llm_source, error, now_str))
    if success:
        cursor.execute("""
            UPDATE campaign_targets
            SET status = 'posted', attempts = attempts + 1, last_error = NULL,
                tweet_text = ?, llm_source = ?, posted_at = ?
            WHERE id = ?
        """, (tweet_text, llm_source, now_str, target_id))
    elif count_attempt:
        cursor.execute("""
            UPDATE campaign_targets
            SET attempts = attempts + 1, last_error = ?,
                status = CASE WHEN attempts + 1 >= ? THEN 'failed' ELSE 'pending' END
            WHERE id = ?
        """, (error, MAX_ATTEMPTS_PER_HANDLE, target_id))
    else:
        cursor.execute("UPDATE campaign_targets SET last_error = ? WHERE id = ?", (error, target_id))
    conn.commit()
    conn.close()


def print_status(campaigns: list):
    conn = sqlite3.connect(DB_PATH)
    for c in campaigns:
        counts = dict(conn.execute("""
            SELECT status, COUNT(*) FROM campaign_targets WHERE campaign_id = ? GROUP BY status
        """, (c["id"],)).fetchall())
        target = next_target_for(conn, c["id"])
        state = "ACTIVE" if c["active"] else "inactive"
        log_progress(f"[{c['id']}] {state} | {c['name']}")
        log_progress(f"    handles: {sum(counts.values())} | posted: {counts.get('posted', 0)} | "
                     f"pending: {counts.get('pending', 0)} | failed: {counts.get('failed', 0)}")
        log_progress(f"    next: @{target[1]}" if target else "    next: (none due)")
        for handle, err in conn.execute("""
            SELECT h.handle, t.last_error FROM campaign_targets t JOIN handles h ON h.id = t.handle_id
            WHERE t.campaign_id = ? AND t.status = 'failed'
        """, (c["id"],)).fetchall():
            log_progress(f"    FAILED @{handle}: {(err or '')[:120]}")
    for cid, handle, success, at in conn.execute("""
        SELECT campaign_id, handle, success, attempted_at FROM post_history ORDER BY id DESC LIMIT 5
    """).fetchall():
        log_progress(f"  recent: {at} [{cid}] @{handle} {'OK' if success else 'FAILED'}")
    conn.close()


# ── Single-run lock (Task Scheduler overlap guard) ──────────────────────────

def acquire_lock() -> bool:
    os.makedirs(LOGS_DIR, exist_ok=True)
    if os.path.exists(LOCK_PATH) and time.time() - os.path.getmtime(LOCK_PATH) > LOCK_STALE_MINUTES * 60:
        os.remove(LOCK_PATH)
    try:
        fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return True
    except FileExistsError:
        return False


def release_lock():
    try:
        os.remove(LOCK_PATH)
    except OSError:
        pass


# ── One cycle ───────────────────────────────────────────────────────────────

def run_cycle(campaigns: list, report: dict, dry_run: bool = False, state: str = None) -> int:
    """One cycle. Fills `report` (outcome, campaign, handle, tweet_text, error...) for the end-of-cycle email.
    With `state`, only handles of that state are tagged."""
    active = [c for c in campaigns if c["active"]]
    if not active:
        report["outcome"] = "NO ACTIVE CAMPAIGN"
        report["error"] = f"No active campaign in {CAMPAIGNS_DIR}"
        log_progress(report["error"])
        return 0

    campaign, target = pick_next(active, state)
    if not campaign:
        report["outcome"] = "NOTHING DUE"
        report["error"] = (f"Every active campaign is finished" + (f" for state '{state}'" if state else "")
                           + f", or its next handles are resting ({MIN_DAYS_BETWEEN_TAGS} days after being tagged).")
        log_progress(f"Nothing due: {report['error']}")
        return 0
    target_id, handle, display_name, attempts = target[:4]
    report.update(campaign=campaign, handle=handle, display_name=display_name, attempts=attempts)
    log_progress(f"Campaign: {campaign['name']} [{campaign['id']}]")
    log_progress(f"Next handle: @{handle} ({display_name or 'no name'}), previous attempts: {attempts}")

    body_template, llm_source = rewrite_message(campaign, get_used_templates(campaign["id"]))
    cms = cm_handles_for_targets([target], already_tagged=[handle])
    mention = format_handle_mention([handle] + cms)
    body_text = body_template.replace(HANDLE_TOKEN, mention)
    tail_text = " ".join(random.sample(campaign["hashtags"], len(campaign["hashtags"])))
    tweet_text = f"{body_text}\n\n{tail_text}" if tail_text else body_text
    report.update(source=llm_source, tweet_text=tweet_text)
    log_progress(f"Wording source: {llm_source} | {len(tweet_text)} chars | tags: {mention}")
    if cms:
        log_progress(f"    CM tag(s): " + ", ".join(f"@{c}" for c in cms))
    print("-" * 60 + f"\n{tweet_text}\n" + "-" * 60, flush=True)

    if dry_run:
        report["outcome"] = "DRY RUN"
        log_progress("Dry run: nothing posted, database status unchanged.")
        return 0

    slug = f"{campaign['id']}_{handle}"
    diag_log(f"START campaign={campaign['id']!r} handle={handle!r} cms={cms!r} source={llm_source!r} chars={len(tweet_text)}")
    must_contain = [f"@{h}" for h in [handle] + cms] + message_urls(campaign["message"])
    success, error, count_attempt = post_tweet(body_text, tail_text, must_contain, slug)
    record_attempt(campaign["id"], target_id, handle, success, body_template, tweet_text, llm_source,
                   error, count_attempt)

    if success:
        report["outcome"] = "POSTED"
        diag_log(f"DONE OK campaign={campaign['id']!r} handle={handle!r}")
        log_progress(f"POSTED OK: @{handle}" + (f" (+CM)" if cms else ""))
        beep_success()
        speak_text("Campaign tweet posted.")
        return 0
    report.update(outcome="FAILED", error=error)
    diag_log(f"FAILED campaign={campaign['id']!r} handle={handle!r}: {error}")
    log_progress(f"FAILED @{handle}: {error}")
    log_progress(diag_paths_hint())
    return 1


def _progress_lines(campaigns: list, state: str = None) -> list:
    lines = []
    try:
        conn = sqlite3.connect(DB_PATH)
        for c in campaigns:
            if not c["active"]:
                continue
            counts = dict(conn.execute("""
                SELECT t.status, COUNT(*) FROM campaign_targets t JOIN handles h ON h.id = t.handle_id
                WHERE t.campaign_id = ? AND (? IS NULL OR LOWER(TRIM(h.state)) = LOWER(TRIM(?)))
                GROUP BY t.status
            """, (c["id"], state, state)).fetchall())
            target = next_target_for(conn, c["id"], state)
            lines.append(f"  - {c['name']} [{c['id']}]")
            lines.append(f"      posted: {counts.get('posted', 0)} | pending: {counts.get('pending', 0)} | "
                         f"failed: {counts.get('failed', 0)} | total: {sum(counts.values())}")
            lines.append(f"      next handle: @{target[1]}" if target else "      next handle: (none due)")
        conn.close()
    except Exception as e:
        lines.append(f"  (could not read progress: {e})")
    return lines or ["  (no active campaign)"]


def send_cycle_report(report: dict, campaigns: list):
    end_time = datetime.datetime.now()
    campaign = report.get("campaign")
    handle = report.get("handle")
    outcome = report.get("outcome", "UNKNOWN")
    subject = f"Twitter Campaign: {outcome}" + (f" @{handle}" if handle else "")
    if campaign:
        subject += f" ({campaign['name']})"

    lines = [
        "Hello,",
        "",
        "A Twitter campaign cycle has finished.",
        "",
        f"Result: {outcome}",
        f"Started: {report['started'].strftime('%d %b %Y %H:%M:%S')}",
        f"Finished: {end_time.strftime('%d %b %Y %H:%M:%S')}",
        f"Duration: {str(end_time - report['started']).split('.')[0]}",
    ]
    if campaign:
        lines.append(f"Campaign: {campaign['name']} [{campaign['id']}]")
    if report.get("state"):
        lines.append(f"State filter: {report['state']}")
    if handle:
        lines.append(f"Handle: @{handle} ({report.get('display_name') or 'no name'}) - https://x.com/{handle}")
        lines.append(f"Previous attempts for this handle: {report.get('attempts', 0)}")
    if report.get("source"):
        lines.append(f"Wording source: {report['source']}")
    if report.get("error"):
        lines += ["", f"Details: {report['error']}"]
    if report.get("tweet_text"):
        lines += ["", "Tweet text:" if outcome == "POSTED" else "Tweet text (not posted):",
                  "-" * 40, report["tweet_text"], "-" * 40]
    lines += ["", "Campaign progress" + (f" ({report['state']} handles)" if report.get("state") else "") + ":"]
    lines += _progress_lines(campaigns, report.get("state"))
    if outcome in ("FAILED", "ERROR"):
        lines += ["", diag_paths_hint()]
    lines += ["", "Regards,", "Your Automation Bot"]
    send_report_email(subject, "\n".join(lines))


def send_batch_report(reports: list, campaigns: list, started, state: str = None):
    """One email for every tweet in the cycle, instead of one email per tweet."""
    end_time = datetime.datetime.now()
    posted = [r for r in reports if r.get("outcome") == "POSTED"]
    failed = [r for r in reports if r.get("outcome") in ("FAILED", "ERROR")]
    campaign = campaigns[0] if len(campaigns) == 1 else None
    subject = f"Twitter Campaign: {len(posted)} posted, {len(failed)} failed"
    if state:
        subject += f" ({state})"
    elif campaign:
        subject += f" ({campaign['name']})"

    lines = [
        "Hello,",
        "",
        "A Twitter campaign cycle has finished.",
        "",
        f"Tweets this cycle: {len(reports)}",
        f"Posted: {len(posted)}",
        f"Failed: {len(failed)}",
        f"Started: {started.strftime('%d %b %Y %H:%M:%S')}",
        f"Finished: {end_time.strftime('%d %b %Y %H:%M:%S')}",
        f"Duration: {str(end_time - started).split('.')[0]}",
    ]
    if campaign:
        lines.append(f"Campaign: {campaign['name']} [{campaign['id']}]")
    if state:
        lines.append(f"State filter: {state}")
    lines += ["", "Tweets:"]
    for n, report in enumerate(reports, 1):
        outcome = report.get("outcome", "UNKNOWN")
        handle = report.get("handle")
        who = f"@{handle}" if handle else "(no handle)"
        name = report.get("display_name") or ""
        lines.append(f"  {n}. {outcome}  {who}" + (f" ({name})" if name else ""))
        if report.get("source"):
            lines.append(f"      Wording: {report['source']}")
        if report.get("error"):
            lines.append(f"      Details: {report['error']}")
        if report.get("tweet_text"):
            label = "Tweet" if outcome == "POSTED" else "Tweet (not posted)"
            lines += [f"      {label}:", "      " + "-" * 36]
            lines += ["      " + row for row in report["tweet_text"].splitlines()]
            lines.append("      " + "-" * 36)
    lines += ["", "Campaign progress" + (f" ({state} handles)" if state else "") + ":"]
    lines += _progress_lines(campaigns, state)
    if failed:
        lines += ["", diag_paths_hint()]
    lines += ["", "Regards,", "Your Automation Bot"]
    send_report_email(subject, "\n".join(lines))


def main(argv: list) -> int:
    started = datetime.datetime.now()
    args = [a.lower() for a in argv]
    only = None
    if "--campaign" in args:
        idx = args.index("--campaign")
        if idx + 1 >= len(argv):
            print("Usage: python run_campaign_tweet.py --campaign <campaign file name without .json>")
            return 1
        only = argv[idx + 1]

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
        print_status(campaigns)
        return 0

    if not acquire_lock():
        log_progress(f"Another run is in progress ({LOCK_PATH}). Exiting.")
        return 0
    dry_run = "--dry-run" in args
    report = {"started": started, "outcome": "UNKNOWN"}
    try:
        return run_cycle(campaigns, report, dry_run=dry_run)
    except Exception as e:
        tb = traceback.format_exc()
        report.update(outcome="ERROR", error=f"{e}\n\n{tb}")
        diag_log(f"CYCLE ERROR: {e}\n{tb}")
        log_progress(f"CYCLE ERROR: {e}")
        return 1
    finally:
        release_lock()
        if not dry_run:
            send_cycle_report(report, campaigns)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main(sys.argv[1:]))
