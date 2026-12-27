"""Playwright helpers shared by ATS apply flows."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, Page, Playwright, sync_playwright


def launch_browser(pw: Playwright, settings: dict[str, Any]) -> Browser:
    headed = bool(settings.get("headed", True))
    channel = settings.get("browser_channel") or "chrome"
    return pw.chromium.launch(
        headless=not headed,
        channel=channel,
        args=["--disable-blink-features=AutomationControlled"],
    )


def detect_human_gates(page: Page) -> list[str]:
    gates: list[str] = []
    content = ""
    try:
        content = page.content().lower()
    except Exception:
        pass
    checks = {
        "recaptcha": ["g-recaptcha", "recaptcha", "google.com/recaptcha"],
        "hcaptcha": ["h-captcha", "hcaptcha.com"],
        "turnstile": ["cf-turnstile", "challenges.cloudflare.com", "turnstile"],
        "phone_verify": ["verify your phone", "sms code", "text message with a code"],
        "email_verify": ["verification code", "verify your email", "enter the code"],
        "account_wall": ["create an account", "create account", "sign in to continue"],
    }
    for name, needles in checks.items():
        if any(n in content for n in needles):
            gates.append(name)
    # visible captcha frames
    for sel in ("iframe[src*='recaptcha']", "iframe[src*='hcaptcha']", "iframe[src*='turnstile']"):
        try:
            if page.locator(sel).count() > 0 and name_from_sel(sel) not in gates:
                gates.append(name_from_sel(sel))
        except Exception:
            continue
    return sorted(set(gates))


def name_from_sel(sel: str) -> str:
    if "recaptcha" in sel:
        return "recaptcha"
    if "hcaptcha" in sel:
        return "hcaptcha"
    if "turnstile" in sel:
        return "turnstile"
    return "captcha"


def fill_first(page: Page, selectors: list[str], value: str) -> bool:
    for sel in selectors:
        loc = page.locator(sel).first
        try:
            if loc.count() == 0:
                continue
            if not loc.is_visible(timeout=1500):
                continue
            loc.fill(value, timeout=5000)
            return True
        except Exception:
            continue
    return False


def click_first(page: Page, selectors: list[str]) -> bool:
    for sel in selectors:
        loc = page.locator(sel).first
        try:
            if loc.count() == 0:
                continue
            if not loc.is_visible(timeout=1500):
                continue
            loc.click(timeout=5000)
            return True
        except Exception:
            continue
    return False


def upload_first(page: Page, selectors: list[str], path: Path) -> bool:
    if not path.exists():
        return False
    for sel in selectors:
        loc = page.locator(sel).first
        try:
            if loc.count() == 0:
                continue
            loc.set_input_files(str(path), timeout=10000)
            return True
        except Exception:
            continue
    return False


def save_screenshot(page: Page, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        page.screenshot(path=str(path), full_page=True)
    except Exception:
        pass
