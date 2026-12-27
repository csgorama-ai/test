"""Ashby guest apply — one job; stop if captcha-walled."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from src.browser_utils import click_first, detect_human_gates, fill_first, launch_browser, save_screenshot
from src.form_fill import fill_dummy_non_identity, fill_identity
from src.discover import discover_ashby

DUMMY_COVER = "Dear Hiring Team,\n\nPlease see my resume. Thank you,\nSandeep Jain\n"


def apply_ashby(settings: dict[str, Any], applicant: dict[str, Any], **_kwargs) -> dict[str, Any]:
    live = bool(settings.get("live_apply"))
    root = Path(settings["_root"])
    cv = root / (settings.get("cv_pdf") or "CV/Profile_SandeepJain.pdf")
    job = discover_ashby()
    result: dict[str, Any] = {
        "ats": "ashby",
        "job": job,
        "live_apply": live,
        "registered": False,
        "registration_mode": "guest_no_account",
        "applied": False,
        "human_gates": [],
        "active_captcha": [],
        "captcha_walled": False,
        "steps": [],
        "error": None,
        "screenshot": None,
        "final_url": None,
    }
    shot = root / "logs" / f"ashby_{job.get('job_id')}.png"
    shot.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        browser = launch_browser(pw, settings)
        page = browser.new_page(viewport={"width": 1400, "height": 1100})
        try:
            url = job["url"]
            result["steps"].append(f"goto {url}")
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)

            result["human_gates"] = detect_human_gates(page)
            result["active_captcha"] = _active_captcha(page)
            result["steps"].append(f"gates={result['human_gates']} active={result['active_captcha']}")

            filled = _fill(page, applicant, cv)
            result["steps"].append(f"filled={filled}")
            result["registered"] = bool(filled.get("email"))
            if result["registered"]:
                result["registration_mode"] = "guest_form_identity"

            if not live:
                save_screenshot(page, shot)
                result["screenshot"] = str(shot)
                result["final_url"] = page.url
                return result

            submitted = click_first(
                page,
                [
                    'button:has-text("Submit")',
                    'button:has-text("Submit Application")',
                    'button[type="submit"]',
                    'button:has-text("Apply")',
                ],
            )
            result["steps"].append(f"submit_clicked={submitted}")
            page.wait_for_timeout(4000)

            body = page.content().lower()
            result["active_captcha"] = sorted(set(result["active_captcha"] + _active_captcha(page)))
            if any(x in body for x in ("thank you for applying", "application submitted", "thanks for applying")):
                result["applied"] = True
                result["steps"].append("success")
            elif result["active_captcha"] or "captcha" in body:
                result["captcha_walled"] = True
                result["steps"].append("captcha_walled_no_success")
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


def _active_captcha(page) -> list[str]:
    out = []
    try:
        if page.locator("iframe[src*='recaptcha'], iframe[title*='reCAPTCHA' i]").count():
            out.append("recaptcha")
        if page.locator("iframe[src*='hcaptcha'], div.h-captcha iframe").count():
            out.append("hcaptcha")
        if page.locator("iframe[src*='turnstile'], iframe[src*='challenges.cloudflare']").count():
            out.append("turnstile")
    except Exception:
        pass
    return sorted(set(out))


def _fill(page, applicant, cv: Path) -> dict[str, bool]:
    out = {"name": False, "email": False, "phone": False, "resume": False, "cover": False}
    out["name"] = fill_first(
        page,
        ['input[name*="name" i]', 'input[placeholder*="Name" i]', 'input[autocomplete="name"]'],
        applicant.get("full_name") or "Sandeep Jain",
    )
    # Ashby often splits first/last
    fill_first(page, ['input[name*="first" i]', 'input[placeholder*="First" i]'], applicant.get("first_name", "Sandeep"))
    fill_first(page, ['input[name*="last" i]', 'input[placeholder*="Last" i]'], applicant.get("last_name", "Jain"))
    out["email"] = fill_first(page, ['input[type="email"]', 'input[name*="email" i]'], applicant.get("email", ""))
    out["phone"] = fill_first(page, ['input[type="tel"]', 'input[name*="phone" i]'], applicant.get("phone", ""))

    if cv.exists():
        try:
            attached = False
            for sel in ('button:has-text("Upload")', 'button:has-text("Attach")', 'label:has-text("Upload")'):
                try:
                    loc = page.locator(sel).first
                    if not loc.count():
                        continue
                    with page.expect_file_chooser(timeout=3000) as fc:
                        loc.click(timeout=2000)
                    fc.value.set_files(str(cv))
                    attached = True
                    break
                except Exception:
                    continue
            if not attached and page.locator('input[type="file"]').count():
                page.locator('input[type="file"]').first.set_input_files(str(cv))
                attached = True
            out["resume"] = attached
        except Exception:
            pass

    # cover / textareas
    try:
        # Enter manually style
        click_first(page, ['button:has-text("Enter manually")', 'button:has-text("Paste")'])
        areas = page.locator("textarea")
        for i in range(min(areas.count(), 15)):
            a = areas.nth(i)
            try:
                if a.is_visible() and not (a.input_value() or "").strip():
                    a.fill(DUMMY_COVER if i == 0 else "N/A")
                    out["cover"] = True
            except Exception:
                continue
    except Exception:
        pass

    # selects/radios/checkboxes/text
    try:
        for i in range(min(page.locator("select").count(), 40)):
            sel = page.locator("select").nth(i)
            try:
                opts = sel.locator("option")
                for j in range(opts.count()):
                    val = opts.nth(j).get_attribute("value") or ""
                    lab = (opts.nth(j).inner_text() or "").strip().lower()
                    if val and lab not in ("", "select", "select...", "please select"):
                        sel.select_option(val)
                        break
            except Exception:
                continue
    except Exception:
        pass
    try:
        seen = set()
        radios = page.locator('input[type="radio"]')
        for i in range(min(radios.count(), 60)):
            r = radios.nth(i)
            name = r.get_attribute("name") or str(i)
            if name in seen:
                continue
            seen.add(name)
            try:
                r.check(force=True, timeout=1000)
            except Exception:
                pass
    except Exception:
        pass
    try:
        for i in range(min(page.locator('input[type="checkbox"]').count(), 30)):
            try:
                page.locator('input[type="checkbox"]').nth(i).check(force=True, timeout=1000)
            except Exception:
                pass
    except Exception:
        pass
    fill_dummy_non_identity(page, "N/A")
    fill_identity(page, applicant)
    return out
