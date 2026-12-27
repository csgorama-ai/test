#!/usr/bin/env python3
"""Send a sample of Indonesia colleges skipped by Elastic verification.

The main mailer only sends addresses Elastic Email marks Valid. This script
sends colleges already recorded as verify:Unknown or verify:Risky, without
checking verification again. Addresses marked verify:Invalid stay unsent.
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
    apply_placeholders,
    clean_email,
    load_config,
    load_rate_limits,
    load_template,
    milestone_pause_after,
    pick_seconds,
    record_sent_status,
    resolve_db_path,
    send_one,
    set_tracking_table,
    validate_credentials,
    PROJECT_DIR,
)
from do_not_email import refresh_and_load_college_block, load_bounce_and_unsubscribe_set
from sync_elastic_bounces import run_bounce_sync

DEFAULT_SAMPLE = 200
SENDABLE_SKIP_REASONS = ("verify:Unknown", "verify:Risky")


def get_skipped_candidates(db_path, run_limit):
    """Colleges the Expert Hire run skipped, excluding block list and bounces."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    placeholders = ",".join("?" for _ in SENDABLE_SKIP_REASONS)
    rows = conn.execute(
        f"""
        SELECT email, company_name, entity_key, error_message
        FROM {send_emails.TRACKING_TABLE}
        WHERE status = 'invalid'
          AND error_message IN ({placeholders})
        ORDER BY id ASC
        """,
        SENDABLE_SKIP_REASONS,
    ).fetchall()
    conn.close()

    blocked = refresh_and_load_college_block()
    print(f"[Do-not-email] College block list: {len(blocked)} addresses (all college campaigns)")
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
            "company_name": (row["company_name"] or "").strip() or "your college",
            "entity_key": (row["entity_key"] or "").strip(),
            "skip_reason": row["error_message"] or "",
        })
        if len(candidates) >= max(1, int(run_limit)):
            break
    return candidates


def send_unverified_sample(cfg, limit=None, no_prompt=False, dry_run=False):
    set_tracking_table(cfg)
    transport = validate_credentials(cfg)
    run_bounce_sync()
    db_path = resolve_db_path(cfg)
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    campaign = cfg.get("campaign") or {}
    subject_template = (campaign.get("subject") or "").strip()
    if not subject_template:
        raise ValueError("Set campaign.subject in mail_config.json")
    monitor_email = (campaign.get("monitor_email") or "").strip() or None
    calendar_link = (campaign.get("calendar_link") or "").strip()
    cycle_limit = int(limit or DEFAULT_SAMPLE)
    campaign_label = (campaign.get("label") or "InternSafari Indonesia Colleges").strip()
    template_html = load_template(cfg, PROJECT_DIR)
    rate_limits = load_rate_limits(cfg)
    candidates = get_skipped_candidates(db_path, cycle_limit)

    print("=" * 70)
    print(f"=== {campaign_label} — unverified sample ===")
    print("=" * 70)
    print(f"[Subject]      : {subject_template}")
    print(f"[Send Method] : {transport['send_method']}")
    print(f"[Sender]      : {transport['sender_name']} <{transport['sender_email']}>")
    print(f"[Database]    : {db_path}")
    print("[Mode]        : no verification; previously skipped Unknown/Risky only")
    print(f"[Candidates]  : {len(candidates)} (send up to {cycle_limit})")
    print("=" * 70)

    if not candidates:
        print("No skipped college candidates available.")
        return

    if dry_run:
        for candidate in candidates:
            print(f"  DRY {candidate['company_name']} | {candidate['email']} | {candidate['skip_reason']}")
        print(f"[Dry run] Would send {len(candidates)}. No emails sent.")
        return

    if not no_prompt:
        input(f"\nPress ENTER to send up to {len(candidates)} skipped college emails...")

    log_path = start_cycle_log(PROJECT_DIR / "logs", prefix="unverified_sample", keep=CYCLE_LOG_KEEP)
    cycle_log = CycleLogWriter(log_path, max_lines=DEFAULT_MAX_LINES)
    console = RollingConsole(
        max_lines=CONSOLE_MAX_LINES,
        banner_fn=lambda: "",
        file_writer=cycle_log,
    )
    sent_in_cycle = 0
    failed_in_cycle = 0
    send_attempts = 0
    try:
        console.writeln(
            f"[Cycle] No verification. Send up to {cycle_limit} previously skipped colleges. "
            f"BCC on first send only: {monitor_email or '(none)'}"
        )
        for candidate in candidates:
            if sent_in_cycle >= cycle_limit:
                break
            email = candidate["email"]
            college_name = candidate["company_name"]
            entity_key = candidate.get("entity_key") or ""
            subject = apply_placeholders(subject_template, college_name, calendar_link)
            body = apply_placeholders(template_html, college_name, calendar_link)
            send_attempts += 1
            should_bcc = bool(monitor_email and send_attempts == 1)
            bcc_tag = f" + BCC {monitor_email}" if should_bcc else ""
            console.writeln(
                f"[{time.strftime('%H:%M:%S')}] "
                f"[{sent_in_cycle + 1}/{cycle_limit}] "
                f"{college_name} -> {email}{bcc_tag}"
            )
            try:
                msg_id = send_one(
                    transport, email, subject, body,
                    bcc_email=monitor_email if should_bcc else None,
                )
                console.writeln(f"  OK  {college_name} | {email} | id={msg_id}")
                record_sent_status(
                    db_path, email, college_name, transport["sender_email"],
                    subject, "sent", None, str(msg_id), entity_key=entity_key,
                )
                sent_in_cycle += 1
            except Exception as e:
                console.writeln(f"  FAIL {college_name} | {email} | {e}")
                record_sent_status(
                    db_path, email, college_name, transport["sender_email"],
                    subject, "failed", str(e), None, entity_key=entity_key,
                )
                failed_in_cycle += 1

            milestone = milestone_pause_after(sent_in_cycle, rate_limits["milestones"])
            if milestone and sent_in_cycle < cycle_limit:
                every, pause_bounds = milestone
                pause_s = pick_seconds(pause_bounds)
                if pause_s > 0:
                    console.writeln(
                        f"[{time.strftime('%H:%M:%S')}] [Rate limit] "
                        f"Reached {sent_in_cycle} (every {every}) - pausing {pause_s}s..."
                    )
                    time.sleep(pause_s)
            elif sent_in_cycle < cycle_limit:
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


def main():
    parser = argparse.ArgumentParser(
        description="Send Indonesia colleges skipped as Unknown or Risky, without verification"
    )
    parser.add_argument("--limit", type=int, default=DEFAULT_SAMPLE, help="How many to send (default 200)")
    parser.add_argument("--no-prompt", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--config", default=None)
    args = parser.parse_args()

    cfg, cfg_path = load_config(args.config)
    print(f"[Config] Loaded {cfg_path}")
    send_unverified_sample(
        cfg,
        limit=args.limit,
        no_prompt=args.no_prompt,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
