#!/usr/bin/env python3
"""Try ATS types one-by-one until a no-captcha successful apply, or exhaust list.

Skips Greenhouse/Lever retries. Skips any result with captcha_walled=True.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.ats.bamboohr import apply_bamboohr
from src.ats.jobvite import apply_jobvite
from src.ats.smartrecruiters import apply_smartrecruiters
from src.ats.workday import apply_workday
from src.config_loader import load_applicant, load_email_credentials, load_settings, resolve_path


ORDER = ("workday", "smartrecruiters", "bamboohr", "jobvite")


def main() -> int:
    settings = load_settings()
    settings["live_apply"] = True
    applicant = load_applicant(settings)
    email_login, email_pw = load_email_credentials(settings)
    # Force configured mailbox email
    applicant["email"] = email_login
    print(f"apply_email={applicant['email']}")

    runners = {
        "workday": lambda: apply_workday(settings, applicant, email_login=email_login, email_app_password=email_pw),
        "smartrecruiters": lambda: apply_smartrecruiters(settings, applicant),
        "bamboohr": lambda: apply_bamboohr(settings, applicant),
        "jobvite": lambda: apply_jobvite(settings, applicant),
    }

    summary = []
    out_path = resolve_path(settings, "results_path")
    hist = out_path.with_name("apply_results_history.json")
    history = []
    if hist.exists():
        try:
            history = json.loads(hist.read_text(encoding="utf-8"))
        except Exception:
            history = []

    for name in ORDER:
        print(f"\n=== TRY {name} ===")
        result = runners[name]()
        result["finished_at"] = datetime.now(timezone.utc).isoformat()
        history.append(result)
        summary.append(
            {
                "ats": name,
                "applied": result.get("applied"),
                "registered": result.get("registered"),
                "captcha_walled": result.get("captcha_walled"),
                "active_captcha": result.get("active_captcha"),
                "apply_email": result.get("apply_email") or applicant.get("email"),
                "error": result.get("error"),
                "steps_tail": (result.get("steps") or [])[-6:],
                "url": (result.get("job") or {}).get("url") or result.get("final_url"),
            }
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        hist.write_text(json.dumps(history, indent=2), encoding="utf-8")
        print(json.dumps(summary[-1], indent=2))

        if result.get("applied") and not result.get("captcha_walled"):
            print(f"\nSUCCESS on {name} (no captcha wall)")
            (ROOT / "data" / "run_until_success_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
            return 0
        if result.get("captcha_walled"):
            print(f"SKIP {name}: captcha-walled")
            continue
        print(f"{name} did not confirm apply; continuing")

    print("\nnone without captcha success")
    (ROOT / "data" / "run_until_success_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
