#!/usr/bin/env python3
"""InternSafari India employers — send without Elastic email verification.

Copy of the hire-interns flow that skips verify_emails_bulk so verify quota
can be used on international campaigns. Local blocklists / already-sent
dedupe still apply.

Usage:
  python3 send_emails_no_verify.py --limit 100 --no-prompt
  python3 send_emails_no_verify.py --dry-run --limit 5
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ensure this folder is on path for sibling imports
DIR = Path(__file__).resolve().parent
if str(DIR) not in sys.path:
    sys.path.insert(0, str(DIR))

import send_emails as base  # noqa: E402


def _all_valid(_api_key, emails, log_fn=None):
    """Stand-in for Elastic verify: treat every address as Valid."""
    if log_fn:
        log_fn(f"[No-verify] Skipping Elastic verify for {len(emails)} emails")
    return {str(e).lower(): "Valid" for e in emails}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Send InternSafari hire-intern emails WITHOUT Elastic verification"
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--test-to", default=None)
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Override batch size (default campaign.cycle_limit, usually 100)",
    )
    parser.add_argument("--config", default=None)
    parser.add_argument("--no-prompt", action="store_true")
    parser.add_argument(
        "--campaign",
        default=None,
        help="Override active_campaign, e.g. --campaign campaign_3",
    )
    args = parser.parse_args()

    # Patch verify used by send_emails.send_hire_intern_emails
    base.verify_emails_bulk = _all_valid

    cfg, cfg_path = base.load_config(args.config, campaign=args.campaign)
    print(f"[Config] Loaded {cfg_path}")
    print("[Mode] NO Elastic verification — send candidates after local dedupe/blocklist")
    base.send_hire_intern_emails(
        cfg,
        dry_run=args.dry_run,
        limit=args.limit,
        test_to=args.test_to,
        no_prompt=args.no_prompt,
    )
    base.run_bounce_sync()


if __name__ == "__main__":
    main()
