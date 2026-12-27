"""Send CV outreach emails to scraped staffing companies (Brevo API or legacy Gmail SMTP)."""

from __future__ import annotations

import json
import logging
import os
import smtplib
import ssl
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import make_msgid
from pathlib import Path

import sys
sys.path.append(r"/Users/sandeepjain/Downloads/Claudes/Brevo")
import brevo_tracker
# Shared never-mail list (responders are excluded from every job campaign)
sys.path.append(r"/Users/sandeepjain/Downloads/Claudes/elasticmail")
from do_not_email import refresh_and_load_exclude_always, is_company_blocked
from .brevo_mail import load_brevo_transport, load_all_brevo_transports, resolve_mail_config_path, send_html_via_brevo
from .paths import CONFIG_DIR, resolve_template_path
from .staffing_db import StaffingDB, clean_domain, is_dice_contact
from .industries import (
    default_industry_id,
    email_subject_for,
    signature_links_for,
    subject_append_domain_for,
    template_file_for,
    use_nvidia_praise_for,
)
from .nvidia_llm import generate_company_praise
from .pipeline_notify import notify_stage

logger = logging.getLogger("staffing_sender")
EXCLUDE_ALWAYS = refresh_and_load_exclude_always()

DEFAULT_TEMPLATE_FILE = resolve_template_path("staffing_cv.html")
SENDER_CONFIG_FILE = CONFIG_DIR / "sender_config.json"
SMTP_CONFIG_FILE = Path(
    os.environ.get(
        "EMAIL_CONFIG_FILE",
        r"/Users/sandeepjain/Downloads/Claudes/EmailJson/email_config1001.json",
    )
)

EMAIL_SEND_DELAY = 5
SAME_DOMAIN_DELAY = 20

_domain_last_sent: dict[str, float] = {}


def load_sender_config() -> dict:
    defaults = {
        "sender_name": "Sandeep Jain",
        "company_name": "",
        "phone": "+91-9860090620",
        "email": "sandeep.jain@appsflow.cloud",
        "linkedin_url": "https://jainsandeep729.wixsite.com/website",
        "cv_link": "https://drive.google.com/file/d/14iDdh0eY3UuC2xjfwf0kRYEVt5kZNr3F/view?usp=sharing",
        "profile_link": "https://jainsandeep729.wixsite.com/website",
        "signature_links": [],
        "email_subject": "IT Program Management Leader – Exploring International Scaling Opportunities",
        "campaign_subjects": [],
        "forward_to": "sandeepjain200019@gmail.com",
        "check_replies_before_send": False,
        "check_replies_lookback_days": 30,
        "emails_per_run": 2,
        "max_companies_per_run": 40,
        "max_queries_per_run": 12,
        "send_method": "brevo_api",
        "template_file": "staffing_cv.html",
        "mail_config_file": "mail_config.json",
        "ensure_industry_per_run": "",
        "min_ensure_industry_per_run": 0,
        "min_ensure_industry_scrape_per_run": 0,
        "min_ensure_dice_per_run": 0,
        "dice_scrape_enabled": False,
        "dice_employers_per_run": 5,
        "reserved_send_by_industry": {},
        "pipeline_complete_voice": True,
        "pipeline_stage_voice": True,
        "pipeline_complete_voice_message": "Staffing USA outreach run complete.",
    }
    if SENDER_CONFIG_FILE.exists():
        data = json.loads(SENDER_CONFIG_FILE.read_text(encoding="utf-8"))
        defaults.update(data)
    return defaults


def get_template_path(sender: dict | None = None, *, template_file: str | None = None) -> Path:
    sender = sender or load_sender_config()
    raw = (template_file or sender.get("template_file") or "staffing_cv.html").strip()
    return resolve_template_path(raw)


def resolve_send_settings(
    industry_id: str,
    sender_cfg: dict,
    *,
    use_nvidia_praise: bool | None = None,
) -> dict:
    """Merge sender_config.json defaults with per-industry overrides from industries.json."""
    praise_enabled = (
        use_nvidia_praise
        if use_nvidia_praise is not None
        else use_nvidia_praise_for(industry_id)
    )
    return {
        "template_file": template_file_for(industry_id) or sender_cfg.get("template_file", "staffing_cv.html"),
        "email_subject": email_subject_for(industry_id)
        or sender_cfg.get("email_subject", "IT Program Management Leader – Exploring International Scaling Opportunities"),
        "subject_append_domain": subject_append_domain_for(industry_id),
        "use_nvidia_praise": praise_enabled,
        "signature_links": signature_links_for(industry_id) or sender_cfg.get("signature_links") or [],
    }


def get_emails_per_run() -> int:
    """Max emails to send in one execution (from sender_config.json)."""
    value = load_sender_config().get("emails_per_run", 10)
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return 10


def get_max_companies_per_run() -> int:
    """Max company sites to scrape per run (from sender_config.json)."""
    value = load_sender_config().get("max_companies_per_run", 50)
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return 50


def format_email_subject(base_subject: str, domain: str) -> str:
    """
    Unique subject per company: '{base} with {domain}'.
    Example: 30 Years of Technology Experience with acmestaffing.com
    """
    base = (base_subject or "").strip()
    dom = clean_domain(domain)
    if not base:
        return dom or "CV outreach"
    if not dom:
        return base
    return f"{base} with {dom}"


def get_max_queries_per_run() -> int:
    """Max Google search queries per scrape run (safety cap)."""
    value = load_sender_config().get("max_queries_per_run", 20)
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return 20


def get_ensure_industry_settings() -> tuple[str | None, int, int]:
    """Return (industry_id, min_send_per_run, min_scrape_per_run) from sender_config.json."""
    cfg = load_sender_config()
    industry = (cfg.get("ensure_industry_per_run") or "").strip() or None
    try:
        min_send = max(0, int(cfg.get("min_ensure_industry_per_run", 0)))
    except (TypeError, ValueError):
        min_send = 0
    try:
        min_scrape = max(0, int(cfg.get("min_ensure_industry_scrape_per_run", 0)))
    except (TypeError, ValueError):
        min_scrape = 0
    return industry, min_send, min_scrape


def get_min_ensure_dice_per_run() -> int:
    """Min send slots reserved for Dice-scraped employer contacts."""
    try:
        return max(0, int(load_sender_config().get("min_ensure_dice_per_run", 0)))
    except (TypeError, ValueError):
        return 0


def dice_scrape_enabled() -> bool:
    return bool(load_sender_config().get("dice_scrape_enabled", False))


def get_dice_employers_per_run() -> int:
    try:
        return max(1, int(load_sender_config().get("dice_employers_per_run", 5)))
    except (TypeError, ValueError):
        return 5


def get_reserved_send_by_industry() -> dict[str, int]:
    """Industry ID -> min send slots reserved per run (from reserved_send_by_industry)."""
    raw = load_sender_config().get("reserved_send_by_industry") or {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, int] = {}
    for iid, count in raw.items():
        key = (str(iid) or "").strip()
        if not key:
            continue
        try:
            n = max(0, int(count))
        except (TypeError, ValueError):
            continue
        if n > 0:
            out[key] = n
    return out


def get_send_method() -> str:
    return (load_sender_config().get("send_method") or "brevo_api").strip().lower()


def load_smtp_profiles(path: Path | None = None) -> tuple[list[dict], dict[str, str]]:
    config_path = path or SMTP_CONFIG_FILE
    if not config_path.exists():
        logger.error("SMTP config not found: %s", config_path)
        return [], {}
    data = json.loads(config_path.read_text(encoding="utf-8"))
    passwords = data.get("profiles", {})
    profiles = [
        {"email": email, "name": email}
        for email, password in passwords.items()
        if (email or "").strip() and (password or "").strip()
    ]
    return profiles, passwords


def _render_signature_links(sender: dict, links: list | None = None) -> str:
    link_items = links if links is not None else (sender.get("signature_links") or [])
    if not link_items and sender.get("website"):
        link_items = [{"label": sender.get("company_name", "Website"), "url": sender["website"]}]
    lines: list[str] = []
    for item in link_items:
        if not isinstance(item, dict):
            continue
        url = (item.get("url") or "").strip()
        if not url:
            continue
        label = (item.get("label") or "").strip() or url
        lines.append(f'<a href="{url}">{label}</a>')
    if not lines:
        return ""
    return "<br>\n".join(lines) + "<br>\n"


def read_template(
    company_name: str,
    company_praise: str,
    sender: dict,
    *,
    template_path: Path | None = None,
    signature_links: list | None = None,
) -> str | None:
    path = template_path or get_template_path(sender)
    if not path.exists():
        logger.error("Template not found: %s", path)
        return None
    html = path.read_text(encoding="utf-8")
    signature_email = (sender.get("email") or "").strip()
    email_html = (
        f'<a href="mailto:{signature_email}">{signature_email}</a>'
        if signature_email
        else ""
    )
    cv_link = (sender.get("cv_link") or "").strip()
    profile_link = (sender.get("profile_link") or "").strip()
    linkedin_url = (sender.get("linkedin_url") or "").strip()
    linkedin_html = (
        f'<a href="{linkedin_url}">{linkedin_url}</a>' if linkedin_url else ""
    )
    return (
        html.replace("{{RecipientCompany}}", company_name)
        .replace("{{CompanyPraise}}", company_praise)
        .replace("{{SenderName}}", sender.get("sender_name", ""))
        .replace("{{CompanyName}}", sender.get("company_name", ""))
        .replace("{{Phone}}", sender.get("phone", ""))
        .replace("{{Email}}", email_html)
        .replace("{{CvLink}}", cv_link)
        .replace("{{ProfileLink}}", profile_link)
        .replace("{{LinkedInUrl}}", linkedin_html)
        .replace("{{SignatureLinks}}", _render_signature_links(sender, signature_links))
    )


def build_email_message(
    *,
    industry_id: str,
    company_name: str,
    domain: str,
    website: str,
    sender_cfg: dict,
    use_nvidia_praise: bool | None = None,
) -> tuple[str | None, str]:
    settings = resolve_send_settings(industry_id, sender_cfg, use_nvidia_praise=use_nvidia_praise)
    praise = ""
    if settings["use_nvidia_praise"]:
        praise = _build_praise(
            company_name,
            website,
            use_nvidia_praise=True,
            industry_id=industry_id,
        )
    template_path = get_template_path(sender_cfg, template_file=settings["template_file"])
    html = read_template(
        company_name,
        praise,
        sender_cfg,
        template_path=template_path,
        signature_links=settings["signature_links"],
    )
    base_subject = settings["email_subject"]
    if settings["subject_append_domain"]:
        subject = format_email_subject(base_subject, domain)
    else:
        subject = base_subject.strip()
    return html, subject


def check_domain_delay(domain: str) -> None:
    if not domain:
        return
    last = _domain_last_sent.get(domain)
    if last is not None:
        elapsed = time.time() - last
        if elapsed < SAME_DOMAIN_DELAY:
            wait = SAME_DOMAIN_DELAY - elapsed
            logger.info("Domain cooldown: waiting %ss for %s", int(wait), domain)
            time.sleep(wait)
    _domain_last_sent[domain] = time.time()


def _build_praise(
    company_name: str,
    website: str,
    *,
    use_nvidia_praise: bool,
    industry_id: str,
) -> str:
    if use_nvidia_praise:
        return generate_company_praise(company_name, website, industry_id=industry_id)
    return (
        f"I was impressed by {company_name}'s dedication to supporting students "
        "and strengthening career outcomes."
    )


def _record_send_result(
    db: StaffingDB,
    *,
    recipient: str,
    company_id: int | None,
    company_name: str,
    from_profile: str,
    subject: str,
    status: str,
    message_id: str = "",
    error_message: str = "",
) -> None:
    db.record_email_sent(
        email=recipient,
        company_id=company_id,
        company_name=company_name,
        from_profile=from_profile,
        subject=subject,
        status=status,
        message_id=message_id or None,
        error_message=error_message or None,
    )


def send_one(
    db: StaffingDB,
    *,
    recipient: str,
    company_id: int | None,
    company_name: str,
    domain: str,
    website: str,
    sender_cfg: dict,
    use_nvidia_praise: bool = True,
    industry_id: str | None = None,
    from_email: str = "",
    smtp_password: str = "",
    brevo_transport: dict | None = None,
    current_index: int | None = None,
    total_count: int | None = None,
) -> bool:
    if db.email_already_sent(recipient):
        logger.info("Already sent: %s", recipient)
        return False
    if recipient.strip().lower() in EXCLUDE_ALWAYS or is_company_blocked(recipient):
        logger.info("Skip (responded / company blocked): %s", recipient)
        return False

    check_domain_delay(domain)
    industry_id = industry_id or default_industry_id()
    html, subject = build_email_message(
        industry_id=industry_id,
        company_name=company_name,
        domain=domain,
        website=website,
        sender_cfg=sender_cfg,
        use_nvidia_praise=use_nvidia_praise,
    )
    if not html:
        return False

    db.ensure_campaign_subject(
        (subject.split(" with ")[0] if " with " in subject else subject).strip()
    )

    method = get_send_method()
    counter_prefix = f"[{current_index}/{total_count}] " if (current_index and total_count) else ""
    if method == "brevo_api":
        transport = brevo_transport or load_brevo_transport(sender_cfg)
        from_profile = transport["sender_email"]
        try:
            bcc = "csgorama@gmail.com" if (current_index == 1) else None
            message_id = send_html_via_brevo(
                recipient=recipient,
                subject=subject,
                html_content=html,
                sender_name=transport["sender_name"],
                sender_email=transport["sender_email"],
                api_key=transport["api_key"],
                bcc_email=bcc,
            )
            logger.info(
                "%sSENT (Brevo) -> %s (%s) | %s | messageId=%s",
                counter_prefix,
                recipient,
                company_name,
                subject,
                message_id or "—",
            )
            brevo_tracker.record_success(from_profile)
            _record_send_result(
                db,
                recipient=recipient,
                company_id=company_id,
                company_name=company_name,
                from_profile=from_profile,
                subject=subject,
                status="sent",
                message_id=message_id,
            )
            time.sleep(EMAIL_SEND_DELAY)
            return True
        except Exception as exc:
            logger.error("Brevo send failed for %s: %s", recipient, exc)
            brevo_tracker.record_failure(from_profile)
            _record_send_result(
                db,
                recipient=recipient,
                company_id=company_id,
                company_name=company_name,
                from_profile=from_profile,
                subject=subject,
                status="failed",
                error_message=str(exc),
            )
            return False

    if not from_email or not smtp_password:
        logger.error("Gmail SMTP requires from_email and smtp_password")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = from_email
    msg["To"] = recipient
    msg["Message-ID"] = make_msgid()
    message_id = msg["Message-ID"]
    msg.attach(MIMEText(html, "html", "utf-8"))

    try:
        ctx = ssl.create_default_context()
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ctx) as server:
            server.login(from_email, smtp_password)
            server.send_message(msg)
        logger.info("%sSENT (Gmail) -> %s (%s) | %s", counter_prefix, recipient, company_name, subject)
        _record_send_result(
            db,
            recipient=recipient,
            company_id=company_id,
            company_name=company_name,
            from_profile=from_email,
            subject=subject,
            status="sent",
            message_id=message_id,
        )
        time.sleep(EMAIL_SEND_DELAY)
        return True
    except smtplib.SMTPAuthenticationError:
        logger.error("SMTP auth failed for %s", from_email)
        _record_send_result(
            db,
            recipient=recipient,
            company_id=company_id,
            company_name=company_name,
            from_profile=from_email,
            subject=subject,
            status="failed",
            error_message="smtp_auth_error",
        )
        return False
    except Exception as exc:
        logger.error("Send failed for %s: %s", recipient, exc)
        _record_send_result(
            db,
            recipient=recipient,
            company_id=company_id,
            company_name=company_name,
            from_profile=from_email,
            subject=subject,
            status="failed",
            error_message=str(exc),
        )
        return False


def select_single_brevo_account(all_transports: list[dict]) -> tuple[dict, int, int]:
    """
    Rotates through available Brevo accounts so only 1 Brevo account is used per run/cycle.
    Saves last used index to data/brevo_rotation_state.json.
    """
    state_file = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/StaffingUSA/data/brevo_rotation_state.json")
    state_file.parent.mkdir(parents=True, exist_ok=True)
    
    last_index = -1
    if state_file.exists():
        try:
            with open(state_file, "r") as f:
                data = json.load(f)
                last_index = data.get("last_index", -1)
        except Exception:
            last_index = -1
            
    valid_transports = [t for t in all_transports if t.get("remaining_today", 0) > 0 and t.get("consecutive_failures", 0) < 3]
    if not valid_transports:
        valid_transports = all_transports
        
    next_index = (last_index + 1) % len(valid_transports)
    selected = valid_transports[next_index]
    
    try:
        with open(state_file, "w") as f:
            json.dump({"last_index": next_index, "last_used_email": selected.get("sender_email")}, f, indent=2)
    except Exception:
        pass
        
    return selected, next_index + 1, len(valid_transports)


def run_send(
    db: StaffingDB,
    *,
    limit: int | None = None,
    smtp_config: Path | None = None,
    use_nvidia_praise: bool = True,
    dry_run: bool = False,
) -> dict:
    sender_cfg = load_sender_config()
    method = get_send_method()
    brevo_transport = None
    profiles: list[dict] = []
    passwords: dict[str, str] = {}

    all_transports = []
    if method == "brevo_api":
        all_transports = load_all_brevo_transports(sender_cfg)
        if not all_transports:
            if dry_run:
                all_transports = [{
                    "sender_email": sender_cfg.get("email") or "brevo-sender@configured",
                    "sender_name": sender_cfg.get("sender_name", "Sender"),
                    "api_key": "",
                    "remaining_today": 290,
                    "consecutive_failures": 0,
                    "daily_limit": 290,
                }]
            else:
                return {"sent": 0, "failed": 0, "skipped": 0, "error": "no_valid_brevo_configs"}
        
        selected_account, acc_num, acc_total = select_single_brevo_account(all_transports)
        all_transports = [selected_account]
        acc_quota = min(selected_account.get("remaining_today", 290), 290)
        logger.info(
            "SINGLE BREVO CYCLE: Using Brevo Account [%d/%d] -> %s (Limit: %d emails this run). Other Brevo accounts reserved.",
            acc_num,
            acc_total,
            selected_account["sender_email"],
            acc_quota,
        )
        send_limit = limit if limit is not None else max(1, acc_quota)
    else:
        profiles, passwords = load_smtp_profiles(smtp_config)
        if not profiles:
            return {"sent": 0, "failed": 0, "skipped": 0, "error": "no_smtp_profiles"}
        logger.info("Send transport: Gmail SMTP")
        send_limit = limit if limit is not None else get_emails_per_run()
    ensure_industry, min_ensure, _ = get_ensure_industry_settings()
    min_dice = get_min_ensure_dice_per_run()
    industry_reserves = get_reserved_send_by_industry()

    logger.info("Sending up to %s email(s) this run (emails_per_run).", send_limit)
    queue = db.pending_send_queue(
        send_limit,
        ensure_industry=ensure_industry,
        min_from_industry=min_ensure,
        min_from_dice=min_dice,
        industry_reserves=industry_reserves,
    )
    stats = {
        "sent": 0,
        "failed": 0,
        "skipped": 0,
        "queue_size": len(queue),
        "ensure_industry": ensure_industry or "",
        "ensure_min_slots": min_ensure,
        "ensure_reserved_in_queue": 0,
        "ensure_dice_min": min_dice,
        "ensure_dice_reserved": 0,
        "sent_dice": 0,
        "reserved_by_industry": industry_reserves,
        "reserved_in_queue_by_industry": {},
        "sent_by_industry": {},
        "send_limit": send_limit,
    }
    if min_dice > 0:
        dice_reserved = sum(1 for item in queue if is_dice_contact(item))
        stats["ensure_dice_reserved"] = dice_reserved
        if dice_reserved >= min_dice:
            logger.info(
                "Send queue reserves %s/%s slot(s) for Dice-scraped employers.",
                dice_reserved,
                min_dice,
            )
        else:
            logger.warning(
                "Only %s/%s Dice employer contact(s) in queue — run dice_scraper.py first.",
                dice_reserved,
                min_dice,
            )
    for iid, min_slots in industry_reserves.items():
        reserved = sum(
            1 for item in queue if (item.get("industry") or "").lower() == iid.lower()
        )
        stats["reserved_in_queue_by_industry"][iid] = reserved
        if reserved >= min_slots:
            logger.info(
                "Send queue reserves %s/%s slot(s) for industry %s.",
                reserved,
                min_slots,
                iid,
            )
        else:
            logger.warning(
                "Only %s/%s pending %s contact(s) in queue.",
                reserved,
                min_slots,
                iid,
            )
    if ensure_industry and min_ensure > 0:
        reserved = sum(
            1 for item in queue if (item.get("industry") or "").lower() == ensure_industry.lower()
        )
        stats["ensure_reserved_in_queue"] = reserved
        if reserved >= min_ensure:
            logger.info(
                "Send queue reserves %s/%s slot(s) for industry %s.",
                reserved,
                min_ensure,
                ensure_industry,
            )
        else:
            logger.warning(
                "No pending %s emails in queue — sending %s other recipient(s) this run.",
                ensure_industry,
                len(queue),
            )

    if dry_run:
        pass
    elif queue:
        notify_stage(sender_cfg, "send_start", count=len(queue))
    else:
        notify_stage(sender_cfg, "send_queue_empty")

    for idx, item in enumerate(queue):
        if method == "brevo_api":
            active_transport = None
            for t in all_transports:
                st = brevo_tracker.get_status(t["sender_email"])
                rem = max(0, t.get("daily_limit", 290) - st["sent_today"])
                if rem > 0 and st["consecutive_failures"] < 3:
                    active_transport = t
                    break
            if not active_transport:
                logger.warning("All active Brevo accounts have reached their daily limit or hit errors. Stopping send run.")
                break
            brevo_transport = active_transport
        if method == "gmail_smtp":
            profile = profiles[idx % len(profiles)]
            from_email = profile["email"]
            password = passwords[from_email]
        else:
            from_email = ""
            password = ""

        if dry_run:
            industry_id = item.get("industry", default_industry_id())
            settings = resolve_send_settings(
                industry_id,
                sender_cfg,
                use_nvidia_praise=use_nvidia_praise,
            )
            _, subject = build_email_message(
                industry_id=industry_id,
                company_name=item.get("company_name") or item.get("domain", ""),
                domain=item.get("domain", ""),
                website=item.get("website", ""),
                sender_cfg=sender_cfg,
                use_nvidia_praise=use_nvidia_praise,
            )
            transport_label = (
                brevo_transport["sender_email"] if brevo_transport else from_email
            )
            logger.info(
                "[%d/%d] DRY-RUN would send to %s (%s) via %s from %s | template: %s | subject: %s",
                idx + 1,
                len(queue),
                item["email"],
                item.get("company_name"),
                method,
                transport_label,
                settings["template_file"],
                subject,
            )
            stats["skipped"] += 1
            continue

        ok = send_one(
            db,
            recipient=item["email"],
            company_id=item.get("company_id"),
            company_name=item.get("company_name") or item.get("domain", "your organisation"),
            domain=item.get("domain", ""),
            website=item.get("website", ""),
            from_email=from_email,
            smtp_password=password,
            sender_cfg=sender_cfg,
            use_nvidia_praise=use_nvidia_praise,
            industry_id=item.get("industry", default_industry_id()),
            brevo_transport=brevo_transport,
            current_index=idx + 1,
            total_count=len(queue),
        )
        if ok:
            stats["sent"] += 1
            iid = item.get("industry") or default_industry_id()
            stats["sent_by_industry"][iid] = stats["sent_by_industry"].get(iid, 0) + 1
            if is_dice_contact(item):
                stats["sent_dice"] += 1
        elif db.email_already_sent(item["email"]):
            stats["skipped"] += 1
        else:
            stats["failed"] += 1

    if not dry_run:
        notify_stage(
            sender_cfg,
            "send_complete",
            sent=stats["sent"],
            failed=stats["failed"],
        )

    return stats


def run_test_send(
    db: StaffingDB,
    *,
    test_to: str,
    use_nvidia_praise: bool = True,
    dry_run: bool = False,
) -> dict:
    """Send one email to test_to using the last scraped company; does not update the database."""
    recipient = (test_to or "").strip()
    if not recipient:
        return {"sent": 0, "failed": 0, "skipped": 0, "error": "test_to_empty"}

    company = db.last_scraped_company()
    if not company:
        return {"sent": 0, "failed": 0, "skipped": 0, "error": "no_scraped_companies"}

    sender_cfg = load_sender_config()
    company_name = company.get("name") or company.get("domain") or "your organisation"
    domain = company.get("domain") or ""
    website = company.get("website") or ""
    industry_id = company.get("industry") or default_industry_id()
    html, subject = build_email_message(
        industry_id=industry_id,
        company_name=company_name,
        domain=domain,
        website=website,
        sender_cfg=sender_cfg,
        use_nvidia_praise=use_nvidia_praise,
    )
    if not html:
        return {"sent": 0, "failed": 0, "skipped": 0, "error": "template_missing"}

    if dry_run:
        try:
            transport = load_brevo_transport(sender_cfg)
            from_label = transport["sender_email"]
        except (FileNotFoundError, ValueError) as exc:
            from_label = sender_cfg.get("email") or f"not configured ({exc})"
        logger.info(
            "DRY-RUN test email -> %s | company: %s (%s) | from: %s | subject: %s",
            recipient,
            company_name,
            domain,
            from_label,
            subject,
        )
        settings = resolve_send_settings(industry_id, sender_cfg, use_nvidia_praise=use_nvidia_praise)
        logger.info("Template: %s", settings["template_file"])
        return {
            "sent": 0,
            "failed": 0,
            "skipped": 1,
            "test_to": recipient,
            "company_name": company_name,
            "domain": domain,
            "subject": subject,
        }

    method = get_send_method()
    if method != "brevo_api":
        return {"sent": 0, "failed": 0, "skipped": 0, "error": "test_send_brevo_only"}

    try:
        transport = load_brevo_transport(sender_cfg)
    except (FileNotFoundError, ValueError) as exc:
        return {"sent": 0, "failed": 0, "skipped": 0, "error": str(exc)}

    try:
        message_id = send_html_via_brevo(
            recipient=recipient,
            subject=subject,
            html_content=html,
            sender_name=transport["sender_name"],
            sender_email=transport["sender_email"],
            api_key=transport["api_key"],
        )
        logger.info(
            "TEST SENT (Brevo) -> %s | company: %s (%s) | subject: %s | messageId=%s",
            recipient,
            company_name,
            domain,
            subject,
            message_id or "—",
        )
        return {
            "sent": 1,
            "failed": 0,
            "skipped": 0,
            "test_to": recipient,
            "company_name": company_name,
            "domain": domain,
            "subject": subject,
            "message_id": message_id,
        }
    except Exception as exc:
        logger.error("Test send failed for %s: %s", recipient, exc)
        return {
            "sent": 0,
            "failed": 1,
            "skipped": 0,
            "error": str(exc),
            "test_to": recipient,
            "company_name": company_name,
            "domain": domain,
            "subject": subject,
        }


def build_summary_report_html(
    db: StaffingDB,
    scrape_stats: dict | None = None,
    reply_stats: dict | None = None,
    send_stats: dict | None = None,
) -> str:
    from datetime import datetime, timezone
    from .industries import industry_name, default_industry_id

    # Fetch database totals
    db_summary = db.summary() if db else {}
    unsent = db.count_unsent_recipients() if db else 0

    # Format current date/time
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    # Scrape Stats formatting
    scrape_html = ""
    if scrape_stats:
        dice = scrape_stats.get("dice") or {}
        dice_section = ""
        if dice:
            dice_section = f"""
            <div style="margin-top: 15px; border-left: 3px solid #6366f1; padding-left: 12px; margin-bottom: 15px;">
                <h4 style="margin: 0 0 8px 0; color: #4f46e5; font-size: 14px;">Dice employer scrape</h4>
                <table style="width: 100%; border-collapse: collapse; font-size: 13px;">
                    <tr><td style="padding: 4px 0; color: #64748b;">Employers processed:</td><td style="padding: 4px 0; text-align: right; font-weight: 600; color: #1e293b;">{dice.get("processed", 0)}</td></tr>
                    <tr><td style="padding: 4px 0; color: #64748b;">Employers with email:</td><td style="padding: 4px 0; text-align: right; font-weight: 600; color: #10b981;">{dice.get("found_email", 0)}</td></tr>
                    <tr><td style="padding: 4px 0; color: #64748b;">No email found:</td><td style="padding: 4px 0; text-align: right; font-weight: 600; color: #f59e0b;">{dice.get("no_email", 0)}</td></tr>
                    <tr><td style="padding: 4px 0; color: #64748b;">No website found:</td><td style="padding: 4px 0; text-align: right; font-weight: 600; color: #ef4444;">{dice.get("no_website", 0)}</td></tr>
                </table>
            </div>
            """

        scrape_html = f"""
        <div style="background: #ffffff; border-radius: 12px; padding: 20px; margin-bottom: 20px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05); border: 1px solid #f1f5f9;">
            <h3 style="margin-top: 0; color: #0f172a; border-bottom: 1px solid #e2e8f0; padding-bottom: 10px; font-size: 16px;">🔍 Scrape Phase</h3>
            <table style="width: 100%; border-collapse: collapse; font-size: 14px;">
                <tr><td style="padding: 6px 0; color: #64748b;">Websites visited:</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #1e293b;">{scrape_stats.get("companies_scraped", 0)}</td></tr>
                <tr><td style="padding: 6px 0; color: #64748b;">Sites with new email:</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #1e293b;">{scrape_stats.get("companies_with_email", 0)}</td></tr>
                <tr><td style="padding: 6px 0; color: #64748b;">Emails discovered:</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #10b981;">{scrape_stats.get("emails_found", 0)}</td></tr>
                <tr><td style="padding: 6px 0; color: #64748b;">Google queries executed:</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #1e293b;">{scrape_stats.get("queries_run", 0)}</td></tr>
            </table>
            {dice_section}
        </div>
        """

    # Reply Stats formatting
    reply_html = ""
    if reply_stats and not reply_stats.get("skipped"):
        reply_html = f"""
        <div style="background: #ffffff; border-radius: 12px; padding: 20px; margin-bottom: 20px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05); border: 1px solid #f1f5f9;">
            <h3 style="margin-top: 0; color: #0f172a; border-bottom: 1px solid #e2e8f0; padding-bottom: 10px; font-size: 16px;">📥 Inbox Replies</h3>
            <table style="width: 100%; border-collapse: collapse; font-size: 14px;">
                <tr><td style="padding: 6px 0; color: #64748b;">Messages scanned:</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #1e293b;">{reply_stats.get("scanned", 0)}</td></tr>
                <tr><td style="padding: 6px 0; color: #64748b;">Replies forwarded:</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #10b981;">{reply_stats.get("forwarded", 0)}</td></tr>
            </table>
        </div>
        """

    # Send Stats formatting
    send_html = ""
    if send_stats:
        sent_by = send_stats.get("sent_by_industry") or {}
        industry_rows = ""
        if sent_by:
            industry_rows = "".join(
                f'<tr><td style="padding: 4px 0; color: #64748b; font-size:13px;">{industry_name(iid)}:</td><td style="padding: 4px 0; text-align: right; font-weight: 600; color: #1e293b; font-size:13px;">{count}</td></tr>'
                for iid, count in sorted(sent_by.items(), key=lambda x: (-x[1], x[0]))
            )
            industry_rows = f"""
            <div style="margin-top: 15px; border-left: 3px solid #10b981; padding-left: 12px;">
                <h4 style="margin: 0 0 8px 0; color: #059669; font-size: 14px;">Sent by industry vertical</h4>
                <table style="width: 100%; border-collapse: collapse;">
                    {industry_rows}
                </table>
            </div>
            """

        send_html = f"""
        <div style="background: #ffffff; border-radius: 12px; padding: 20px; margin-bottom: 20px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05); border: 1px solid #f1f5f9;">
            <h3 style="margin-top: 0; color: #0f172a; border-bottom: 1px solid #e2e8f0; padding-bottom: 10px; font-size: 16px;">✉️ Send Phase</h3>
            <table style="width: 100%; border-collapse: collapse; font-size: 14px;">
                <tr><td style="padding: 6px 0; color: #64748b;">Recipients in queue:</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #1e293b;">{send_stats.get("queue_size", 0)}</td></tr>
                <tr><td style="padding: 6px 0; color: #64748b;">Emails sent successfully:</td><td style="padding: 6px 0; text-align: right; font-weight: 700; color: #10b981;">{send_stats.get("sent", 0)}</td></tr>
                <tr><td style="padding: 6px 0; color: #64748b;">Send failures:</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #ef4444;">{send_stats.get("failed", 0)}</td></tr>
                <tr><td style="padding: 6px 0; color: #64748b;">Skipped:</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #64748b;">{send_stats.get("skipped", 0)}</td></tr>
            </table>
            {industry_rows}
        </div>
        """

    # Database Summary formatting
    db_html = ""
    if db_summary:
        db_html = f"""
        <div style="background: #ffffff; border-radius: 12px; padding: 20px; margin-bottom: 20px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05); border: 1px solid #f1f5f9;">
            <h3 style="margin-top: 0; color: #0f172a; border-bottom: 1px solid #e2e8f0; padding-bottom: 10px; font-size: 16px;">🗄️ Database Lifetime Totals</h3>
            <table style="width: 100%; border-collapse: collapse; font-size: 14px;">
                <tr><td style="padding: 6px 0; color: #64748b;">Companies stored:</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #1e293b;">{db_summary.get("companies_total", 0)}</td></tr>
                <tr><td style="padding: 6px 0; color: #64748b;">Companies with email:</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #1e293b;">{db_summary.get("companies_with_email", 0)} (Google={db_summary.get("companies_google", 0)}, Dice={db_summary.get("companies_dice", 0)})</td></tr>
                <tr><td style="padding: 6px 0; color: #64748b;">Email addresses on file:</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #1e293b;">{db_summary.get("emails_found", 0)}</td></tr>
                <tr><td style="padding: 6px 0; color: #64748b;">Emails sent (lifetime):</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #10b981;">{db_summary.get("emails_sent", 0)}</td></tr>
                <tr><td style="padding: 6px 0; color: #64748b;">Ready to send (unsent):</td><td style="padding: 6px 0; text-align: right; font-weight: 600; color: #3b82f6;">{unsent}</td></tr>
            </table>
        </div>
        """

    # Full Email wrapper
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>Staffing USA — Run Summary</title>
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
    </head>
    <body style="margin: 0; padding: 0; background-color: #f8fafc; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; -webkit-font-smoothing: antialiased; color: #334155;">
        <div style="max-width: 600px; margin: 40px auto; padding: 0 20px;">
            <!-- Header Card -->
            <div style="background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%); border-radius: 12px; padding: 24px; text-align: center; color: #ffffff; margin-bottom: 20px; box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.1);">
                <h1 style="margin: 0; font-size: 22px; font-weight: 700; letter-spacing: -0.025em;">Staffing USA</h1>
                <p style="margin: 6px 0 0 0; color: #94a3b8; font-size: 13px; font-weight: 500;">CV OUTREACH PIPELINE SUMMARY</p>
                <div style="display: inline-block; margin-top: 14px; background: rgba(255, 255, 255, 0.1); border-radius: 9999px; padding: 4px 12px; font-size: 12px; color: #cbd5e1; font-weight: 600;">
                    📅 {now_str}
                </div>
            </div>

            <!-- Content Cards -->
            {scrape_html}
            {reply_html}
            {send_html}
            {db_html}

            <!-- Footer -->
            <div style="text-align: center; margin-top: 30px; font-size: 12px; color: #94a3b8; line-height: 1.5;">
                This report was generated automatically by the Staffing USA pipeline.<br>
                For questions or support, check your server run logs.
            </div>
        </div>
    </body>
    </html>
    """


def send_summary_report(
    db: StaffingDB,
    *,
    scrape_stats: dict | None = None,
    reply_stats: dict | None = None,
    send_stats: dict | None = None,
    recipient: str = "sandeepjain200019@gmail.com",
) -> bool:
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText
    from email.utils import make_msgid
    import smtplib
    import ssl
    import sys
    sys.path.append(r"/Users/sandeepjain/Downloads/Claudes/Brevo")
    import brevo_tracker
    from .brevo_mail import load_brevo_transport, load_all_brevo_transports, resolve_mail_config_path, send_html_via_brevo

    sender_cfg = load_sender_config()
    method = get_send_method()
    subject = f"Staffing USA - Run Summary Report"

    html = build_summary_report_html(
        db,
        scrape_stats=scrape_stats,
        reply_stats=reply_stats,
        send_stats=send_stats,
    )

    if method == "brevo_api":
        try:
            transport = load_brevo_transport(sender_cfg)
            send_html_via_brevo(
                recipient=recipient,
                subject=subject,
                html_content=html,
                sender_name=transport["sender_name"],
                sender_email=transport["sender_email"],
                api_key=transport["api_key"],
            )
            logger.info("Sent summary report email to %s via Brevo API.", recipient)
            return True
        except Exception as exc:
            logger.error("Failed to send summary report via Brevo: %s", exc)
            return False
    else:
        try:
            profiles, passwords = load_smtp_profiles()
            if not profiles:
                logger.error("No SMTP profiles loaded for summary report")
                return False
            profile = profiles[0]
            from_email = profile["email"]
            password = passwords[from_email]

            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = from_email
            msg["To"] = recipient
            msg["Message-ID"] = make_msgid()
            msg.attach(MIMEText(html, "html", "utf-8"))

            ctx = ssl.create_default_context()
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ctx) as server:
                server.login(from_email, password)
                server.send_message(msg)
            logger.info("Sent summary report email to %s via Gmail SMTP.", recipient)
            return True
        except Exception as exc:
            logger.error("Failed to send summary report via Gmail SMTP: %s", exc)
            return False

