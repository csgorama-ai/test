#!/usr/bin/env python3
"""Send India Employers for Internsafar addresses skipped as verify:Unknown.

The main campaign only sends addresses Elastic Email marks Valid. This script
sends addresses already recorded as verify:Unknown, without checking again.
verify:Risky and verify:Invalid stay unsent.
"""

import argparse
import sqlite3
import time

from console_refresh import RollingConsole
from cycle_logger import CycleLogWriter, start_cycle_log, DEFAULT_MAX_LINES
import send_emails
from send_emails import (
    CONSOLE_MAX_LINES,
    CYCLE_LOG_KEEP,
    PROJECT_DIR,
    apply_placeholders,
    clean_email,
    load_config,
    load_rate_limits,
    load_template,
    milestone_pause_after,
    pick_seconds,
    record_sent_status,
    resolve_tracking_db,
    send_one,
    validate_credentials,
)
from do_not_email import load_bounce_and_unsubscribe_set, refresh_and_load_college_block
from sync_elastic_bounces import run_bounce_sync

SOURCE_DB = "India Employers for Internsafar"


def get_unknown_candidates(tracking_db, run_limit):
    """Unknown addresses from the Internsafar employer list, excluding bounces."""
    conn = sqlite3.connect(str(tracking_db))
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        f"""
        SELECT email, company_name, entity_key, source_db, error_message
        FROM {send_emails.TRACKING_TABLE}
        WHERE status = 'invalid'
          AND source_db = ?
          AND (error_message = 'verify:Unknown' OR error_message LIKE 'verify:Unknown:%')
        ORDER BY id ASC
        """,
        (SOURCE_DB,),
    ).fetchall()
    conn.close()

    blocked = refresh_and_load_college_block()
    print(f"[Do-not-email] College block list: {len(blocked)} addresses (college + intern campaigns)")
    bounced = load_bounce_and_unsubscribe_set()
    print(f"[Do-not-email] Hard bounces + unsubscribes: {len(bounced)} addresses (Elastic)")
    held = blocked | bounced

    candidates = []
    seen = set()
    for row in rows:
        email = clean_email(row["email"])
        domain = email.partition("@")[2] if email else ""
        if (
            not email
            or email in seen
            or email in held
            or domain.startswith(".")
            or ".." in domain
        ):
            continue
        seen.add(email)
        candidates.append({
            "email": email,
            "company_name": (row["company_name"] or "").strip() or "your company",
            "entity_key": (row["entity_key"] or "").strip(),
            "source_db": (row["source_db"] or "").strip(),
            "skip_reason": row["error_message"] or "",
        })
        if len(candidates) >= max(1, int(run_limit)):
            break
    return candidates


def send_unknown(cfg, limit, no_prompt=False):
    transport = validate_credentials(cfg)
    run_bounce_sync()
    tracking_db = resolve_tracking_db(cfg)
    if not tracking_db.exists():
        raise FileNotFoundError(f"Tracking database not found: {tracking_db}")

    campaign = cfg.get("campaign") or {}
    subject_template = (campaign.get("subject") or "").strip()
    if not subject_template:
        raise ValueError("Set campaign.subject in mail_config.json")
    monitor_email = (campaign.get("monitor_email") or "").strip() or None
    calendar_link = (campaign.get("calendar_link") or "").strip()
    campaign_label = (campaign.get("label") or "InternSafari Hire Interns").strip()
    template_html = load_template(cfg, PROJECT_DIR)
    rate_limits = load_rate_limits(cfg)
    candidates = get_unknown_candidates(tracking_db, limit)

    print("=" * 70)
    print(f"=== {campaign_label} — verify:Unknown only ===")
    print("=" * 70)
    print(f"[Subject]      : {subject_template}")
    print(f"[Send Method] : {transport['send_method']}")
    print(f"[Sender]      : {transport['sender_name']} <{transport['sender_email']}>")
    print(f"[Tracking DB] : {tracking_db}")
    print(f"[Source]      : {SOURCE_DB}")
    print("[Mode]        : no verification; previously skipped Unknown only")
    print(f"[Candidates]  : {len(candidates)} (send up to {limit})")
    print("=" * 70)

    if not candidates:
        print("No verify:Unknown employer candidates available.")
        return

    if not no_prompt:
        input(f"\nPress ENTER to send up to {len(candidates)} Unknown employer emails...")

    log_path = start_cycle_log(PROJECT_DIR / "logs", prefix="unknown", keep=CYCLE_LOG_KEEP)
    cycle_log = CycleLogWriter(log_path, max_lines=DEFAULT_MAX_LINES)
    sent_in_cycle = 0
    failed_in_cycle = 0
    send_attempts = 0

    def rolling_banner():
        return (
            f"{time.strftime('%Y-%m-%d %H:%M:%S')} === Unknown employers | "
            f"sent {sent_in_cycle}/{limit} | failed {failed_in_cycle} ==="
        )

    console = RollingConsole(
        max_lines=CONSOLE_MAX_LINES,
        banner_fn=rolling_banner,
        file_writer=cycle_log,
    )
    try:
        console.writeln(
            f"[Cycle] No verification. Send up to {limit} verify:Unknown employers. "
            f"BCC on first send only: {monitor_email or '(none)'}"
        )
        for candidate in candidates:
            if sent_in_cycle >= limit:
                break
            email = candidate["email"]
            company_name = candidate["company_name"]
            entity_key = candidate.get("entity_key") or ""
            source_db = candidate.get("source_db") or ""
            subject = apply_placeholders(subject_template, company_name, calendar_link)
            body = apply_placeholders(template_html, company_name, calendar_link)
            send_attempts += 1
            should_bcc = bool(monitor_email and send_attempts == 1)
            bcc_tag = f" + BCC {monitor_email}" if should_bcc else ""
            console.writeln(
                f"[{time.strftime('%H:%M:%S')}] "
                f"[{sent_in_cycle + 1}/{limit}] "
                f"{company_name} -> {email}{bcc_tag}"
            )
            try:
                msg_id = send_one(
                    transport, email, subject, body,
                    bcc_email=monitor_email if should_bcc else None,
                )
                console.writeln(f"  OK  {company_name} | {email} | id={msg_id}")
                record_sent_status(
                    tracking_db, email, company_name, transport["sender_email"],
                    subject, "sent", None, str(msg_id),
                    entity_key=entity_key, source_db=source_db,
                )
                sent_in_cycle += 1
            except Exception as e:
                console.writeln(f"  FAIL {company_name} | {email} | {e}")
                record_sent_status(
                    tracking_db, email, company_name, transport["sender_email"],
                    subject, "failed", str(e), None,
                    entity_key=entity_key, source_db=source_db,
                )
                failed_in_cycle += 1

            milestone = milestone_pause_after(sent_in_cycle, rate_limits["milestones"])
            if milestone and sent_in_cycle < limit:
                every, pause_bounds = milestone
                pause_s = pick_seconds(pause_bounds)
                if pause_s > 0:
                    console.writeln(
                        f"[{time.strftime('%H:%M:%S')}] [Rate limit] "
                        f"Reached {sent_in_cycle} (every {every}) - pausing {pause_s}s..."
                    )
                    time.sleep(pause_s)
            elif sent_in_cycle < limit:
                gap = pick_seconds(rate_limits["between_emails_seconds"])
                if gap > 0:
                    time.sleep(gap)

        console.writeln(f"[Finished] Sent {sent_in_cycle}, failed {failed_in_cycle}.")
    finally:
        cycle_log.close()

    print(
        f"\n[Finished] {campaign_label}: sent {sent_in_cycle}, failed {failed_in_cycle}."
    )
    print(f"[Log] {log_path}")
    run_bounce_sync()


def main():
    parser = argparse.ArgumentParser(
        description="Send India Employers for Internsafar addresses skipped as verify:Unknown"
    )
    parser.add_argument("--limit", type=int, default=20000, help="How many to send (default 20000)")
    parser.add_argument("--no-prompt", action="store_true")
    parser.add_argument("--config", default=None)
    parser.add_argument("--campaign", default="campaign_3")
    args = parser.parse_args()

    cfg, cfg_path = load_config(args.config, campaign=args.campaign)
    print(f"[Config] Loaded {cfg_path}")
    send_unknown(cfg, limit=args.limit, no_prompt=args.no_prompt)


if __name__ == "__main__":
    main()
