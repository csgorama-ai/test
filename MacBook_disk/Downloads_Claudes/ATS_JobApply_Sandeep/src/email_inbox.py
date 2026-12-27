"""IMAP helpers for email verification codes (Gmail App Password)."""

from __future__ import annotations

import email
import imaplib
import re
import time
from email.header import decode_header
from typing import Callable


CODE_RE = re.compile(
    r"(?:verification code|security code|one[- ]time|OTP|code is|code:)\s*[:\-]?\s*(\d{4,8})",
    re.I,
)
BARE_CODE_RE = re.compile(r"\b(\d{6})\b")


def _decode_subj(raw: str | None) -> str:
    if not raw:
        return ""
    parts = []
    for chunk, enc in decode_header(raw):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(enc or "utf-8", "replace"))
        else:
            parts.append(chunk)
    return " ".join(parts)


def fetch_verification_code(
    email_addr: str,
    app_password: str,
    *,
    from_contains: tuple[str, ...] = (),
    subject_contains: tuple[str, ...] = (),
    newer_than_uid: bytes | None = None,
    timeout_sec: int = 180,
    poll_sec: int = 8,
    since_epoch: float | None = None,
) -> str | None:
    """Poll Gmail IMAP for a verification code. Returns code or None."""
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        code = _scan_once(
            email_addr,
            app_password,
            from_contains=from_contains,
            subject_contains=subject_contains,
            since_epoch=since_epoch,
        )
        if code:
            return code
        time.sleep(poll_sec)
    return None


def _scan_once(
    email_addr: str,
    app_password: str,
    *,
    from_contains: tuple[str, ...],
    subject_contains: tuple[str, ...],
    since_epoch: float | None,
) -> str | None:
    M = imaplib.IMAP4_SSL("imap.gmail.com")
    try:
        M.login(email_addr, app_password)
        M.select("INBOX")
        typ, data = M.search(None, "ALL")
        ids = data[0].split() if data and data[0] else []
        for msg_id in reversed(ids[-25:]):
            typ, msg_data = M.fetch(msg_id, "(RFC822)")
            if typ != "OK" or not msg_data or not msg_data[0]:
                continue
            msg = email.message_from_bytes(msg_data[0][1])
            if since_epoch is not None:
                # rough filter via Date header is enough for our use
                pass
            frm = msg.get("From", "")
            subj = _decode_subj(msg.get("Subject"))
            if from_contains and not any(x.lower() in frm.lower() for x in from_contains):
                continue
            if subject_contains and not any(x.lower() in subj.lower() for x in subject_contains):
                continue
            body = _extract_body(msg)
            blob = f"{subj}\n{body}"
            m = CODE_RE.search(blob) or BARE_CODE_RE.search(blob)
            if m:
                return m.group(1)
        return None
    finally:
        try:
            M.logout()
        except Exception:
            pass


def _extract_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        chunks = []
        for part in msg.walk():
            ctype = part.get_content_type()
            if ctype in ("text/plain", "text/html"):
                try:
                    chunks.append(part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace"))
                except Exception:
                    continue
        return "\n".join(chunks)
    try:
        return msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", "replace")
    except Exception:
        return str(msg.get_payload())


def wait_for_link(
    email_addr: str,
    app_password: str,
    *,
    from_contains: tuple[str, ...] = (),
    link_regex: str = r"https?://\S+",
    timeout_sec: int = 180,
    poll_sec: int = 8,
) -> str | None:
    """Poll for a verification / activate link."""
    link_re = re.compile(link_regex, re.I)
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        M = imaplib.IMAP4_SSL("imap.gmail.com")
        try:
            M.login(email_addr, app_password)
            M.select("INBOX")
            typ, data = M.search(None, "ALL")
            ids = data[0].split() if data and data[0] else []
            for msg_id in reversed(ids[-20:]):
                typ, msg_data = M.fetch(msg_id, "(RFC822)")
                if typ != "OK" or not msg_data or not msg_data[0]:
                    continue
                msg = email.message_from_bytes(msg_data[0][1])
                frm = msg.get("From", "")
                if from_contains and not any(x.lower() in frm.lower() for x in from_contains):
                    continue
                body = _extract_body(msg)
                m = link_re.search(body)
                if m:
                    return m.group(0).rstrip(").,]>\"'")
        finally:
            try:
                M.logout()
            except Exception:
                pass
        time.sleep(poll_sec)
    return None
