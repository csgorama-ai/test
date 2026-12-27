# ntfy_notifier.py
# Shared push-notification helper for Mac Claudes automation scripts.
# Uses ntfy.sh — zero dependencies beyond the Python standard library.
#
# Mobile setup:
#   Android / iOS: install the free "ntfy" app → Subscribe → topic: sandeep-macbook-claudes
#   Web:           https://ntfy.sh/sandeep-macbook-claudes
#
# Usage from any script:
#   from ntfy_notifier import notify, notify_start, notify_progress, notify_done, notify_error
#
#   notify_start("LinkedIn Hiring Post Emailer")
#   notify_progress("LinkedIn Hiring Post Emailer", "3 of 10 profiles scanned")
#   notify_done("LinkedIn Hiring Post Emailer", "3 emails sent")
#   notify_error("LinkedIn Hiring Post Emailer", "Firefox could not connect")

import json
import os
import socket
import ssl
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path

# Bypass SSL verification for ntfy.sh only — Python's cert store may be stale
# and ntfy.sh is a well-known public push-notification server (no secrets sent).
_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE

# ── Configuration (MacBook; override via Claudes/ntfy/ntfy_config.json when present) ──
NTFY_SERVER = "https://ntfy.sh"
NTFY_TOPIC = "sandeep-macbook-claudes"
NTFY_TOKEN = ""   # leave blank for public topic; set to your token for private topics
DEVICE_LABEL = "MacBook"
TIMEOUT = 8    # seconds — short so a network failure never blocks a script

def _load_mac_ntfy_config():
    """Prefer shared Mac Claudes ntfy config when available."""
    candidates = [
        Path(__file__).resolve().parents[2] / "ntfy" / "ntfy_config.json",  # .../Claudes/ntfy/
        Path(os.path.expanduser("~/Downloads/Claudes/ntfy/ntfy_config.json")),
    ]
    for path in candidates:
        try:
            if path.is_file():
                return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return {}

_cfg = _load_mac_ntfy_config()
if _cfg:
    NTFY_SERVER = (_cfg.get("server") or NTFY_SERVER).rstrip("/")
    NTFY_TOPIC = (_cfg.get("topic") or NTFY_TOPIC).strip() or NTFY_TOPIC
    NTFY_TOKEN = (_cfg.get("token") or NTFY_TOKEN).strip()
    DEVICE_LABEL = (_cfg.get("device_label") or DEVICE_LABEL).strip() or DEVICE_LABEL

# Priority levels understood by ntfy
PRIORITY_LOW     = "low"
PRIORITY_DEFAULT = "default"
PRIORITY_HIGH    = "high"
PRIORITY_URGENT  = "urgent"

# Emoji tags understood by ntfy (shown as icon on phone)
TAG_START    = "rocket"
TAG_PROGRESS = "hourglass_flowing_sand"
TAG_DONE     = "white_check_mark"
TAG_ERROR    = "x"
TAG_WARNING  = "warning"
TAG_INFO     = "information_source"


# ── Core send function ────────────────────────────────────────────────────────

def notify(message: str,
           title: str = "MacBook Claudes",
           priority: str = PRIORITY_DEFAULT,
           tags: list[str] | None = None) -> bool:
    """
    Send a push notification to the MacBook ntfy topic.
    Returns True on success, False on any network / HTTP error.
    Never raises — a notification failure must never crash a script.
    """
    url = f"{NTFY_SERVER}/{NTFY_TOPIC}"
    device = DEVICE_LABEL or socket.gethostname().split(".")[0]
    body = (message or "").strip()
    stamp = f"{device} · {datetime.now():%Y-%m-%d %H:%M}"
    body = f"{body}\n\n{stamp}" if body else stamp
    headers = {
        "Title":    title.encode("utf-8"),
        "Priority": priority.encode("utf-8"),
    }
    if tags:
        headers["Tags"] = ",".join(tags).encode("utf-8")
    if NTFY_TOKEN:
        headers["Authorization"] = f"Bearer {NTFY_TOKEN}".encode("utf-8")

    def _post(t=None, b=None):
        h = dict(headers)
        if t:
            h["Title"] = t.encode("utf-8")
        req = urllib.request.Request(url, data=(b or body).encode("utf-8"), headers=h, method="POST")
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_SSL_CTX) as resp:
            return resp.status == 200
    try:   # shared gate (user 2026-12-11): conclusions only, one ntfy per 30 min across all scripts, rest -> email
        import sys as _s
        if "/Volumes/Seagate/Claudes/shared" not in _s.path:
            _s.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import gate_send
        return gate_send(title, body, _post)
    except ImportError:
        pass
    try:
        return _post()
    except Exception as e:
        # Silently swallow — never let a notification failure affect the script
        try:
            print(f"  [ntfy] Notification failed (non-fatal): {e}")
        except Exception:
            pass
        return False


# ── Convenience wrappers ──────────────────────────────────────────────────────

def notify_start(script_name: str, detail: str = "") -> bool:
    """Call once when a script/cycle begins."""
    msg = f"{script_name} started" + (f" — {detail}" if detail else "")
    return notify(msg, title=f"▶ {script_name} (MacBook)", priority=PRIORITY_DEFAULT, tags=[TAG_START])


def notify_progress(script_name: str, detail: str) -> bool:
    """Call for intermittent progress updates during a long run."""
    return notify(detail, title=f"⏳ {script_name} (MacBook)", priority=PRIORITY_LOW, tags=[TAG_PROGRESS])


def notify_done(script_name: str, summary: str = "") -> bool:
    """Call when a script/cycle completes successfully."""
    msg = summary or f"{script_name} finished"
    return notify(msg, title=f"✅ {script_name} (MacBook)", priority=PRIORITY_DEFAULT, tags=[TAG_DONE])


def notify_error(script_name: str, error: str) -> bool:
    """Call on errors or failures — delivered at high priority."""
    return notify(error, title=f"❌ {script_name} ERROR (MacBook)", priority=PRIORITY_HIGH, tags=[TAG_ERROR])


def notify_warning(script_name: str, warning: str) -> bool:
    """Call for non-fatal warnings worth knowing about."""
    return notify(warning, title=f"⚠️ {script_name} (MacBook)", priority=PRIORITY_DEFAULT, tags=[TAG_WARNING])
