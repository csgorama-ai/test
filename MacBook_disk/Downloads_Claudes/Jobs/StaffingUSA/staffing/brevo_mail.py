"""Brevo transactional email — project-local mail_config.json (API + SMTP)."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

from .paths import resolve_config_path

DEFAULT_MAIL_CONFIG = resolve_config_path("mail_config.json")


def resolve_mail_config_path(sender_cfg: dict | None = None) -> Path:
    """API key and Brevo sender live in config/mail_config.json."""
    env_path = (os.environ.get("MAIL_CONFIG_FILE") or "").strip()
    if env_path:
        return resolve_config_path(env_path)
    if sender_cfg:
        cfg_path = (sender_cfg.get("mail_config_file") or "").strip()
        if cfg_path:
            return resolve_config_path(cfg_path)
    return DEFAULT_MAIL_CONFIG


def load_mail_config(sender_cfg: dict | None = None) -> dict:
    path = resolve_mail_config_path(sender_cfg)
    if not path.exists():
        raise FileNotFoundError(
            f"mail_config.json not found: {path}. "
            "Copy mail_config.example.json to mail_config.json and add your Brevo keys."
        )
    return json.loads(path.read_text(encoding="utf-8"))


def load_brevo_transport(sender_cfg: dict) -> dict:
    """
    Brevo API key + verified sender from project mail_config.json.
    Display name falls back to sender_name in sender_config.json.
    """
    mail_cfg = load_mail_config(sender_cfg)
    brevo = dict(mail_cfg.get("brevo") or {})
    api_key = (os.environ.get("BREVO_API_KEY") or brevo.get("api_key") or "").strip()
    if not api_key or api_key.startswith("YOUR_"):
        raise ValueError(
            "Set brevo.api_key in mail_config.json (or BREVO_API_KEY env). "
            f"Config: {resolve_mail_config_path(sender_cfg)}"
        )

    sender = dict(brevo.get("sender") or {})
    sender_email = (sender.get("email") or "").strip()
    if not sender_email:
        raise ValueError("Set brevo.sender.email in mail_config.json")

    sender_name = (sender.get("name") or sender_cfg.get("sender_name") or "").strip() or sender_email
    return {
        "api_key": api_key,
        "sender_name": sender_name,
        "sender_email": sender_email,
    }


def load_all_brevo_transports(sender_cfg: dict | None = None) -> list[dict]:
    """
    Finds and loads all available Brevo accounts from:
    1. Project local config (config/mail_config.json)
    2. /Users/sandeepjain/Downloads/Claudes/Brevo/Brevo/*
    3. Investment fallback configs
    Calculates remaining daily quota based on central brevo_tracker.
    """
    import sys
    sys.path.append(r"/Users/sandeepjain/Downloads/Claudes/Brevo")
    import brevo_tracker

    valid_transports = []
    seen_emails = set()

    def add_config_file(path_obj: Path, label: str):
        if path_obj.exists():
            try:
                data = json.loads(path_obj.read_text(encoding="utf-8"))
                brevo = data.get("brevo", {})
                api_key = (brevo.get("api_key") or "").strip()
                sender = brevo.get("sender", {})
                sender_email = (sender.get("email") or "").strip().lower()
                sender_name = (sender.get("name") or (sender_cfg or {}).get("sender_name") or "Sandeep Jain").strip()
                if api_key and sender_email and api_key != "YOUR_API_KEY_HERE" and not api_key.startswith("YOUR_"):
                    if sender_email not in seen_emails:
                        seen_emails.add(sender_email)
                        status = brevo_tracker.get_status(sender_email)
                        sent_today = status["sent_today"]
                        consec_fail = status["consecutive_failures"]
                        daily_limit = 290
                        rem = max(0, daily_limit - sent_today)
                        valid_transports.append({
                            "name": label or sender_email,
                            "api_key": api_key,
                            "sender_email": sender_email,
                            "sender_name": sender_name,
                            "daily_limit": daily_limit,
                            "sent_today": sent_today,
                            "remaining_today": rem,
                            "consecutive_failures": consec_fail,
                        })
            except Exception as exc:
                logger.debug("Could not parse brevo config %s: %s", path_obj, exc)

    # 1. Project local config
    local_cfg = resolve_mail_config_path(sender_cfg)
    add_config_file(local_cfg, "Project Local")

    # 2. Central Brevo directory
    brevo_dir = Path(r"/Users/sandeepjain/Downloads/Claudes/Brevo/Brevo")
    if brevo_dir.exists():
        for sub in sorted(brevo_dir.iterdir()):
            if sub.is_dir():
                add_config_file(sub / "mail_config.json", sub.name)

    # 3. Investment fallback configs
    inv_dir = Path(r"/Users/sandeepjain/Downloads/Claudes/investment/config")
    add_config_file(inv_dir / "mail_config.json", "Investment Default")
    add_config_file(inv_dir / "mail_config_lcl.json", "Investment LCL")

    return valid_transports


def send_html_via_brevo(
    *,
    recipient: str,
    subject: str,
    html_content: str,
    sender_name: str,
    sender_email: str,
    api_key: str,
    bcc_email: str | None = None,
) -> str:
    """
    Send one transactional email with local HTML (no Brevo dashboard template).
    Returns Brevo messageId string for reply-thread tracking.
    """
    import urllib.parse
    import re
    import urllib3.response
    if not hasattr(urllib3.response.HTTPResponse, 'getheaders'):
        urllib3.response.HTTPResponse.getheaders = lambda self: self.headers
    if not hasattr(urllib3.response.HTTPResponse, 'getheader'):
        urllib3.response.HTTPResponse.getheader = lambda self, name, default=None: self.headers.get(name, default)

    import sib_api_v3_sdk
    from sib_api_v3_sdk.rest import ApiException

    raw_r = recipient or ''
    unquoted_r = urllib.parse.unquote(raw_r).strip().lower()
    if any(ext in unquoted_r for ext in ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '@2x', '@3x', '.resize')):
        raise ValueError(f"Malformed image/asset email skipped: {recipient}")
    match_r = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', unquoted_r)
    clean_recipient = match_r.group(0) if match_r else recipient.strip()

    configuration = sib_api_v3_sdk.Configuration()
    configuration.api_key["api-key"] = api_key
    api = sib_api_v3_sdk.TransactionalEmailsApi(sib_api_v3_sdk.ApiClient(configuration))

    kwargs = {
        "to": [{"email": clean_recipient}],
        "sender": {"name": sender_name, "email": sender_email},
        "subject": subject,
        "html_content": html_content,
    }
    if bcc_email:
        kwargs["bcc"] = [{"email": bcc_email}]

    payload = sib_api_v3_sdk.SendSmtpEmail(**kwargs)
    try:
        result = api.send_transac_email(payload)
    except ApiException as error:
        raise RuntimeError(f"Brevo API send failed for {recipient}: {error}") from error

    message_id = getattr(result, "message_id", None) or getattr(result, "messageId", None)
    if message_id is None and isinstance(result, dict):
        message_id = result.get("messageId") or result.get("message_id")
    return str(message_id or "").strip()


def list_brevo_templates(sender_cfg: dict | None = None) -> None:
    """Print transactional template IDs from Brevo (for reference; Staffing USA uses local HTML)."""
    import urllib.error
    import urllib.request

    brevo = load_brevo_transport(sender_cfg or {})
    api_key = brevo["api_key"]
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/templates?limit=100&sort=desc",
        headers={"api-key": api_key, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Brevo API error {error.code}: {body}") from error

    templates = data.get("templates") or []
    print(f"Brevo transactional templates ({data.get('count', len(templates))} total):")
    for t in templates:
        print(f"  #{t.get('id')} — {t.get('name', '')}")
