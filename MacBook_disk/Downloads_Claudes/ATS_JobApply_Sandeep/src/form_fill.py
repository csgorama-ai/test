"""Safe form helpers — identity fields never get dummy values."""

from __future__ import annotations

import re
from typing import Any

from src.browser_utils import fill_first

IDENTITY_NAME_RE = re.compile(
    r"email|e-mail|phone|tel|mobile|first.?name|last.?name|full.?name|legal.?name|"
    r"given-name|family-name|password|username|user.?name",
    re.I,
)


def apply_email(applicant: dict[str, Any], email_login: str = "") -> str:
    """Configured apply email only — never invent dummy values."""
    email = (applicant.get("email") or "").strip()
    if email and "@" in email:
        return email
    login = (email_login or "").strip()
    if login and "@" in login:
        return login
    raise ValueError("No configured apply email in applicant/settings")


def is_identity_field(name: str = "", element_id: str = "", automation: str = "", itype: str = "", placeholder: str = "") -> bool:
    blob = " ".join([name or "", element_id or "", automation or "", placeholder or "", itype or ""])
    if (itype or "").lower() in ("email", "tel", "password"):
        return True
    return bool(IDENTITY_NAME_RE.search(blob))


def fill_identity(page, applicant: dict[str, Any], email_login: str = "") -> dict[str, bool]:
    """Always (re)write identity fields with configured values."""
    email = apply_email(applicant, email_login)
    phone = (applicant.get("phone") or "").strip()
    first = applicant.get("first_name") or "Sandeep"
    last = applicant.get("last_name") or "Jain"
    full = applicant.get("full_name") or f"{first} {last}"
    out = {"email": False, "phone": False, "first_name": False, "last_name": False, "full_name": False}

    out["email"] = fill_first(
        page,
        [
            'input[type="email"]',
            'input[data-automation-id="email"]',
            'input[data-automation-id*="email" i]',
            'input[name*="email" i]',
            'input[id*="email" i]',
            'input[autocomplete="email"]',
            'input[placeholder*="email" i]',
        ],
        email,
    )
    # Workday often uses type=text + data-automation-id=email — force all matching email-ish inputs
    try:
        locs = page.locator(
            'input[type="email"], input[data-automation-id*="email" i], input[name*="email" i], input[id*="email" i], input[autocomplete="email"]'
        )
        for i in range(min(locs.count(), 10)):
            loc = locs.nth(i)
            try:
                if loc.is_visible():
                    loc.fill(email)
                    out["email"] = True
            except Exception:
                continue
    except Exception:
        pass

    out["phone"] = fill_first(
        page,
        [
            'input[type="tel"]',
            'input[data-automation-id*="phone" i]',
            'input[name*="phone" i]',
            'input[id*="phone" i]',
            'input[autocomplete="tel"]',
        ],
        phone,
    )
    out["first_name"] = fill_first(
        page,
        [
            'input[name*="first" i]',
            'input[id*="first" i]',
            'input[data-automation-id*="firstName" i]',
            'input[autocomplete="given-name"]',
            'input[placeholder*="First" i]',
        ],
        first,
    )
    out["last_name"] = fill_first(
        page,
        [
            'input[name*="last" i]',
            'input[id*="last" i]',
            'input[data-automation-id*="lastName" i]',
            'input[autocomplete="family-name"]',
            'input[placeholder*="Last" i]',
        ],
        last,
    )
    out["full_name"] = fill_first(
        page,
        [
            'input[name="name"]',
            'input[name*="full" i]',
            'input[autocomplete="name"]',
            'input[placeholder*="Full name" i]',
            'input[placeholder*="Legal Name" i]',
            'input[aria-label*="Legal Name" i]',
        ],
        full,
    )
    return out


def fill_dummy_non_identity(page, dummy: str = "N/A") -> None:
    """Fill leftover questions with dummy text — never touch identity/password/email/phone."""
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
                    lab = (opts.nth(j).inner_text() or "").strip().lower()
                    if val and lab not in ("", "select", "select...", "please select", "select one"):
                        sel.select_option(val)
                        break
            except Exception:
                continue
    except Exception:
        pass

    try:
        seen = set()
        radios = page.locator('input[type="radio"]')
        for i in range(min(radios.count(), 80)):
            r = radios.nth(i)
            try:
                name = r.get_attribute("name") or str(i)
                if name in seen:
                    continue
                seen.add(name)
                r.check(force=True, timeout=800)
            except Exception:
                continue
    except Exception:
        pass

    try:
        boxes = page.locator('input[type="checkbox"]')
        for i in range(min(boxes.count(), 40)):
            try:
                box = boxes.nth(i)
                auto = (box.get_attribute("data-automation-id") or "").lower()
                if "beecatcher" in auto or "honeypot" in auto:
                    continue
                if box.is_visible() and not box.is_checked():
                    box.check(force=True, timeout=800)
            except Exception:
                continue
    except Exception:
        pass

    try:
        inputs = page.locator("input")
        for i in range(min(inputs.count(), 80)):
            inp = inputs.nth(i)
            try:
                itype = (inp.get_attribute("type") or "text").lower()
                if itype in ("file", "hidden", "submit", "button", "checkbox", "radio", "image", "password"):
                    continue
                name = inp.get_attribute("name") or ""
                eid = inp.get_attribute("id") or ""
                auto = inp.get_attribute("data-automation-id") or ""
                ph = inp.get_attribute("placeholder") or ""
                if is_identity_field(name, eid, auto, itype, ph):
                    continue
                if "beecatcher" in (auto + name).lower() or name.lower() == "website":
                    continue  # honeypot
                if not inp.is_visible():
                    continue
                current = ""
                try:
                    current = inp.input_value() or ""
                except Exception:
                    pass
                if current.strip():
                    continue
                if itype == "number":
                    inp.fill("1")
                elif "url" in (name + ph).lower() or "linkedin" in (name + ph).lower():
                    inp.fill("https://example.com")
                else:
                    inp.fill(dummy)
            except Exception:
                continue
    except Exception:
        pass

    try:
        areas = page.locator("textarea")
        for i in range(min(areas.count(), 20)):
            area = areas.nth(i)
            try:
                name = area.get_attribute("name") or ""
                eid = area.get_attribute("id") or ""
                if is_identity_field(name, eid):
                    continue
                if area.is_visible() and not (area.input_value() or "").strip():
                    area.fill(dummy)
            except Exception:
                continue
    except Exception:
        pass


def fill_verification_code_only(page, code: str) -> bool:
    """Fill OTP/code fields only — never the email text input."""
    selectors = [
        'input[autocomplete="one-time-code"]',
        'input[data-automation-id*="verification" i]',
        'input[data-automation-id*="code" i]',
        'input[name*="verification" i]',
        'input[name*="otp" i]',
        'input[id*="otp" i]',
        'input[placeholder*="code" i]',
        'input[aria-label*="code" i]',
    ]
    for sel in selectors:
        loc = page.locator(sel).first
        try:
            if loc.count() == 0 or not loc.is_visible():
                continue
            name = loc.get_attribute("name") or ""
            eid = loc.get_attribute("id") or ""
            auto = loc.get_attribute("data-automation-id") or ""
            # refuse if this looks like email
            if re.search(r"email", f"{name} {eid} {auto}", re.I):
                continue
            loc.fill(code)
            return True
        except Exception:
            continue
    return False
