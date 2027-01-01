"""VPS notifier (2026-12-31): EMAIL instead of the Mac's Telegram / ntfy.

Same functions the Instagram suite imports (notify_start / notify_progress / notify_done / notify_error /
notify_warning) plus send_email(). Sends through Gmail (smtp.gmail.com:465) with a Google app password.
Settings: shared/secrets/email_config.json (empty in the package - fill in sender_email and app_password).
Quiet by default: start / progress / done from the Python suite are not mailed (linux/run_gptguru.sh mails ONE
summary per run). Errors and warnings are always mailed. IG_MAIL_VERBOSE=1 (linux/vps.env) mails everything.
Never raises; returns False when nothing was sent (e.g. the config is still empty).
"""
from __future__ import annotations

import json
import os
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path

CONFIG = Path(__file__).resolve().parent / "secrets" / "email_config.json"


def _cfg() -> dict:
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def send_email(subject: str, body: str = "") -> bool:
    c = _cfg()
    sender, pw = (c.get("sender_email") or "").strip(), (c.get("app_password") or "").replace(" ", "").strip()
    to = [a.strip() for a in str(c.get("to") or "").split(",") if a.strip()]
    if not (sender and pw and to):
        print(f"(email not sent: fill in {CONFIG})", file=sys.stderr)
        return False
    msg = EmailMessage()
    msg["From"], msg["To"] = sender, ", ".join(to)
    msg["Subject"] = (c.get("subject_prefix") or "[GPT Guru VPS]") + " " + subject.replace("\n", " ")[:180]
    msg.set_content(body or subject)
    try:
        with smtplib.SMTP_SSL(c.get("smtp_host") or "smtp.gmail.com", int(c.get("smtp_port") or 465), timeout=60) as s:
            s.login(sender, pw)
            s.send_message(msg)
        return True
    except Exception as e:
        print(f"(email failed: {type(e).__name__}: {str(e)[:150]})", file=sys.stderr)
        return False


def _verbose() -> bool:
    return os.environ.get("IG_MAIL_VERBOSE") == "1"


def notify(message: str, title: str = "", **_kw) -> bool:
    return send_email(title or "Instagram", message)


def notify_start(script_name: str, detail: str = "") -> bool:
    return send_email(script_name, detail) if _verbose() else True


def notify_progress(script_name: str, detail: str = "") -> bool:
    return send_email(script_name, detail) if _verbose() else True


def notify_done(script_name: str, summary: str = "") -> bool:
    return send_email(script_name, summary) if _verbose() else True


def notify_error(script_name: str, error: str = "") -> bool:
    return send_email("ERROR: " + script_name, error)


def notify_warning(script_name: str, warning: str = "") -> bool:
    return send_email("WARNING: " + script_name, warning)


if __name__ == "__main__":      # python3 shared/ntfy_notifier.py "subject" "body"  (also used by the run script)
    ok = send_email(sys.argv[1] if len(sys.argv) > 1 else "Test from the VPS",
                    sys.argv[2] if len(sys.argv) > 2 else "If you can read this, the VPS email works.")
    print("sent" if ok else "NOT sent")
    sys.exit(0 if ok else 1)
