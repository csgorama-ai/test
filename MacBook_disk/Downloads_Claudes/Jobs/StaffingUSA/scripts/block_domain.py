"""
Block a domain or email address in StaffingUSA database.
Usage:
    python scripts/block_domain.py example.com "Reason"
    python scripts/block_domain.py spam@domain.com "Unwanted contact"
"""

from __future__ import annotations

import sys
from pathlib import Path

# Add project root to sys.path
sys.path.append(str(Path(__file__).resolve().parent.parent))

from staffing.staffing_db import StaffingDB


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python scripts/block_domain.py <domain_or_email> [reason]")
        return 1

    target = sys.argv[1].strip()
    reason = sys.argv[2].strip() if len(sys.argv) > 2 else "User requested block"

    db = StaffingDB()
    try:
        ok = db.add_to_ignore_list(target, reason=reason)
        if ok:
            print(f"[OK] Blocked: '{target}' (Reason: {reason})")
        else:
            print(f"[!] Target '{target}' is already in block list.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
