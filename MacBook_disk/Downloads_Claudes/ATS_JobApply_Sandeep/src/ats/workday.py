"""Workday apply — usually needs candidate account; IMAP email verify if prompted."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from src.browser_utils import click_first, detect_human_gates, fill_first, launch_browser, save_screenshot
from src.discover import discover_workday
from src.email_inbox import fetch_verification_code, wait_for_link
from src.form_fill import (
    apply_email,
    fill_dummy_non_identity,
    fill_identity,
    fill_verification_code_only,
)


def apply_workday(
    settings: dict[str, Any],
    applicant: dict[str, Any],
    *,
    email_login: str = "",
    email_app_password: str = "",
    **_kwargs,
) -> dict[str, Any]:
    live = bool(settings.get("live_apply"))
    root = Path(settings["_root"])
    cv = root / (settings.get("cv_pdf") or "CV/Profile_SandeepJain.pdf")
    job = discover_workday()
    result: dict[str, Any] = {
        "ats": "workday",
        "job": job,
        "live_apply": live,
        "registered": False,
        "registration_mode": "account_unknown",
        "applied": False,
        "human_gates": [],
        "active_captcha": [],
        "captcha_walled": False,
        "steps": [],
        "error": None,
        "screenshot": None,
        "final_url": None,
    }
    shot = root / "logs" / f"workday_{job.get('job_id')}.png"
    shot.parent.mkdir(parents=True, exist_ok=True)

    apply_url = job["url"].rstrip("/")
    if "/apply/applyManually" not in apply_url:
        if apply_url.endswith("/apply"):
            apply_url = apply_url + "/applyManually"
        elif "/apply/" not in apply_url:
            apply_url = apply_url + "/apply/applyManually"

    with sync_playwright() as pw:
        browser = launch_browser(pw, settings)
        page = browser.new_page(viewport={"width": 1400, "height": 1100})
        try:
            result["steps"].append(f"goto {apply_url}")
            page.goto(apply_url, wait_until="domcontentloaded", timeout=90000)
            page.wait_for_timeout(3500)
            result["human_gates"] = detect_human_gates(page)
            result["active_captcha"] = _caps(page)
            result["steps"].append(f"gates={result['human_gates']} caps={result['active_captcha']}")

            clicked = click_first(
                page,
                [
                    'a:has-text("Apply Manually")',
                    'button:has-text("Apply Manually")',
                    'a:has-text("Autofill with Resume")',
                    'button:has-text("Autofill with Resume")',
                ],
            )
            result["steps"].append(f"apply_choice_clicked={clicked}")
            page.wait_for_timeout(3000)

            created = _maybe_create_account(page, applicant, email_login, email_app_password, result)
            if created:
                result["registered"] = True
                result["registration_mode"] = "workday_account"

            _fill_workday_form(page, applicant, cv, email_login)
            result["steps"].append("form_fill_attempted")
            result["steps"].append(f"apply_email={apply_email(applicant, email_login)}")
            if not result["registered"]:
                if page.locator('input[type="email"], input[data-automation-id*="email" i]').count():
                    result["registered"] = True
                    result["registration_mode"] = "guest_or_inline_identity"

            if result["active_captcha"] or _caps(page):
                result["active_captcha"] = sorted(set(result["active_captcha"] + _caps(page)))

            if not live:
                save_screenshot(page, shot)
                result["screenshot"] = str(shot)
                result["final_url"] = page.url
                return result

            submitted = click_first(
                page,
                [
                    'button:has-text("Submit")',
                    'button[data-automation-id="bottom-navigation-next-button"]',
                    'button:has-text("Next")',
                    'button:has-text("Create Account")',
                    'button[type="submit"]',
                ],
            )
            result["steps"].append(f"submit_or_next_clicked={submitted}")
            page.wait_for_timeout(5000)

            for i in range(6):
                _fill_workday_form(page, applicant, cv, email_login)
                if click_first(
                    page,
                    [
                        'button:has-text("Submit")',
                        'button[data-automation-id="bottom-navigation-next-button"]',
                        'button:has-text("Next")',
                        'button:has-text("Save and Continue")',
                    ],
                ):
                    result["steps"].append(f"step_next_{i}")
                    page.wait_for_timeout(2500)
                else:
                    break

            body = page.content().lower()
            result["active_captcha"] = sorted(set(result["active_captcha"] + _caps(page)))
            success = _success(page)
            result["applied"] = success
            if success:
                result["steps"].append("success")
            elif result["active_captcha"]:
                result["captcha_walled"] = True
                result["steps"].append("captcha_walled_no_success")
            elif any(x in body for x in ("sign in", "create account", "verify your email")):
                result["human_gates"] = sorted(set(result["human_gates"] + ["account_wall"]))
                result["steps"].append("account_or_verify_blocking")
            else:
                result["steps"].append("outcome_uncertain")

            save_screenshot(page, shot)
            result["screenshot"] = str(shot)
            result["final_url"] = page.url
            result["page_title"] = page.title()
        except Exception as exc:  # noqa: BLE001
            result["error"] = f"{type(exc).__name__}: {exc}"
            try:
                save_screenshot(page, shot)
                result["screenshot"] = str(shot)
                result["final_url"] = page.url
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
        'text=/thank you for (your )?(interest|application)/i',
        'text=/application (has been )?submitted/i',
        'h2:has-text("Thank")',
        'h1:has-text("Thank")',
        '[data-automation-id="applyFlowSubmittedPage"]',
    ]:
        try:
            loc = page.locator(sel).first
            if loc.count() and loc.is_visible():
                return True
        except Exception:
            continue
    return False


def _maybe_create_account(page, applicant, email_login, email_app_password, result) -> bool:
    click_first(
        page,
        [
            'button:has-text("Create Account")',
            'a:has-text("Create Account")',
            'a:has-text("Create an account")',
            'button:has-text("New User")',
        ],
    )
    page.wait_for_timeout(1500)

    email = apply_email(applicant, email_login)
    password = "AtsTest-" + re.sub(r"\W+", "", (applicant.get("last_name") or "User")) + "123!"

    id_filled = fill_identity(page, applicant, email_login)
    filled_pw = fill_first(
        page,
        [
            'input[type="password"]',
            'input[data-automation-id="password"]',
            'input[name*="password" i]',
        ],
        password,
    )
    try:
        pws = page.locator('input[type="password"]')
        if pws.count() >= 2:
            pws.nth(1).fill(password)
    except Exception:
        pass

    try:
        page.locator('[data-automation-id="createAccountCheckbox"]').check(force=True)
    except Exception:
        pass

    if not (id_filled.get("email") or filled_pw):
        return False

    result["steps"].append(f"account_fields_filled email={email}")
    fill_identity(page, applicant, email_login)
    # Verify visible email value before submit
    try:
        shown = page.locator('[data-automation-id="email"]').input_value()
        result["steps"].append(f"email_field_value={shown}")
        if "@" not in (shown or ""):
            page.locator('[data-automation-id="email"]').fill(email)
            result["steps"].append("email_field_corrected")
    except Exception:
        pass

    click_first(
        page,
        [
            'button:has-text("Create Account")',
            'button:has-text("Sign Up")',
            'button[type="submit"]',
            'button:has-text("Submit")',
        ],
    )
    page.wait_for_timeout(4000)

    body = page.content().lower()
    if "verify" in body or "verification" in body or "code" in body:
        result["steps"].append("verify_prompt")
        if email_login and email_app_password:
            code = fetch_verification_code(
                email_login,
                email_app_password,
                from_contains=("workday", "myworkday", "noreply", "hpe", "account"),
                timeout_sec=45,
            )
            if code:
                ok = fill_verification_code_only(page, code)
                result["steps"].append(f"verify_code_filled={ok}")
                fill_identity(page, applicant, email_login)
                click_first(page, ['button:has-text("Verify")', 'button:has-text("Submit")', 'button[type="submit"]'])
                page.wait_for_timeout(3000)
            else:
                link = wait_for_link(
                    email_login,
                    email_app_password,
                    from_contains=("workday", "myworkday", "noreply"),
                    link_regex=r"https?://[^\s\"']+workday[^\s\"']+",
                    timeout_sec=30,
                )
                if link:
                    page.goto(link, wait_until="domcontentloaded", timeout=60000)
                    result["steps"].append("verify_link_opened")
                    page.wait_for_timeout(3000)
                else:
                    result["steps"].append("verify_not_received")
                    result["human_gates"] = sorted(set(result.get("human_gates", []) + ["email_verify"]))
    return True


def _fill_workday_form(page, applicant, cv: Path, email_login: str = "") -> None:
    fill_identity(page, applicant, email_login)
    if cv.exists():
        try:
            if page.locator('input[type="file"]').count():
                page.locator('input[type="file"]').first.set_input_files(str(cv))
            else:
                with page.expect_file_chooser(timeout=2500) as fc:
                    click_first(
                        page,
                        ['button:has-text("Select Files")', 'button:has-text("Upload")', 'label:has-text("Upload")'],
                    )
                fc.value.set_files(str(cv))
        except Exception:
            pass
    fill_dummy_non_identity(page, "N/A")
    fill_identity(page, applicant, email_login)
