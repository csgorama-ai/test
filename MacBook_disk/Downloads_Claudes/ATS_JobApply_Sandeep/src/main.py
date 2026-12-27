#!/usr/bin/env python3
"""ATS Job Apply entrypoint.

Default: Greenhouse only (one job). Other ATS types are not run until requested.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ats.ashby import apply_ashby
from src.ats.greenhouse import apply_greenhouse
from src.ats.lever import apply_lever
from src.config_loader import load_applicant, load_email_credentials, load_settings, resolve_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ATS Job Apply")
    parser.add_argument(
        "--ats",
        default="ashby",
        choices=["greenhouse", "lever", "ashby", "workday", "smartrecruiters", "bamboohr", "jobvite"],
        help="ATS to run (one at a time)",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Force live_apply=true for this run",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Force live_apply=false (fill only, no submit)",
    )
    args = parser.parse_args(argv)

    settings = load_settings()
    if args.live:
        settings["live_apply"] = True
    if args.dry_run:
        settings["live_apply"] = False

    applicant = load_applicant(settings)
    email_login, email_pw = load_email_credentials(settings)

    print("ATS Job Apply")
    print(f"  ats={args.ats}")
    print(f"  live_apply={bool(settings.get('live_apply'))}")
    print(f"  applicant_email={applicant.get('email')}")
    print(f"  imap_mailbox={email_login}")
    print(f"  settings={settings.get('_settings_path')}")

    if args.ats == "greenhouse":
        result = apply_greenhouse(
            settings,
            applicant,
            email_login=email_login,
            email_app_password=email_pw,
        )
    elif args.ats == "lever":
        result = apply_lever(
            settings,
            applicant,
            email_login=email_login,
            email_app_password=email_pw,
        )
    elif args.ats == "ashby":
        result = apply_ashby(settings, applicant)
    elif args.ats == "workday":
        from src.ats.workday import apply_workday

        result = apply_workday(
            settings,
            applicant,
            email_login=email_login,
            email_app_password=email_pw,
        )
    elif args.ats == "smartrecruiters":
        from src.ats.smartrecruiters import apply_smartrecruiters

        result = apply_smartrecruiters(settings, applicant)
    elif args.ats == "bamboohr":
        from src.ats.bamboohr import apply_bamboohr

        result = apply_bamboohr(settings, applicant)
    elif args.ats == "jobvite":
        from src.ats.jobvite import apply_jobvite

        result = apply_jobvite(settings, applicant)
    else:
        raise SystemExit(f"ATS not enabled yet: {args.ats}")

    result["finished_at"] = datetime.now(timezone.utc).isoformat()
    out = resolve_path(settings, "results_path")
    out.parent.mkdir(parents=True, exist_ok=True)
    # Append-friendly: write latest + keep history list
    history_path = out.with_name("apply_results_history.json")
    history = []
    if history_path.exists():
        try:
            history = json.loads(history_path.read_text(encoding="utf-8"))
        except Exception:
            history = []
    history.append(result)
    history_path.write_text(json.dumps(history, indent=2), encoding="utf-8")
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")

    print("--- result ---")
    print(json.dumps({k: result.get(k) for k in (
        "ats", "live_apply", "registered", "registration_mode", "applied",
        "human_gates", "error", "final_url", "job", "steps", "screenshot",
    )}, indent=2))
    print(f"wrote {out}")
    return 0 if not result.get("error") else 1


if __name__ == "__main__":
    sys.exit(main())
