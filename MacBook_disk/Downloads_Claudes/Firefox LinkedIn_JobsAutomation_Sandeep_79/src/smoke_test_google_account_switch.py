#!/usr/bin/env python3
"""Slow Google One-Tap account switch smoke (no Easy Apply).

Account swaps are NEVER done inside one browser session.
Every swap is: close Firefox completely → open a new Firefox → pick account.

Sequence:
  1) Open → pick SANDEEP JAIN 200019 (sandeepjain200019) → stay briefly
  2) Close browser
  3) Open → pick Jain Sandeep 729 (jainsandeep729) → stay briefly
  4) Close browser
  5) Open → pick SANDEEP JAIN 200019 again

Google One-Tap iframes:
  - "Sign in with Google Button"  → Continue-as pill
  - "Sign in with Google Dialog"  → account list (both Gmails)

No passwords are typed — only on-screen Google account clicks.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.common.action_chains import ActionChains  # noqa: E402

from firefox_session import (  # noqa: E402
    _is_linkedin_login_wall,
    _linkedin_has_session_cookie,
    close_automation_firefox,
    load_account,
    start_firefox,
)

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_ACCOUNT = os.path.join(PROJECT_DIR, "config", "account_firefox.json")
DEFAULT_GOOGLE_PROFILE = os.path.expanduser(
    "~/Library/Application Support/Firefox/Profiles/1uqjppwr.default-release"
)
LINKEDIN_HOME = "https://www.linkedin.com/"
LINKEDIN_LOGOUT = "https://www.linkedin.com/m/logout/"

ACCOUNT_A = {
    "label": "SANDEEP_JAIN_200019",
    "email": "sandeepjain200019@gmail.com",
    "email_frag": "sandeepjain200019",
}
ACCOUNT_B = {
    "label": "Jain_Sandeep_729",
    "email": "jainsandeep729@gmail.com",
    "email_frag": "jainsandeep729",
}

_STEP = {"pause": 3.0}


def _pause(msg: str, seconds: float | None = None) -> None:
    wait = _STEP["pause"] if seconds is None else seconds
    print(f"  … {msg} (wait {wait:.1f}s)", flush=True)
    time.sleep(wait)


def _url(driver) -> str:
    try:
        return driver.current_url or ""
    except Exception:
        return ""


def _signed_in(driver) -> bool:
    current = _url(driver)
    if _is_linkedin_login_wall(current):
        return False
    try:
        return _linkedin_has_session_cookie(driver) and "linkedin.com" in current.lower()
    except Exception:
        return False


def _switch_to_default(driver) -> None:
    try:
        driver.switch_to.default_content()
    except Exception:
        pass


def _click(driver, el) -> None:
    try:
        el.click()
        return
    except Exception:
        pass
    try:
        ActionChains(driver).move_to_element(el).pause(0.3).click().perform()
        return
    except Exception:
        pass
    driver.execute_script("arguments[0].click();", el)


def _iframe_by_title(driver, title_substr: str):
    _switch_to_default(driver)
    for frame in driver.find_elements(By.CSS_SELECTOR, "iframe"):
        try:
            title = frame.get_attribute("title") or ""
            if title_substr.lower() in title.lower():
                return frame
        except Exception:
            continue
    return None


def _enter_iframe(driver, title_substr: str) -> bool:
    frame = _iframe_by_title(driver, title_substr)
    if frame is None:
        return False
    _switch_to_default(driver)
    driver.switch_to.frame(frame)
    return True


def _dump_one_tap_debug(driver) -> None:
    _switch_to_default(driver)
    frames = driver.find_elements(By.CSS_SELECTOR, "iframe")
    print(f"  One-Tap debug: {len(frames)} iframe(s)", flush=True)
    for idx, frame in enumerate(frames):
        try:
            title = frame.get_attribute("title") or ""
            _switch_to_default(driver)
            driver.switch_to.frame(frame)
            text = (driver.find_element(By.TAG_NAME, "body").text or "").strip()
            text = text.replace("\n", " | ")
            if text or "Google" in title:
                print(f"    [{idx}] title={title!r} text={text[:220]!r}", flush=True)
        except Exception as exc:
            print(f"    [{idx}] err={exc}", flush=True)
    _switch_to_default(driver)


def _clear_linkedin_cookies(driver) -> None:
    """Drop LinkedIn cookies so the next open shows the login / One-Tap screen."""
    _switch_to_default(driver)
    try:
        driver.get(LINKEDIN_HOME)
    except Exception:
        pass
    time.sleep(1.0)
    try:
        driver.delete_cookie("li_at")
    except Exception:
        pass
    try:
        driver.delete_all_cookies()
    except Exception:
        pass
    # Also hit logout URL while cookies are cleared / session dying.
    try:
        driver.get(LINKEDIN_LOGOUT)
    except Exception:
        pass
    time.sleep(2.0)


def _open_account_dialog(driver) -> bool:
    """Make sure the Google Dialog iframe lists accounts (click caret if needed)."""
    if _enter_iframe(driver, "Sign in with Google Dialog"):
        try:
            text = driver.find_element(By.TAG_NAME, "body").text or ""
            if "@gmail.com" in text.lower():
                print("  Google Dialog already shows account list.", flush=True)
                _switch_to_default(driver)
                return True
        except Exception:
            pass
    _switch_to_default(driver)

    if not _enter_iframe(driver, "Sign in with Google Button"):
        print("  WARN: Google Button iframe not found.", flush=True)
        _switch_to_default(driver)
        return False

    print("  Opening account Dialog via Google Button caret…", flush=True)
    clicked = False
    for css in (
        "[aria-haspopup='listbox']",
        "[aria-haspopup='menu']",
        "div[role='button']",
        "button",
    ):
        for el in driver.find_elements(By.CSS_SELECTOR, css):
            try:
                if not el.is_displayed():
                    continue
                size = el.size or {}
                w = int(size.get("width") or 0)
                if w > 80:
                    ActionChains(driver).move_to_element_with_offset(
                        el, max(w // 2 - 14, 8), 0
                    ).pause(0.25).click().perform()
                else:
                    _click(driver, el)
                clicked = True
                break
            except Exception:
                continue
        if clicked:
            break
    if not clicked:
        for el in driver.find_elements(By.XPATH, "//*[contains(., 'Continue as')]"):
            try:
                if not el.is_displayed():
                    continue
                size = el.size or {}
                w = int(size.get("width") or 0)
                ActionChains(driver).move_to_element_with_offset(
                    el, max(w // 2 - 12, 8), 0
                ).pause(0.25).click().perform()
                clicked = True
                break
            except Exception:
                continue
    _switch_to_default(driver)
    _pause("after caret click", 2.5)
    return _iframe_by_title(driver, "Sign in with Google Dialog") is not None


def _select_account_in_dialog(driver, account: dict) -> bool:
    """Click one account row inside the Google Dialog iframe."""
    frag = account["email_frag"]
    email = account["email"]
    if not _enter_iframe(driver, "Sign in with Google Dialog"):
        print("  WARN: Google Dialog iframe missing.", flush=True)
        return False

    _pause(f"selecting {email} in Dialog")
    xpaths = [
        f"//*[@role='link' and contains(., '{frag}')]",
        f"//*[@role='button' and contains(., '{frag}')]",
        f"//*[@role='option' and contains(., '{frag}')]",
        f"//*[@role='listitem' and contains(., '{frag}')]",
        f"//li[contains(., '{frag}')]",
        f"//*[@data-email and contains(@data-email, '{frag}')]",
        f"//*[contains(., '{email}')]",
    ]
    candidates = []
    for xp in xpaths:
        for el in driver.find_elements(By.XPATH, xp):
            try:
                if not el.is_displayed():
                    continue
                txt = (el.text or "").strip()
                if txt.lower().count("@gmail.com") > 1:
                    continue
                data = (el.get_attribute("data-email") or "").lower()
                if frag not in txt.lower() and frag not in data:
                    continue
                candidates.append((len(txt), el, txt))
            except Exception:
                continue
    candidates.sort(key=lambda t: t[0])
    for _n, el, txt in candidates:
        try:
            print(f"  Clicking Dialog row text={txt[:100]!r}", flush=True)
            _click(driver, el)
            _switch_to_default(driver)
            return True
        except Exception as exc:
            print(f"  row click failed: {exc}", flush=True)

    # Fallback only if Button iframe already shows THIS account.
    _switch_to_default(driver)
    if _enter_iframe(driver, "Sign in with Google Button"):
        body = ""
        try:
            body = driver.find_element(By.TAG_NAME, "body").text or ""
        except Exception:
            pass
        if frag in body.lower():
            for el in driver.find_elements(By.XPATH, "//*[contains(., 'Continue as')]"):
                try:
                    if el.is_displayed():
                        print("  Fallback: Continue-as pill (shown account matches).", flush=True)
                        _click(driver, el)
                        _switch_to_default(driver)
                        return True
                except Exception:
                    continue
    _switch_to_default(driver)
    return False


def _wait_signed_in(driver, timeout: float = 90) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _signed_in(driver):
            print(f"  Signed in. URL={_url(driver)}", flush=True)
            return True
        time.sleep(1.2)
    return False


def _open_browser(account, url=LINKEDIN_HOME):
    print(f"\n>>> OPEN Firefox → {url}", flush=True)
    driver = start_firefox(account, url, wait_for_login=False)
    _pause("browser attached", 5.0)
    try:
        driver.get(url)
    except Exception:
        pass
    _pause("linkedin.com loaded", 5.0)
    return driver


def _close_browser(account, driver):
    """Hard-close this Firefox profile. Next account pick requires a new open."""
    print("\n>>> CLOSE Firefox (swap only after a fresh open)", flush=True)
    if driver is not None:
        try:
            if _signed_in(driver):
                print("  Clearing LinkedIn session cookies before close…", flush=True)
                _clear_linkedin_cookies(driver)
        except Exception as exc:
            print(f"  WARN: cookie clear failed: {exc}", flush=True)
    close_automation_firefox(account, driver)
    _pause("browser fully closed", 4.0)
    return None


def _login_as_fresh_browser(account_cfg, target: dict):
    """Open a NEW browser, pick target on One-Tap, wait for LinkedIn session."""
    print(f"\n=== Fresh browser login as {target['label']} <{target['email']}> ===", flush=True)
    driver = _open_browser(account_cfg)

    # If a leftover LinkedIn session survived, clear + CLOSE + OPEN again.
    # Never pick another account inside that same leftover session.
    if _signed_in(driver):
        print("  Leftover LinkedIn session after open — close and reopen clean.", flush=True)
        driver = _close_browser(account_cfg, driver)
        driver = _open_browser(account_cfg)
        if _signed_in(driver):
            print("  Still signed in — clear cookies, close, reopen once more.", flush=True)
            _clear_linkedin_cookies(driver)
            driver = _close_browser(account_cfg, driver)
            driver = _open_browser(account_cfg)

    if _signed_in(driver):
        raise RuntimeError(
            "LinkedIn still signed in after close/reopen — cannot show One-Tap chooser."
        )

    _dump_one_tap_debug(driver)
    _open_account_dialog(driver)
    _pause("Dialog ready")
    _dump_one_tap_debug(driver)

    if not _select_account_in_dialog(driver, target):
        raise RuntimeError(f"Could not select Google account {target['email']}")

    _pause("waiting for LinkedIn session", 3.0)
    if not _wait_signed_in(driver, timeout=100):
        raise RuntimeError(f"Did not get a LinkedIn session for {target['email']}")
    print(f"PASS step: logged in as {target['label']}", flush=True)
    return driver


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Close/open Google One-Tap LinkedIn account switch smoke (no Easy Apply)."
    )
    parser.add_argument(
        "--account",
        default=os.environ.get("LINKEDIN_ACCOUNT_JSON") or DEFAULT_ACCOUNT,
    )
    parser.add_argument(
        "--profile",
        default=os.environ.get("FIREFOX_GOOGLE_PROFILE") or DEFAULT_GOOGLE_PROFILE,
        help="Firefox profile that already has both Google accounts",
    )
    parser.add_argument("--marionette-port", type=int, default=2830)
    parser.add_argument("--keep-open", action="store_true")
    parser.add_argument("--pause", type=float, default=3.0)
    args = parser.parse_args()
    _STEP["pause"] = max(0.5, float(args.pause))

    account_path = os.path.abspath(args.account)
    os.environ["LINKEDIN_ACCOUNT_JSON"] = account_path
    account = load_account(account_path)

    profile = os.path.abspath(os.path.expanduser(args.profile))
    if not os.path.isdir(profile):
        print(f"FAIL: Firefox profile not found: {profile}", flush=True)
        return 1
    account["firefox_user_data_dir"] = profile
    account["marionette_port"] = int(args.marionette_port)
    account["email"] = ACCOUNT_A["email"]

    print("=== Google One-Tap smoke: CLOSE/OPEN between every account (NO Easy Apply) ===")
    print(f"Firefox profile: {profile}")
    print(f"Marionette port: {account['marionette_port']}")
    print(f"Account A: {ACCOUNT_A['email']}")
    print(f"Account B: {ACCOUNT_B['email']}")
    print("Sequence: open→A → CLOSE → open→B → CLOSE → open→A")

    driver = None
    try:
        # 1) A
        driver = _login_as_fresh_browser(account, ACCOUNT_A)
        _pause("briefly stay on A", 4.0)

        # 2) CLOSE then B (no in-session switch)
        driver = _close_browser(account, driver)
        driver = _login_as_fresh_browser(account, ACCOUNT_B)
        _pause("briefly stay on B", 4.0)

        # 3) CLOSE then A again
        driver = _close_browser(account, driver)
        driver = _login_as_fresh_browser(account, ACCOUNT_A)

        print("\nPASS: A → CLOSE/OPEN → B → CLOSE/OPEN → A completed.", flush=True)
        return 0
    except Exception as exc:
        print(f"\nFAIL: {exc}", flush=True)
        return 1
    finally:
        if args.keep_open:
            print("Leaving Firefox open (--keep-open).")
        else:
            try:
                if driver is not None:
                    close_automation_firefox(account, driver)
            except Exception as close_exc:
                print(f"WARN: close failed: {close_exc}")


if __name__ == "__main__":
    sys.exit(main())
