"""Human-speed pacing for every ATS script (user rule 2026-12-09: "whenever there is network activity it
should be human speed, not machine speed"). Values come from config/settings.json "human_pace" so they
can be tuned in one place:

  between_jobs   seconds between two job applications            (default 60-150)
  between_pages  seconds between two page loads / API reads       (default 6-15)
  between_steps  seconds after each form step / Next click         (default 3-7)
  think          short pause before a click or a field             (default 0.6-1.8)
  type_delay_ms  per-keystroke delay when typing                   (default 60-140)
  signins_per_hour   max sign-in / sign-up / code requests per site per hour (default 4)

Block pages ("too many attempts", 429, ...): check_block(text, site) records the site and raises
SiteBlocked; signin_allowed()/site_blocked() then refuse that site for 45 minutes (data/site_blocks.json).

Use: from shared.human import pause, think, type_text, signin_allowed, check_block, SiteBlocked
"""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

ATS = Path(__file__).resolve().parents[1]
DEFAULTS = {"between_jobs": [60, 150], "between_pages": [6, 15], "between_steps": [3, 7],
            "think": [0.6, 1.8], "type_delay_ms": [60, 140], "signins_per_hour": 4}
_LOG = ATS / "data" / "signin_log.json"


def _cfg() -> dict:
    try:
        s = json.loads((ATS / "config" / "settings.json").read_text(encoding="utf-8"))
        return {**DEFAULTS, **(s.get("human_pace") or {})}
    except Exception:
        return dict(DEFAULTS)


def pause(kind: str = "between_pages", log=None) -> float:
    lo, hi = _cfg().get(kind, DEFAULTS["between_pages"])
    secs = random.uniform(lo, hi)
    if log and secs >= 10:
        log(f"  (human pace: waiting {secs:.0f}s)")
    time.sleep(secs)
    return secs


def think():
    lo, hi = _cfg()["think"]
    time.sleep(random.uniform(lo, hi))


def type_text(locator, text: str):
    """Type like a person: clear, then key by key with a random delay."""
    lo, hi = _cfg()["type_delay_ms"]
    locator.click()
    locator.fill("")
    locator.press_sequentially(text, delay=random.uniform(lo, hi))


import re

BLOCK_RE = re.compile(r"too many (attempts|requests)|rate.?limit|unusual traffic|temporarily blocked|"
                      r"access denied|try again later|\b429\b|are you a robot|automated (queries|requests)", re.I)
_BLOCKS = ATS / "data" / "site_blocks.json"
BLOCK_MINUTES = 45


class SiteBlocked(Exception):
    """The site showed a block / rate-limit page: stop all activity to it for BLOCK_MINUTES."""


def _blocks() -> dict:
    try:
        return json.loads(_BLOCKS.read_text(encoding="utf-8")) if _BLOCKS.exists() else {}
    except Exception:
        return {}


def site_blocked(site: str) -> float:
    """Minutes left of a recorded block for this site (0 = not blocked).
    An entry is either the time a block page was seen (blocked BLOCK_MINUTES from then) or
    {"until": ts, "why": ...} for a longer pause set by hand (pause_site)."""
    t = _blocks().get(site)
    if isinstance(t, dict):
        return max(0.0, (t.get("until", 0) - time.time()) / 60)
    return max(0.0, (t + BLOCK_MINUTES * 60 - time.time()) / 60) if t else 0.0


def pause_site(site: str, hours: float, why: str = ""):
    """No activity at all to this site for `hours` (user decision, e.g. after repeated blocks)."""
    d = _blocks()
    d[site] = {"until": time.time() + hours * 3600, "why": why,
               "set": time.strftime("%Y-%m-%d %H:%M")}
    _BLOCKS.parent.mkdir(exist_ok=True)
    _BLOCKS.write_text(json.dumps(d), encoding="utf-8")


def check_block(text: str, site: str, log=None):
    """Call with page text / HTTP error text. On a block page: record it and raise SiteBlocked."""
    m = BLOCK_RE.search(text or "")
    if m:
        d = _blocks()
        d[site] = time.time()
        _BLOCKS.parent.mkdir(exist_ok=True)
        _BLOCKS.write_text(json.dumps(d), encoding="utf-8")
        if log:
            log(f"  BLOCKED by {site} ({m.group(0)!r}) - stopping all activity to it for {BLOCK_MINUTES} min")
        raise SiteBlocked(f"{site}: {m.group(0)}")


def signin_allowed(site: str, log=None) -> bool:
    """At most N sign-in / sign-up / one-time-code requests per site per hour; waits when the limit is
    reached (returns False only if the wait would exceed 20 minutes). Always False while the site is
    blocked (check_block)."""
    if site_blocked(site):
        if log:
            log(f"  (site {site} blocked {site_blocked(site):.0f} more min - no sign-in)")
        return False
    limit = int(_cfg()["signins_per_hour"])
    try:
        d = json.loads(_LOG.read_text(encoding="utf-8")) if _LOG.exists() else {}
    except Exception:
        d = {}
    now = time.time()
    recent = [t for t in d.get(site, []) if now - t < 3600]
    if len(recent) >= limit:
        wait = 3600 - (now - min(recent)) + 5
        if wait > 1200:
            if log:
                log(f"  (human pace: {len(recent)} sign-ins to {site} in the last hour - skipping for now)")
            return False
        if log:
            log(f"  (human pace: sign-in limit for {site}, waiting {wait:.0f}s)")
        time.sleep(wait)
        recent = [t for t in recent if time.time() - t < 3600]
    recent.append(time.time())
    d[site] = recent
    _LOG.parent.mkdir(exist_ok=True)
    _LOG.write_text(json.dumps(d), encoding="utf-8")
    return True
