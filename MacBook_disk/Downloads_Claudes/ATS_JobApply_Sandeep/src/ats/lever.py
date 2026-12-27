"""Lever guest apply — one job; dummy answers; typed cover letter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from src.browser_utils import click_first, detect_human_gates, fill_first, launch_browser, save_screenshot
from src.discover import discover_lever

DUMMY_COVER = (
    "Dear Hiring Team,\n\n"
    "I am applying for this role. Please see my resume for experience.\n\n"
    "Thank you,\nSandeep Jain\n"
)


def apply_lever(
    settings: dict[str, Any],
    applicant: dict[str, Any],
    *,
    email_login: str = "",
    email_app_password: str = "",
    job: dict[str, Any] | None = None,
) -> dict[str, Any]:
    live = bool(settings.get("live_apply"))
    root = Path(settings["_root"])
    cv = root / (settings.get("cv_pdf") or "CV/Profile_SandeepJain.pdf")
    job = job or discover_lever()

    result: dict[str, Any] = {
        "ats": "lever",
        "job": job,
        "live_apply": live,
        "registered": False,
        "registration_mode": "guest_no_account",
        "applied": False,
        "human_gates": [],
        "active_captcha": [],
        "steps": [],
        "error": None,
        "final_url": None,
        "screenshot": None,
        "captcha_walled": False,
    }
    shot = root / "logs" / f"lever_{job.get('job_id')}.png"
    shot.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        browser = launch_browser(pw, settings)
        context = browser.new_context(viewport={"width": 1400, "height": 1100})
        page = context.new_page()
        try:
            url = job["url"]
            result["steps"].append(f"goto {url}")
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)

            gates = detect_human_gates(page)
            result["human_gates"] = gates
            result["steps"].append(f"gates_initial={gates}")

            active = _active_captcha(page)
            result["active_captcha"] = active
            result["steps"].append(f"active_captcha={active}")

            filled = _fill(page, applicant, cv)
            result["steps"].append(f"filled={filled}")
            result["registered"] = bool(filled.get("email") and filled.get("name"))
            if result["registered"]:
                result["registration_mode"] = "guest_form_identity"

            if not live:
                result["steps"].append("live_apply=false; not submitting")
                save_screenshot(page, shot)
                result["screenshot"] = str(shot)
                result["final_url"] = page.url
                return result

            submitted = click_first(
                page,
                [
                    'button:has-text("Submit application")',
                    'button:has-text("Submit Application")',
                    'button[type="submit"]',
                    'input[type="submit"]',
                ],
            )
            result["steps"].append(f"submit_clicked={submitted}")
            page.wait_for_timeout(4000)

            body = page.content().lower()
            active2 = _active_captcha(page)
            result["active_captcha"] = sorted(set(result["active_captcha"] + active2))

            if any(h in body for h in ("thank you for applying", "application submitted", "thanks for applying")):
                result["applied"] = True
                result["steps"].append("success_text_found")
            elif result["active_captcha"] or "h-captcha" in body or "please verify" in body:
                # Captcha present and no thank-you => treat as wall for this attempt
                result["captcha_walled"] = True
                result["steps"].append("captcha_walled_no_success")
            else:
                # Check visible errors
                errs = []
                for sel in ("text=/required/i", ".error", "[class*='error']"):
                    try:
                        locs = page.locator(sel)
                        for i in range(min(locs.count(), 8)):
                            if locs.nth(i).is_visible():
                                t = (locs.nth(i).inner_text() or "").strip()
                                if t and t not in errs:
                                    errs.append(t[:100])
                    except Exception:
                        pass
                result["validation_errors"] = errs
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
            except Exception:
                pass
        finally:
            context.close()
            browser.close()
    return result


def _active_captcha(page) -> list[str]:
    out = []
    try:
        if page.locator("iframe[src*='hcaptcha'], iframe[src*='h-captcha'], div.h-captcha iframe").count():
            out.append("hcaptcha")
        if page.locator("iframe[src*='recaptcha']").count():
            out.append("recaptcha")
        if page.locator("iframe[src*='turnstile'], iframe[src*='challenges.cloudflare']").count():
            out.append("turnstile")
    except Exception:
        pass
    return sorted(set(out))


def _fill(page, applicant: dict[str, Any], cv: Path) -> dict[str, bool]:
    out = {"name": False, "email": False, "phone": False, "resume": False, "cover": False, "location": False}

    out["name"] = fill_first(
        page,
        ['input[name="name"]', 'input[name="fullName"]', 'input[placeholder*="Full name" i]'],
        applicant.get("full_name") or f"{applicant.get('first_name','')} {applicant.get('last_name','')}".strip(),
    )
    out["email"] = fill_first(
        page,
        ['input[name="email"]', 'input[type="email"]'],
        applicant.get("email", ""),
    )
    out["phone"] = fill_first(
        page,
        ['input[name="phone"]', 'input[type="tel"]'],
        applicant.get("phone", ""),
    )
    out["location"] = fill_first(
        page,
        ['input[name="location"]', 'input[placeholder*="location" i]', 'input[autocomplete="address-level2"]'],
        applicant.get("location", "India"),
    )
    fill_first(page, ['input[name="org"]', 'input[name="company"]', 'input[placeholder*="company" i]'], "N/A")
    fill_first(page, ['input[name="urls[LinkedIn]"]', 'input[placeholder*="LinkedIn" i]'], "https://example.com")
    fill_first(page, ['input[name="urls[GitHub]"]', 'input[placeholder*="GitHub" i]'], "https://example.com")

    # Resume upload
    if cv.exists():
        try:
            # Prefer file chooser via attach button
            attached = False
            for sel in ('button:has-text("Attach")', 'a:has-text("Attach")', 'label:has-text("Attach")'):
                try:
                    loc = page.locator(sel).first
                    if loc.count() == 0:
                        continue
                    with page.expect_file_chooser(timeout=3000) as fc:
                        loc.click(timeout=2000)
                    fc.value.set_files(str(cv))
                    attached = True
                    break
                except Exception:
                    continue
            if not attached:
                fi = page.locator('input[type="file"]').first
                if fi.count():
                    fi.set_input_files(str(cv))
                    attached = True
            out["resume"] = attached
        except Exception:
            out["resume"] = False

    # Cover letter: click Enter manually / paste text if present
    out["cover"] = _fill_cover_letter(page)

    # Dummy answers for remaining fields
    _fill_anything(page)
    return out


def _fill_cover_letter(page) -> bool:
    # Lever often has "Enter manually" for cover letter
    for sel in (
        'button:has-text("Enter manually")',
        'a:has-text("Enter manually")',
        'label:has-text("Enter manually")',
        'text=Enter manually',
    ):
        try:
            locs = page.locator(sel)
            # click the last visible one (cover letter is usually after resume)
            count = locs.count()
            for i in range(count - 1, -1, -1):
                loc = locs.nth(i)
                if loc.is_visible():
                    loc.click(timeout=2000)
                    page.wait_for_timeout(500)
                    break
        except Exception:
            continue

    for sel in (
        'textarea[name="comments"]',
        'textarea[name="cover_letter"]',
        'textarea[id*="cover" i]',
        'textarea[placeholder*="cover" i]',
        "textarea",
    ):
        try:
            loc = page.locator(sel).first
            if loc.count() == 0 or not loc.is_visible():
                continue
            loc.fill(DUMMY_COVER)
            return True
        except Exception:
            continue
    return False


def _fill_anything(page) -> None:
    try:
        selects = page.locator("select")
        for i in range(min(selects.count(), 40)):
            sel = selects.nth(i)
            try:
                if not sel.is_visible():
                    continue
                opts = sel.locator("option")
                for j in range(opts.count()):
                    val = opts.nth(j).get_attribute("value") or ""
                    label = (opts.nth(j).inner_text() or "").strip().lower()
                    if val and label not in ("", "select...", "select", "please select"):
                        sel.select_option(val)
                        break
            except Exception:
                continue
    except Exception:
        pass

    try:
        radios = page.locator('input[type="radio"]')
        seen = set()
        for i in range(min(radios.count(), 80)):
            r = radios.nth(i)
            try:
                name = r.get_attribute("name") or str(i)
                if name in seen:
                    continue
                seen.add(name)
                r.check(force=True, timeout=1500)
            except Exception:
                continue
    except Exception:
        pass

    try:
        boxes = page.locator('input[type="checkbox"]')
        for i in range(min(boxes.count(), 30)):
            try:
                boxes.nth(i).check(force=True, timeout=1500)
            except Exception:
                continue
    except Exception:
        pass

    try:
        inputs = page.locator("input")
        for i in range(min(inputs.count(), 60)):
            inp = inputs.nth(i)
            try:
                itype = (inp.get_attribute("type") or "text").lower()
                if itype in ("file", "hidden", "submit", "button", "checkbox", "radio"):
                    continue
                if not inp.is_visible():
                    continue
                if (inp.input_value() or "").strip():
                    continue
                name = (inp.get_attribute("name") or "").lower()
                if any(x in name for x in ("email", "phone", "name")):
                    continue
                inp.fill("N/A")
            except Exception:
                continue
    except Exception:
        pass

    try:
        areas = page.locator("textarea")
        for i in range(min(areas.count(), 20)):
            area = areas.nth(i)
            try:
                if area.is_visible() and not (area.input_value() or "").strip():
                    area.fill("N/A")
            except Exception:
                continue
    except Exception:
        pass
