"""Greenhouse guest apply — no account; fill anything; submit for feasibility."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, sync_playwright

from src.browser_utils import click_first, detect_human_gates, fill_first, launch_browser, save_screenshot
from src.discover import discover_greenhouse
from src.email_inbox import fetch_verification_code


def apply_greenhouse(
    settings: dict[str, Any],
    applicant: dict[str, Any],
    *,
    email_login: str,
    email_app_password: str,
    job: dict[str, Any] | None = None,
) -> dict[str, Any]:
    live = bool(settings.get("live_apply"))
    root = Path(settings["_root"])
    cv = root / (settings.get("cv_pdf") or "CV/Profile_SandeepJain.pdf")
    if not cv.exists():
        alt = root / (settings.get("cv_docx") or "CV/Profile_Sandeep.docx")
        cv = alt if alt.exists() else cv

    job = job or discover_greenhouse()
    result: dict[str, Any] = {
        "ats": "greenhouse",
        "job": job,
        "live_apply": live,
        "registered": False,
        "registration_mode": "guest_no_account",
        "applied": False,
        "human_gates": [],
        "steps": [],
        "error": None,
        "final_url": None,
        "screenshot": None,
        "validation_errors": [],
    }

    logs_dir = root / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    shot = logs_dir / f"greenhouse_{job.get('job_id')}.png"

    with sync_playwright() as pw:
        browser = launch_browser(pw, settings)
        context = browser.new_context(
            viewport={"width": 1400, "height": 1100},
            accept_downloads=True,
        )
        page = context.new_page()
        try:
            url = job["url"]
            result["steps"].append(f"goto {url}")
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)

            clicked_apply = click_first(
                page,
                [
                    'button[aria-label="Apply"]',
                    'button:has-text("Apply")',
                    'a:has-text("Apply")',
                    "#apply_button",
                ],
            )
            result["steps"].append(f"click_apply={clicked_apply}")
            page.wait_for_timeout(2500)

            # Prefer application section on page / embed frame
            target = _find_app_frame(page) or page
            _scroll_to_application(page)

            gates = detect_human_gates(page)
            result["human_gates"] = gates
            result["steps"].append(f"gates_initial={gates}")

            filled = _fill_guest_form(page, target, applicant, cv)
            result["steps"].append(f"filled={filled}")
            result["registered"] = bool(filled.get("email") and filled.get("first_name"))
            if result["registered"]:
                result["registration_mode"] = "guest_form_identity"

            # Second pass for late-rendered required questions
            _fill_anything(target)
            page.wait_for_timeout(1000)
            _fill_anything(page)

            if _needs_email_code(target) or _needs_email_code(page):
                result["steps"].append("email_verification_prompt_detected")
                code = fetch_verification_code(
                    email_login,
                    email_app_password,
                    from_contains=("greenhouse", "noreply", "job", "gitlab"),
                    timeout_sec=90,
                )
                if code:
                    for t in (target, page):
                        fill_first(
                            t,
                            [
                                'input[name*="verif" i]',
                                'input[id*="verif" i]',
                                'input[placeholder*="code" i]',
                                'input[autocomplete="one-time-code"]',
                            ],
                            code,
                        )
                    result["steps"].append("email_code_filled")
                else:
                    result["steps"].append("email_code_not_received")
                    result["human_gates"] = sorted(set(result["human_gates"] + ["email_verify"]))

            errs = _visible_validation_errors(page)
            result["validation_errors"] = errs[:20]
            result["steps"].append(f"pre_submit_errors={errs[:10]}")

            if not live:
                result["steps"].append("live_apply=false; not submitting")
                save_screenshot(page, shot)
                result["screenshot"] = str(shot)
                result["final_url"] = page.url
                return result

            submitted = click_first(
                page,
                [
                    'button:has-text("Submit Application")',
                    'button:has-text("Submit application")',
                    'input[type="submit"][value*="Submit" i]',
                    'button[type="submit"]',
                    "#submit_app",
                ],
            )
            if not submitted:
                submitted = click_first(
                    target,
                    [
                        'button:has-text("Submit Application")',
                        'button[type="submit"]',
                        'input[type="submit"]',
                    ],
                )
            result["steps"].append(f"submit_clicked={submitted}")
            page.wait_for_timeout(5000)

            # If validation still showing, one more fill+submit attempt
            errs2 = _visible_validation_errors(page)
            if errs2:
                result["steps"].append(f"post_submit_errors={errs2[:10]}")
                _fill_anything(page)
                _attach_resume(page, target, cv)
                click_first(
                    page,
                    [
                        'button:has-text("Submit Application")',
                        'button[type="submit"]',
                        "#submit_app",
                    ],
                )
                page.wait_for_timeout(5000)

            if _needs_email_code(page) or "verification" in page.content().lower():
                result["steps"].append("post_submit_verification_check")
                code = fetch_verification_code(
                    email_login,
                    email_app_password,
                    from_contains=("greenhouse", "gitlab", "noreply"),
                    timeout_sec=120,
                )
                if code:
                    fill_first(
                        page,
                        [
                            'input[name*="verif" i]',
                            'input[placeholder*="code" i]',
                            'input[autocomplete="one-time-code"]',
                        ],
                        code,
                    )
                    click_first(page, ['button:has-text("Verify")', 'button[type="submit"]', 'button:has-text("Submit")'])
                    result["steps"].append("post_submit_code_used")
                    page.wait_for_timeout(3000)

            body = page.content().lower()
            success_hints = [
                "thank you for applying",
                "thanks for applying",
                "application submitted",
                "we have received your application",
                "application has been submitted",
                "successfully submitted",
            ]
            if any(h in body for h in success_hints):
                result["applied"] = True
                result["steps"].append("success_text_found")
            else:
                final_errs = _visible_validation_errors(page)
                result["validation_errors"] = final_errs[:20]
                # Active captcha challenge UI (not just script tags)
                active_captcha = _active_captcha_challenge(page)
                if active_captcha:
                    result["human_gates"] = sorted(set(result["human_gates"] + active_captcha))
                    result["steps"].append(f"active_captcha={active_captcha}")
                elif final_errs:
                    result["steps"].append("validation_still_blocking")
                else:
                    result["steps"].append("outcome_uncertain_no_thank_you")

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
            context.close()
            browser.close()

    return result


def _find_app_frame(page: Page):
    # Common company-site embed
    try:
        loc = page.locator("#grnhse_iframe, iframe[src*='greenhouse.io']").first
        if loc.count():
            handle = loc.element_handle()
            if handle:
                fr = handle.content_frame()
                if fr:
                    return fr
    except Exception:
        pass
    for frame in page.frames:
        try:
            url = frame.url or ""
            if any(x in url for x in ("job_app", "greenhouse.io/embed", "grnhse", "boards.greenhouse.io")):
                return frame
            if frame.locator('input[name="first_name"], input#first_name, input[name="email"]').count() > 0:
                return frame
        except Exception:
            continue
    return None


def _scroll_to_application(page: Page) -> None:
    for sel in ("text=Apply for this job", "#apply_form", "form", "text=Submit Application"):
        try:
            loc = page.locator(sel).first
            if loc.count():
                loc.scroll_into_view_if_needed(timeout=2000)
                return
        except Exception:
            continue


def _needs_email_code(target) -> bool:
    try:
        text = target.content().lower() if hasattr(target, "content") else ""
    except Exception:
        text = ""
    if "verification code" in text or "verify your email" in text or "confirm you are not a robot" in text:
        # "confirm you are not a robot" can be email-code style on Greenhouse
        if "verification code" in text or "verify your email" in text:
            return True
    try:
        return target.locator('input[placeholder*="code" i], input[name*="verif" i]').count() > 0
    except Exception:
        return False


def _visible_validation_errors(page: Page) -> list[str]:
    out: list[str] = []
    selectors = [
        "text=/is required/i",
        ".field-error",
        ".error",
        "[class*='error']",
        "text=/Resume\\/CV is required/i",
    ]
    for sel in selectors:
        try:
            locs = page.locator(sel)
            n = min(locs.count(), 15)
            for i in range(n):
                try:
                    if not locs.nth(i).is_visible():
                        continue
                    t = (locs.nth(i).inner_text() or "").strip()
                    if t and len(t) < 120 and t not in out:
                        out.append(t)
                except Exception:
                    continue
        except Exception:
            continue
    return out


def _active_captcha_challenge(page: Page) -> list[str]:
    active = []
    try:
        if page.locator("iframe[src*='recaptcha']").count() and page.locator(".g-recaptcha, iframe[title*='reCAPTCHA' i]").count():
            # Only flag if a checkbox/challenge looks interactive and visible
            frames = [f for f in page.frames if "recaptcha" in (f.url or "")]
            for fr in frames:
                try:
                    if fr.locator("#recaptcha-anchor, .recaptcha-checkbox").count():
                        active.append("recaptcha")
                        break
                except Exception:
                    continue
        if page.locator("iframe[src*='turnstile'], iframe[src*='challenges.cloudflare']").count():
            active.append("turnstile")
        if page.locator("iframe[src*='hcaptcha']").count():
            active.append("hcaptcha")
    except Exception:
        pass
    return sorted(set(active))


def _attach_resume(page: Page, target, cv: Path) -> bool:
    if not cv.exists():
        return False

    # Strategy 1: expect file chooser from Attach button near Resume
    attach_selectors = [
        'button:has-text("Attach")',
        'a:has-text("Attach")',
        'label:has-text("Attach")',
        '[data-testid*="resume" i] button',
        ".attach-or-paste span:has-text(\"Attach\")",
    ]
    for sel in attach_selectors:
        try:
            loc = page.locator(sel).first
            if loc.count() == 0 or not loc.is_visible():
                # try target/frame
                loc = target.locator(sel).first
                if loc.count() == 0:
                    continue
            with page.expect_file_chooser(timeout=4000) as fc_info:
                loc.click(timeout=3000)
            chooser = fc_info.value
            chooser.set_files(str(cv))
            page.wait_for_timeout(1500)
            return True
        except Exception:
            continue

    # Strategy 2: set files on any file input (including hidden)
    for ctx in (page, target):
        try:
            inputs = ctx.locator('input[type="file"]')
            for i in range(min(inputs.count(), 6)):
                inp = inputs.nth(i)
                try:
                    name = (inp.get_attribute("name") or inp.get_attribute("id") or "").lower()
                    # Prefer resume-named inputs; otherwise first file input
                    if name and ("cover" in name) and ("resume" not in name):
                        continue
                    inp.set_input_files(str(cv), timeout=8000)
                    page.wait_for_timeout(1000)
                    return True
                except Exception:
                    continue
        except Exception:
            continue
    return False


def _fill_guest_form(page: Page, target, applicant: dict[str, Any], cv: Path) -> dict[str, bool]:
    out = {
        "first_name": False,
        "last_name": False,
        "email": False,
        "phone": False,
        "resume": False,
        "location": False,
    }

    # Clear autofill by filling explicitly on both page and frame-like target
    for ctx in (target, page):
        out["first_name"] = fill_first(
            ctx,
            ['input[name="first_name"]', "#first_name", 'input[autocomplete="given-name"]'],
            applicant.get("first_name", ""),
        ) or out["first_name"]
        out["last_name"] = fill_first(
            ctx,
            ['input[name="last_name"]', "#last_name", 'input[autocomplete="family-name"]'],
            applicant.get("last_name", ""),
        ) or out["last_name"]
        out["email"] = fill_first(
            ctx,
            ['input[name="email"]', "#email", 'input[type="email"]', 'input[autocomplete="email"]'],
            applicant.get("email", ""),
        ) or out["email"]
        out["phone"] = fill_first(
            ctx,
            ['input[name="phone"]', "#phone", 'input[type="tel"]', 'input[autocomplete="tel"]'],
            applicant.get("phone", ""),
        ) or out["phone"]
        out["location"] = fill_first(
            ctx,
            [
                'input[name="job_application[location]"]',
                'input[name*="location"]',
                "#job_application_location",
                'input[placeholder*="Location" i]',
                'input[placeholder*="city" i]',
            ],
            applicant.get("location", "India"),
        ) or out["location"]

    out["resume"] = _attach_resume(page, target, cv)
    _fill_anything(target)
    _fill_anything(page)
    time.sleep(1)
    return out


def _fill_anything(target) -> None:
    """Blind-fill selects/radios/checkboxes/text — values do not matter."""
    try:
        selects = target.locator("select")
        for i in range(min(selects.count(), 50)):
            sel = selects.nth(i)
            try:
                if not sel.is_visible():
                    continue
                options = sel.locator("option")
                for j in range(options.count()):
                    val = options.nth(j).get_attribute("value") or ""
                    label = (options.nth(j).inner_text() or "").strip().lower()
                    if not val or label in ("select...", "select", "", "please select"):
                        continue
                    sel.select_option(val)
                    break
            except Exception:
                continue
    except Exception:
        pass

    try:
        radios = target.locator('input[type="radio"]')
        seen = set()
        for i in range(min(radios.count(), 100)):
            r = radios.nth(i)
            try:
                name = r.get_attribute("name") or f"anon-{i}"
                if name in seen:
                    continue
                seen.add(name)
                if r.is_checked():
                    continue
                r.check(force=True, timeout=2000)
            except Exception:
                try:
                    r.click(force=True, timeout=2000)
                except Exception:
                    continue
    except Exception:
        pass

    try:
        boxes = target.locator('input[type="checkbox"]')
        for i in range(min(boxes.count(), 50)):
            box = boxes.nth(i)
            try:
                if not box.is_visible() or box.is_checked():
                    continue
                box.check(force=True, timeout=2000)
            except Exception:
                continue
    except Exception:
        pass

    try:
        inputs = target.locator("input")
        for i in range(min(inputs.count(), 80)):
            inp = inputs.nth(i)
            try:
                itype = (inp.get_attribute("type") or "text").lower()
                if itype in ("file", "hidden", "submit", "button", "checkbox", "radio", "image"):
                    continue
                if not inp.is_visible():
                    continue
                current = ""
                try:
                    current = inp.input_value() or ""
                except Exception:
                    pass
                if current.strip():
                    continue
                name = (inp.get_attribute("name") or inp.get_attribute("id") or "").lower()
                if any(x in name for x in ("email", "phone", "first_name", "last_name")) or itype in ("email", "tel"):
                    continue
                if itype == "number":
                    inp.fill("1")
                elif any(x in name for x in ("url", "linkedin", "github", "website")):
                    inp.fill("https://example.com")
                elif "date" in name or itype == "date":
                    inp.fill("2020-01-01")
                else:
                    inp.fill("N/A")
            except Exception:
                continue
    except Exception:
        pass

    try:
        areas = target.locator("textarea")
        for i in range(min(areas.count(), 25)):
            area = areas.nth(i)
            try:
                if area.is_visible() and not (area.input_value() or "").strip():
                    area.fill("N/A")
            except Exception:
                continue
    except Exception:
        pass

    # Native <select> alternatives: button/listbox comboboxes (new GH UI)
    try:
        combos = target.locator('[role="combobox"], button[aria-haspopup="listbox"]')
        for i in range(min(combos.count(), 30)):
            c = combos.nth(i)
            try:
                if not c.is_visible():
                    continue
                txt = (c.inner_text() or "").strip().lower()
                if txt and txt not in ("select...", "select", "please select", ""):
                    continue
                c.click(timeout=2000)
                opt = target.locator('[role="option"]').first
                if opt.count():
                    opt.click(timeout=2000)
            except Exception:
                try:
                    # Escape open combo
                    target.page.keyboard.press("Escape") if hasattr(target, "page") else None
                except Exception:
                    pass
    except Exception:
        pass
