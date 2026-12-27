"""SmartRecruiters one-shot apply; skip if captcha-walled."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from src.browser_utils import click_first, detect_human_gates, launch_browser, save_screenshot
from src.form_fill import apply_email, fill_dummy_non_identity, fill_identity


DEFAULT_URL = "https://jobs.smartrecruiters.com/M3USA/744000158548119-software-engineer-remote-"


def apply_smartrecruiters(settings: dict[str, Any], applicant: dict[str, Any], **_kwargs) -> dict[str, Any]:
    live = bool(settings.get("live_apply"))
    root = Path(settings["_root"])
    cv = root / (settings.get("cv_pdf") or "CV/Profile_SandeepJain.pdf")
    url = DEFAULT_URL
    email = apply_email(applicant)
    result: dict[str, Any] = {
        "ats": "smartrecruiters",
        "job": {"url": url, "title": "Software Engineer (Remote)", "job_id": "744000158548119"},
        "live_apply": live,
        "registered": False,
        "registration_mode": "guest_unknown",
        "applied": False,
        "human_gates": [],
        "active_captcha": [],
        "captcha_walled": False,
        "steps": [],
        "error": None,
        "screenshot": None,
        "final_url": None,
        "apply_email": email,
    }
    shot = root / "logs" / "smartrecruiters_m3usa.png"
    shot.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        browser = launch_browser(pw, settings)
        page = browser.new_page(viewport={"width": 1400, "height": 1100})
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=90000)
            page.wait_for_timeout(2500)
            result["steps"].append(f"goto {page.url}")
            click_first(page, ['button:has-text("Apply")', 'a:has-text("Apply")', 'button:has-text("I\'m interested")'])
            page.wait_for_timeout(2500)

            result["human_gates"] = detect_human_gates(page)
            result["active_captcha"] = _caps(page)
            if result["active_captcha"]:
                result["captcha_walled"] = True
                result["steps"].append(f"skip_captcha={result['active_captcha']}")
                save_screenshot(page, shot)
                result["screenshot"] = str(shot)
                result["final_url"] = page.url
                return result

            fill_identity(page, applicant)
            if cv.exists():
                try:
                    if page.locator('input[type="file"]').count():
                        page.locator('input[type="file"]').first.set_input_files(str(cv))
                except Exception:
                    pass
            fill_dummy_non_identity(page)
            fill_identity(page, applicant)
            result["registered"] = True
            result["registration_mode"] = "guest_form_identity"
            result["steps"].append(f"filled email={email}")

            if not live:
                save_screenshot(page, shot)
                result["screenshot"] = str(shot)
                result["final_url"] = page.url
                return result

            click_first(
                page,
                [
                    'button:has-text("Submit")',
                    'button:has-text("Send application")',
                    'button:has-text("Apply")',
                    'button[type="submit"]',
                ],
            )
            page.wait_for_timeout(5000)
            result["active_captcha"] = _caps(page)
            if _success(page):
                result["applied"] = True
                result["steps"].append("success")
            elif result["active_captcha"]:
                result["captcha_walled"] = True
                result["steps"].append("captcha_after_submit")
            else:
                result["steps"].append("outcome_uncertain")
            save_screenshot(page, shot)
            result["screenshot"] = str(shot)
            result["final_url"] = page.url
        except Exception as exc:  # noqa: BLE001
            result["error"] = f"{type(exc).__name__}: {exc}"
            try:
                save_screenshot(page, shot)
                result["screenshot"] = str(shot)
            except Exception:
                pass
        finally:
            browser.close()
    return result


def _caps(page) -> list[str]:
    out = []
    try:
        if page.locator("iframe[src*='recaptcha']").count():
            out.append("recaptcha")
        if page.locator("iframe[src*='hcaptcha']").count():
            out.append("hcaptcha")
        if page.locator("iframe[src*='turnstile'], iframe[src*='challenges.cloudflare']").count():
            out.append("turnstile")
    except Exception:
        pass
    return out


def _success(page) -> bool:
    for sel in [
        'text=/thank you/i',
        'text=/application (has been )?submitted/i',
        'text=/successfully submitted/i',
        'h1:has-text("Thank")',
    ]:
        try:
            loc = page.locator(sel).first
            if loc.count() and loc.is_visible():
                # still on apply form with submit => not success
                if page.locator('button:has-text("Submit"), button:has-text("Apply")').count():
                    try:
                        if page.locator('button:has-text("Submit")').first.is_visible():
                            continue
                    except Exception:
                        pass
                return True
        except Exception:
            continue
    return False
