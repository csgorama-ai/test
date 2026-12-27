#!/usr/bin/env python3
"""Smoke-test a Firefox LinkedIn profile (no Easy Apply).

Opens the account's dedicated profile, confirms a signed-in LinkedIn session,
clicks one visible on-page link, and reports PASS/FAIL.

Usage:
  python3 src/smoke_test_firefox_profile.py
  python3 src/smoke_test_firefox_profile.py --account config/account_firefox_b.json
  LINKEDIN_ACCOUNT_JSON=config/account_firefox_b.json python3 src/smoke_test_firefox_profile.py

Sign in once manually in the opened Firefox window if the profile has no session yet.
Automation never stores or types a LinkedIn password.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from firefox_session import (  # noqa: E402
    _is_linkedin_login_wall,
    _linkedin_has_session_cookie,
    close_automation_firefox,
    load_account,
    start_firefox,
)

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_ACCOUNT = os.path.join(PROJECT_DIR, "config", "account_firefox_b.json")
SMOKE_URL = "https://www.linkedin.com/feed/"


def _click_one_visible_link(driver) -> str:
    """Click the first usable LinkedIn <a href> on the page. Returns destination URL."""
    href = driver.execute_script(
        """
        const links = Array.from(document.querySelectorAll('a[href]'));
        for (const a of links) {
          const href = (a.getAttribute('href') || '').trim();
          if (!href || href.startsWith('#') || href.startsWith('javascript:')) continue;
          const abs = a.href || href;
          if (!/linkedin\\.com/i.test(abs)) continue;
          const r = a.getBoundingClientRect();
          if (r.width < 8 || r.height < 8) continue;
          if (r.bottom < 0 || r.top > (window.innerHeight || 800)) continue;
          a.click();
          return abs;
        }
        return '';
        """
    )
    return (href or "").strip()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Smoke-test Firefox LinkedIn profile (no Easy Apply)."
    )
    parser.add_argument(
        "--account",
        default=os.environ.get("LINKEDIN_ACCOUNT_JSON") or DEFAULT_ACCOUNT,
        help="Path to account JSON (default: config/account_firefox_b.json)",
    )
    parser.add_argument(
        "--url",
        default=SMOKE_URL,
        help=f"Start URL (default: {SMOKE_URL})",
    )
    parser.add_argument(
        "--keep-open",
        action="store_true",
        help="Leave Firefox open after the smoke test",
    )
    args = parser.parse_args()

    account_path = os.path.abspath(args.account)
    if not os.path.isfile(account_path):
        print(f"FAIL: account config not found: {account_path}")
        return 1

    os.environ["LINKEDIN_ACCOUNT_JSON"] = account_path
    account = load_account(account_path)
    email = account.get("email") or "?"
    profile = account.get("firefox_user_data_dir") or "?"
    print("=== Firefox profile smoke test (NO Easy Apply) ===")
    print(f"Account JSON: {account_path}")
    print(f"Email:        {email}")
    print(f"Profile:      {profile}")
    print(f"Start URL:    {args.url}")

    if "REPLACE_WITH" in str(email):
        print(
            "WARN: edit config/account_firefox_b.json and set the second account email "
            "before relying on this profile."
        )

    driver = None
    try:
        driver = start_firefox(account, args.url)
        time.sleep(2)
        current = ""
        try:
            current = driver.current_url or ""
        except Exception:
            current = ""
        print(f"After attach URL: {current}")

        if _is_linkedin_login_wall(current) or not _linkedin_has_session_cookie(driver):
            print("FAIL: LinkedIn session not ready (login wall or missing li_at cookie).")
            print(
                f"Sign in as {email} in the Firefox window for this profile, "
                "then re-run this smoke test."
            )
            return 1

        before = current
        clicked = _click_one_visible_link(driver)
        if not clicked:
            # Fallback: open a known LinkedIn path so we still prove navigation works.
            print("No clickable on-page LinkedIn link found — navigating to /jobs/ ...")
            driver.get("https://www.linkedin.com/jobs/")
            time.sleep(3)
            after = driver.current_url or ""
            if "linkedin.com" in after.lower() and not _is_linkedin_login_wall(after):
                print(f"PASS: session OK; navigated {before} → {after}")
                return 0
            print(f"FAIL: navigation did not land on LinkedIn jobs. URL={after}")
            return 1

        time.sleep(3)
        after = ""
        try:
            after = driver.current_url or ""
        except Exception:
            after = ""
        print(f"Clicked link: {clicked}")
        print(f"Landed URL:   {after}")
        if "linkedin.com" in after.lower() and not _is_linkedin_login_wall(after):
            print(f"PASS: profile {email} works (session + link click).")
            return 0
        print("FAIL: after click, page does not look like a signed-in LinkedIn URL.")
        return 1
    except Exception as exc:
        print(f"FAIL: {exc}")
        return 1
    finally:
        if args.keep_open:
            print("Leaving Firefox open (--keep-open).")
        else:
            try:
                close_automation_firefox(account, driver)
            except Exception as close_exc:
                print(f"WARN: close failed: {close_exc}")


if __name__ == "__main__":
    sys.exit(main())
