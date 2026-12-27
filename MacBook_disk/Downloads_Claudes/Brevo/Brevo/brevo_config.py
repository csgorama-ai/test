#!/usr/bin/env python3
"""Capture pasted Brevo SMTP/API details and write mail_config.json."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SENDER_NAME = "Sandeep Jain"
OUTPUT_FILENAME = "mail_config.json"

SERVICE_EMAIL_RE = re.compile(
    r"(?:@smtp-brevo\.com|@t\.brevo\.com|@brevo\.com|@sender-sib\.com)\s*$",
    re.I,
)
API_KEY_RE = re.compile(r"xkeysib-[A-Za-z0-9-]+")
SMTP_LOGIN_RE = re.compile(r"[A-Za-z0-9._+-]+@smtp-brevo\.com", re.I)
SMTP_HOST_RE = re.compile(r"smtp-relay\.brevo\.com", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PORT_RE = re.compile(
    r"(?im)^[ \t]*Port[ \t]*\r?\n[ \t]*(\d{2,5})\b"
)
SMTP_KEY_RE = re.compile(
    r"(?im)^[ \t]*SMTP key[ \t]*\r?\n[ \t]*([A-Za-z0-9]+)\s*$"
)
TO_EMAIL_RE = re.compile(
    r"(?im)^[ \t]*to:[ \t]*\r?\n?[ \t]*(" + EMAIL_RE.pattern + r")"
)


def read_multiline_paste() -> str:
    print("=" * 64)
    print("Brevo credential capture")
    print("=" * 64)
    print()
    print("Yes — you can paste with Ctrl+V in Windows Terminal, PowerShell,")
    print("and Command Prompt (Windows 10/11).")
    print()
    print("Steps:")
    print("  1. Click inside this window so it has focus.")
    print("  2. Paste the full Brevo settings / email with Ctrl+V.")
    print("  3. Press Enter.")
    print("  4. Press Ctrl+Z, then press Enter again to finish.")
    print("     (Ctrl+Z is End-of-File on Windows. That is required")
    print("      because the paste contains blank lines.)")
    print()
    print("Waiting for paste...")
    print("-" * 64)

    lines: list[str] = []
    try:
        while True:
            lines.append(input())
    except EOFError:
        pass

    text = "\n".join(lines).strip()
    if not text:
        print()
        print("No input received. Nothing was written.")
        sys.exit(1)
    return text


def first_match(pattern: re.Pattern[str], text: str, group: int = 0) -> str | None:
    match = pattern.search(text)
    return match.group(group) if match else None


def extract_sender_email(text: str, smtp_login: str | None) -> str | None:
    to_email = first_match(TO_EMAIL_RE, text, 1)
    if to_email and not SERVICE_EMAIL_RE.search(to_email):
        return to_email.lower()

    candidates: list[str] = []
    for email in EMAIL_RE.findall(text):
        lowered = email.lower()
        if smtp_login and lowered == smtp_login.lower():
            continue
        if SERVICE_EMAIL_RE.search(lowered):
            continue
        if lowered not in candidates:
            candidates.append(lowered)
    return candidates[0] if candidates else None


def extract_fields(text: str) -> dict[str, object]:
    api_key = first_match(API_KEY_RE, text)
    smtp_login = first_match(SMTP_LOGIN_RE, text)
    smtp_host = first_match(SMTP_HOST_RE, text) or "smtp-relay.brevo.com"
    smtp_key = first_match(SMTP_KEY_RE, text, 1)
    port_raw = first_match(PORT_RE, text, 1) or "587"
    sender_email = extract_sender_email(text, smtp_login)

    missing = [
        label
        for label, value in (
            ("API key (xkeysib-...)", api_key),
            ("SMTP login (*@smtp-brevo.com)", smtp_login),
            ("SMTP key", smtp_key),
            ("sender email (to: address)", sender_email),
        )
        if not value
    ]
    if missing:
        print()
        print("Could not find these fields in the pasted text:")
        for label in missing:
            print(f"  - {label}")
        sys.exit(1)

    return {
        "brevo": {
            "api_key": api_key,
            "sender": {
                "name": SENDER_NAME,
                "email": sender_email,
            },
        },
        "smtp": {
            "host": smtp_host,
            "port": int(port_raw),
            "login": smtp_login,
            "password": smtp_key,
            "use_tls": True,
        },
    }


def mask(value: str, keep: int = 4) -> str:
    if len(value) <= keep:
        return "*" * len(value)
    return f"{value[:keep]}...{value[-keep:]}"


def show_summary(config: dict[str, object]) -> None:
    brevo = config["brevo"]
    smtp = config["smtp"]
    sender = brevo["sender"]
    print()
    print("Extracted values:")
    print(f"  Name        : {sender['name']}")
    print(f"  Email       : {sender['email']}")
    print(f"  API key     : {mask(brevo['api_key'])}")
    print(f"  SMTP host   : {smtp['host']}")
    print(f"  SMTP port   : {smtp['port']}")
    print(f"  SMTP login  : {smtp['login']}")
    print(f"  SMTP key    : {mask(smtp['password'])}")
    print(f"  TLS         : {smtp['use_tls']}")


def write_config(config: dict[str, object]) -> Path:
    email = config["brevo"]["sender"]["email"]
    folder = Path(__file__).resolve().parent / email
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / OUTPUT_FILENAME
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return path


def main() -> None:
    text = read_multiline_paste()
    config = extract_fields(text)
    show_summary(config)

    print()
    confirm = input("Write mail_config.json? [Y/n]: ").strip().lower()
    if confirm in {"n", "no"}:
        print("Cancelled. No file was written.")
        sys.exit(0)

    path = write_config(config)
    print()
    print(f"Wrote {path}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
        print("Cancelled.")
        sys.exit(1)
