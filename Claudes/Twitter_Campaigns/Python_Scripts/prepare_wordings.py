"""
prepare_wordings.py
===================
Generates tweet wordings for ONE campaign in advance and stores them in the database
(table prepared_wordings), so run_other_states_campaign.py can post without waiting for the AI.

- HeyRoute is tried first. When it is rate limited, NVIDIA NIM keys are used (same order as llm_rewriter.py).
- Each wording keeps the {HANDLE} slot; the handle is filled in only when the tweet is posted.
- Every wording passes the same checks as a live rewrite (validate_body in llm_rewriter.py: facts, URL,
  {HANDLE} once, length, paragraphs) and never repeats an earlier tweet or another prepared wording.
- A wording is marked used only after its tweet is posted, so wordings of failed tweets are reused.
- When a provider answers "rate limit exceeded" (429) that key is paused and another key is tried.
- A rejected NVIDIA wording is sent back once to be corrected, then checked again.

Usage:
    python prepare_wordings.py --campaign <id>              (top up to one unused wording per pending handle)
    python prepare_wordings.py --campaign <id> --count 50   (generate 50 more)
    python prepare_wordings.py --campaign <id> --status     (prepared / used / unused counts)
"""

import sys
import os
import time
import sqlite3
import datetime
import threading
from concurrent.futures import ThreadPoolExecutor

from openai import OpenAI

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from campaign_paths import DB_PATH, CAMPAIGNS_DIR
from x_poster import diag_log
from llm_rewriter import (HEYROUTE_TIMEOUT, HANDLE_TOKEN, LLM_MAX_TOKENS, _load_heyroute_key,
                          _discover_nvidia_key_files, _load_nvidia_key, _ask_llm, _system_prompt,
                          _clean_llm_body, validate_body, normalize)
from run_campaign_tweet import log_progress, load_campaigns, ensure_tables, get_used_templates

PARALLEL_REQUESTS = 2
MAX_CONSECUTIVE_FAILURES = 12
MAX_REJECT_STREAK = 80
RATE_LIMIT_PAUSE_SEC = 120
RATE_LIMIT_MAX_WAIT_SEC = 30 * 60
PREPARE_NVIDIA_TIMEOUT = 60.0


def _now_str() -> str:
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _arg_value(argv: list, name: str):
    args = [a.lower() for a in argv]
    if name not in args:
        return None
    idx = args.index(name)
    return argv[idx + 1] if idx + 1 < len(argv) else ""


# ── Database ────────────────────────────────────────────────────────────────

def ensure_prepared_table():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute('''CREATE TABLE IF NOT EXISTS prepared_wordings (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        campaign_id TEXT,
                        body_template TEXT,
                        llm_source TEXT,
                        created_at TIMESTAMP,
                        used_at TIMESTAMP,
                        used_handle TEXT
                    )''')
    conn.commit()
    conn.close()


def prepared_templates(campaign_id: str) -> set:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT body_template FROM prepared_wordings WHERE campaign_id = ?", (campaign_id,)).fetchall()
    conn.close()
    return {normalize(r[0]) for r in rows}


def save_prepared(campaign_id: str, body_template: str, llm_source: str):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        INSERT INTO prepared_wordings (campaign_id, body_template, llm_source, created_at) VALUES (?, ?, ?, ?)
    """, (campaign_id, body_template, llm_source, _now_str()))
    conn.commit()
    conn.close()


def next_prepared_wording(campaign_id: str):
    """(id, body_template, llm_source) of the oldest unused wording, or None when the pool is empty."""
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("""
        SELECT id, body_template, llm_source FROM prepared_wordings
        WHERE campaign_id = ? AND used_at IS NULL ORDER BY id ASC LIMIT 1
    """, (campaign_id,)).fetchone()
    conn.close()
    return row


def mark_prepared_used(wording_id: int, handle: str):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("UPDATE prepared_wordings SET used_at = ?, used_handle = ? WHERE id = ?",
                 (_now_str(), handle, wording_id))
    conn.commit()
    conn.close()


def pool_counts(campaign_id: str) -> tuple:
    """(unused wordings, used wordings, pending handles)."""
    conn = sqlite3.connect(DB_PATH)
    unused = conn.execute("SELECT COUNT(*) FROM prepared_wordings WHERE campaign_id = ? AND used_at IS NULL",
                          (campaign_id,)).fetchone()[0]
    used = conn.execute("SELECT COUNT(*) FROM prepared_wordings WHERE campaign_id = ? AND used_at IS NOT NULL",
                        (campaign_id,)).fetchone()[0]
    pending = conn.execute("SELECT COUNT(*) FROM campaign_targets WHERE campaign_id = ? AND status = 'pending'",
                           (campaign_id,)).fetchone()[0]
    conn.close()
    return unused, used, pending


# ── Generation ──────────────────────────────────────────────────────────────

def _is_rate_limit(err: Exception) -> bool:
    text = str(err)
    return "429" in text or "rate_limit" in text


def _repair_body(client, model, campaign, body, reason, timeout) -> str:
    """One correction pass when a rewrite misses a check. Returns the cleaned text."""
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": _system_prompt(campaign)},
            {"role": "user", "content": f"Rewrite this tweet:\n\n{campaign['message']}"},
            {"role": "assistant", "content": body or ""},
            {"role": "user", "content": (
                f"That rewrite was rejected: {reason}. "
                "Fix it and return ONLY the corrected tweet. "
                f"The placeholder {HANDLE_TOKEN} must appear exactly once, in the middle of a sentence. "
                "Put a blank line between paragraphs. "
                "Keep every required fact and URL from the original."
            )},
        ],
        temperature=0.7,
        max_tokens=LLM_MAX_TOKENS,
        timeout=timeout,
    )
    return _clean_llm_body(response.choices[0].message.content or "")


def prepare(campaign: dict, count: int) -> int:
    heyroute = _load_heyroute_key()
    try:
        nvidia_files = _discover_nvidia_key_files()
    except FileNotFoundError as e:
        nvidia_files = []
        diag_log(f"PREPARE NVIDIA keys unavailable: {e}")
    if not heyroute and not nvidia_files:
        log_progress("No HeyRoute or NVIDIA key available (see campaign.log). Nothing prepared.")
        return 0

    parts = []
    if heyroute:
        parts.append("HeyRoute")
    if nvidia_files:
        parts.append(f"NVIDIA ({len(nvidia_files)} keys)")
    log_progress(f"Preparing {count} wording(s) with {' then '.join(parts)} ({PARALLEL_REQUESTS} at a time)...")

    lock = threading.Lock()
    known = get_used_templates(campaign["id"]) | prepared_templates(campaign["id"])
    state = {
        "saved": 0,
        "consecutive_failures": 0,
        "reject_streak": 0,
        "heyroute_until": 0.0,
        "nvidia_until": {},
        "nvidia_idx": 0,
        "busy": set(),
        "all_limited_since": None,
        "stop": "",
    }

    def choose_source():
        """Under lock. ('heyroute', None), ('nvidia', path), or ('wait', seconds)."""
        now = time.time()
        if heyroute and now >= state["heyroute_until"]:
            return "heyroute", None
        ready = [p for p in nvidia_files if p not in state["busy"] and now >= state["nvidia_until"].get(p, 0)]
        if ready:
            path = ready[state["nvidia_idx"] % len(ready)]
            state["nvidia_idx"] += 1
            state["busy"].add(path)
            return "nvidia", path
        waits = []
        if heyroute and state["heyroute_until"] > now:
            waits.append(state["heyroute_until"] - now)
        for path, until in state["nvidia_until"].items():
            if path not in state["busy"] and until > now:
                waits.append(until - now)
        if state["busy"] and not waits:
            waits.append(1.0)
        if not waits:
            return "wait", float(RATE_LIMIT_PAUSE_SEC)
        return "wait", max(1.0, min(float(RATE_LIMIT_PAUSE_SEC), min(waits)))

    def worker(_):
        while True:
            with lock:
                if state["stop"] or state["saved"] >= count:
                    return
                avoid = set(known)
                choice, detail = choose_source()
            if choice == "wait":
                with lock:
                    since = state["all_limited_since"] = state["all_limited_since"] or time.time()
                    if time.time() - since > RATE_LIMIT_MAX_WAIT_SEC:
                        state["stop"] = f"rate limit lasted over {RATE_LIMIT_MAX_WAIT_SEC // 60} minutes"
                        return
                pause = int(detail)
                log_progress(f"All keys rate limited - pausing {pause}s before trying again")
                time.sleep(detail)
                continue

            source = "heyroute" if choice == "heyroute" else os.path.basename(detail)
            try:
                if choice == "heyroute":
                    client = OpenAI(api_key=heyroute["api_key"], base_url=heyroute["base_url"],
                                    timeout=HEYROUTE_TIMEOUT, max_retries=0)
                    body = _ask_llm(client, heyroute["model"], campaign, HEYROUTE_TIMEOUT, avoid)
                else:
                    key = _load_nvidia_key(detail)
                    source = key["key_id"]
                    client = OpenAI(api_key=key["api_key"], base_url=key["base_url"],
                                    timeout=PREPARE_NVIDIA_TIMEOUT, max_retries=0)
                    body = _ask_llm(client, key["model"], campaign, PREPARE_NVIDIA_TIMEOUT, avoid)
                    reason = validate_body(body, campaign, avoid)
                    if reason:
                        body = _repair_body(client, key["model"], campaign, body, reason, PREPARE_NVIDIA_TIMEOUT)
                with lock:
                    state["all_limited_since"] = None
                    reason = validate_body(body, campaign, known)
                    if reason:
                        raise ValueError(f"rejected: {reason}")
                    if state["stop"] or state["saved"] >= count:
                        return
                    save_prepared(campaign["id"], body, source)
                    known.add(normalize(body))
                    state["saved"] += 1
                    state["consecutive_failures"] = 0
                    state["reject_streak"] = 0
                    log_progress(f"prepared {state['saved']}/{count} via {source} ({len(body)} chars)")
            except Exception as e:
                diag_log(f"PREPARE FAIL campaign={campaign['id']!r} source={source!r}: {e}")
                if _is_rate_limit(e):
                    with lock:
                        until = time.time() + RATE_LIMIT_PAUSE_SEC
                        if choice == "heyroute":
                            state["heyroute_until"] = until
                        else:
                            state["nvidia_until"][detail] = until
                    log_progress(f"{source} rate limit reached - trying another key")
                    continue
                rejected = str(e).startswith("rejected:") or "rejected:" in str(e)
                with lock:
                    state["all_limited_since"] = None
                    if rejected:
                        state["consecutive_failures"] = 0
                        state["reject_streak"] += 1
                        if state["reject_streak"] >= MAX_REJECT_STREAK:
                            state["stop"] = f"{MAX_REJECT_STREAK} rejected wordings in a row"
                    else:
                        state["reject_streak"] = 0
                        state["consecutive_failures"] += 1
                        if state["consecutive_failures"] >= MAX_CONSECUTIVE_FAILURES:
                            state["stop"] = f"{MAX_CONSECUTIVE_FAILURES} failures in a row"
                log_progress(f"{source} attempt failed: {str(e)[:120]}")
            finally:
                if choice == "nvidia":
                    with lock:
                        state["busy"].discard(detail)

    with ThreadPoolExecutor(max_workers=PARALLEL_REQUESTS) as pool:
        list(pool.map(worker, range(PARALLEL_REQUESTS)))

    if state["stop"]:
        log_progress(f"STOPPED: {state['stop']}. Rerun later to top up.")
    diag_log(f"PREPARE DONE campaign={campaign['id']!r} saved={state['saved']} requested={count}")
    return state["saved"]


def main(argv: list) -> int:
    args = [a.lower() for a in argv]
    only = (_arg_value(argv, "--campaign") or "").strip()
    if not only:
        print("Usage: python prepare_wordings.py --campaign <campaign file name without .json> [--count N] [--status]")
        return 1
    ensure_tables()
    ensure_prepared_table()
    campaigns = [c for c in load_campaigns() if c["id"].lower() == only.lower()]
    if not campaigns:
        log_progress(f"Campaign '{only}' not found in {CAMPAIGNS_DIR}")
        return 1
    campaign = campaigns[0]

    unused, used, pending = pool_counts(campaign["id"])
    log_progress(f"[{campaign['id']}] prepared wordings: unused {unused} | used {used} | pending handles {pending}")
    if "--status" in args:
        return 0

    count_raw = _arg_value(argv, "--count")
    try:
        count = int(count_raw) if count_raw is not None else max(0, pending - unused)
    except ValueError:
        print("--count needs a number, e.g. --count 50")
        return 1
    if count <= 0:
        log_progress("Enough wordings are already prepared. Nothing to do.")
        return 0

    saved = prepare(campaign, count)
    unused, used, pending = pool_counts(campaign["id"])
    log_progress(f"Done: {saved} new | unused {unused} | used {used} | pending handles {pending}")
    return 0 if saved else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main(sys.argv[1:]))
