"""
Launch a dedicated Chrome with remote debugging for CDP scraping.

Usage:
  python launch_chrome.py
  # Log into Wellfound manually in that window.
  # Keep DevTools CLOSED.
  # Then run: python scrape_wellfound.py --mode cdp --pace cautious --limit 15
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

PROFILE = Path("chrome_cdp_profile").resolve()
PORT = 9222

# Prefer real Chrome channel; keep flags light so the window looks normal.


def find_chrome() -> str | None:
    candidates = [
        os.environ.get("CHROME_PATH"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        Path.home() / "AppData/Local/Google/Chrome/Application/chrome.exe",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return str(c)
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument(
        "--url",
        default="https://wellfound.com/startups",
        help="Page to open on launch",
    )
    args = parser.parse_args()

    chrome = find_chrome()
    if not chrome:
        print("Chrome not found. Set CHROME_PATH to chrome.exe")
        sys.exit(1)

    PROFILE.mkdir(parents=True, exist_ok=True)
    cmd = [
        chrome,
        f"--remote-debugging-port={args.port}",
        f"--user-data-dir={PROFILE}",
        "--no-first-run",
        "--no-default-browser-check",
        "--no-sandbox",
        "--disable-blink-features=AutomationControlled",
        "--disable-infobars",
        "--start-maximized",
        args.url,
    ]
    print("Starting Chrome for Wellfound CDP scraping...")
    print(f"  profile: {PROFILE}")
    print(f"  debug:  http://127.0.0.1:{args.port}")
    print()
    print("1. Log in / solve CAPTCHA in that Chrome window.")
    print("2. Do NOT open DevTools.")
    print("3. If blocked, wait ~1 day or switch network, then retry.")
    print("4. Preferred full-break mode (closes browser every 10 companies):")
    print("     python scrape_wellfound.py --mode profile --pace glacial --limit 20")
    print("   CDP alternative:")
    print("     python scrape_wellfound.py --mode cdp --pace glacial --limit 20")
    print()
    subprocess.Popen(cmd)
    time.sleep(1.5)
    print("Chrome launched.")


if __name__ == "__main__":
    main()
