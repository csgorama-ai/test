"""Brevo API helpers — sender verification and delivery log audit."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

_BREVO_FAILURE_EVENTS = frozenset(
    {"blocked", "error", "hardbounce", "hard_bounce", "invalid", "invalid_email", "rejected"}
)


def _brevo_get(api_key: str, path: str, *, params: dict | None = None) -> dict:
    query = urllib.parse.urlencode(params or {}, safe="@<>")
    url = f"https://api.brevo.com{path}"
    if query:
        url = f"{url}?{query}"
    req = urllib.request.Request(
        url,
        headers={"api-key": api_key, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Brevo API error {error.code} for {path}: {body}") from error


def brevo_transport_from_config(config: dict) -> dict:
    brevo = dict(config.get("brevo") or {})
    api_key = (brevo.get("api_key") or "").strip()
    if not api_key or api_key.startswith("YOUR_"):
        raise ValueError("Set brevo.api_key in mail_config.json")

    sender = dict(brevo.get("sender") or {})
    sender_email = (sender.get("email") or "").strip()
    if not sender_email:
        raise ValueError("Set brevo.sender.email in mail_config.json")

    sender_name = (sender.get("name") or "").strip() or sender_email
    return {
        "api_key": api_key,
        "sender_name": sender_name,
        "sender_email": sender_email,
    }


def list_brevo_verified_senders(api_key: str) -> list[dict]:
    data = _brevo_get(api_key, "/v3/senders")
    verified: list[dict] = []
    for item in data.get("senders") or []:
        email = (item.get("email") or "").strip().lower()
        if not email or item.get("active") is False:
            continue
        verified.append({"email": email, "name": (item.get("name") or "").strip()})
    return verified


def ensure_brevo_sender_verified(transport: dict) -> None:
    api_key = transport["api_key"]
    sender_email = transport["sender_email"].strip().lower()
    verified_emails = {item["email"] for item in list_brevo_verified_senders(api_key)}
    if sender_email in verified_emails:
        return
    sample = ", ".join(sorted(verified_emails)[:5]) or "(none)"
    raise ValueError(
        f"brevo.sender.email '{transport['sender_email']}' is not verified on this Brevo account. "
        f"Verified senders: {sample}."
    )


def lookup_transac_email(api_key: str, message_id: str) -> dict | None:
    message_id = (message_id or "").strip()
    if not message_id:
        return None
    data = _brevo_get(
        api_key,
        "/v3/smtp/emails",
        params={"messageId": message_id, "sort": "desc", "limit": 1},
    )
    rows = data.get("transactionalEmails") or []
    return rows[0] if rows else None


def fetch_transac_email_events(api_key: str, uuid: str) -> list[dict]:
    data = _brevo_get(api_key, f"/v3/smtp/emails/{urllib.parse.quote(uuid, safe='')}")
    return list(data.get("events") or [])


def classify_brevo_delivery(events: list[dict]) -> tuple[str, str]:
    if not events:
        return "pending", "no events yet"

    names: list[str] = []
    details: list[str] = []
    for event in events:
        name = (event.get("name") or event.get("event") or "").strip().lower()
        if name:
            names.append(name)
        for key in ("reason", "message", "description"):
            text = (event.get(key) or "").strip()
            if text:
                details.append(text)

    if any(name in _BREVO_FAILURE_EVENTS for name in names):
        return "failed", "; ".join(details[:2]) or ", ".join(names)
    if any(name in {"delivered", "opened", "clicks", "click"} for name in names):
        return "delivered", ", ".join(names)
    return "pending", ", ".join(names) or "awaiting delivery events"


def audit_brevo_message(api_key: str, message_id: str) -> dict:
    row = lookup_transac_email(api_key, message_id)
    if not row:
        return {"message_id": message_id, "status": "unknown", "detail": "not found in Brevo logs"}
    uuid = (row.get("uuid") or "").strip()
    if not uuid:
        return {"message_id": message_id, "status": "unknown", "detail": "missing uuid in Brevo list row"}
    events = fetch_transac_email_events(api_key, uuid)
    status, detail = classify_brevo_delivery(events)
    return {
        "message_id": message_id,
        "uuid": uuid,
        "recipient": (row.get("email") or "").strip(),
        "status": status,
        "detail": detail,
    }
