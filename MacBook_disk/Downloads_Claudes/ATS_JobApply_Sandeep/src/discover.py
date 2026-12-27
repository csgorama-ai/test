"""Search-ish discovery for one open job URL per ATS (no LinkedIn scrapes)."""

from __future__ import annotations

import json
import re
import urllib.request
from typing import Any
from urllib.parse import quote

UA = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json,text/html,*/*",
}


def _get(url: str, timeout: int = 25) -> tuple[int | None, str]:
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001 — discovery best-effort
        return None, str(exc)


def discover_greenhouse() -> dict[str, Any]:
    """Public Greenhouse board API — prefer a simpler board for feasibility tests."""
    # Asana/Airtable often have lighter custom-question sets than GitLab.
    boards = ("asana", "airtable", "gitlab")
    job = None
    board_used = None
    last_err = ""
    for board in boards:
        status, body = _get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=false")
        if status != 200:
            last_err = body[:120]
            continue
        data = json.loads(body)
        jobs = data.get("jobs") or []
        if jobs:
            job = jobs[0]
            board_used = board
            break
    if not job:
        raise RuntimeError(f"No Greenhouse jobs found ({last_err})")
    # Always use Greenhouse-hosted board URL (company career sites often wrap/break submit).
    jid = str(job.get("id"))
    board = board_used or "unknown"
    apply_url = f"https://boards.greenhouse.io/{board}/jobs/{jid}"
    return {
        "ats": "greenhouse",
        "title": job.get("title"),
        "job_id": jid,
        "board": board,
        "url": apply_url,
        "absolute_url": job.get("absolute_url"),
        "source": "boards-api.greenhouse.io",
    }


def discover_lever() -> dict[str, Any]:
    """Pick a reachable Lever posting. Note: sampled public boards commonly embed hCaptcha."""
    boards = ("slate", "gemcareers", "policyme", "Onehouse", "flowlife", "spotify")
    last_err = ""
    for board in boards:
        status, body = _get(f"https://api.lever.co/v0/postings/{board}?mode=json")
        if status != 200:
            last_err = body[:120]
            continue
        jobs = json.loads(body)
        if not jobs:
            continue
        # Prefer a simpler-looking posting if possible; else first
        job = jobs[0]
        apply_url = (job.get("hostedUrl") or "") + "/apply"
        # Probe captcha markers (best-effort)
        st2, html = _get(apply_url)
        low = (html or "").lower() if st2 == 200 else ""
        return {
            "ats": "lever",
            "title": job.get("text") or job.get("title"),
            "job_id": job.get("id"),
            "board": board,
            "url": apply_url,
            "source": "api.lever.co",
            "captcha_probe": {
                "hcaptcha": "h-captcha" in low or "hcaptcha" in low,
                "recaptcha": "g-recaptcha" in low or "google.com/recaptcha" in low,
                "http_status": st2,
            },
        }
    raise RuntimeError(f"No Lever jobs found ({last_err})")


def discover_ashby() -> dict[str, Any]:
    boards = ("Fieldguide", "meow", "rundoo", "zapier", "webflow", "linear")
    last = ""
    for board in boards:
        status, body = _get(f"https://api.ashbyhq.com/posting-api/job-board/{board}")
        if status != 200:
            last = body[:120]
            continue
        jobs = (json.loads(body).get("jobs") or [])
        job = next((j for j in jobs if j.get("applyUrl") or j.get("jobUrl")), None)
        if not job:
            continue
        url = job.get("applyUrl") or job.get("jobUrl")
        st2, html = _get(url)
        low = (html or "").lower() if st2 == 200 else ""
        return {
            "ats": "ashby",
            "title": job.get("title"),
            "job_id": job.get("id"),
            "board": board,
            "url": url,
            "source": "api.ashbyhq.com",
            "captcha_probe": {
                "recaptcha": "recaptcha" in low,
                "hcaptcha": "hcaptcha" in low or "h-captcha" in low,
                "turnstile": "turnstile" in low,
                "http_status": st2,
            },
        }
    raise RuntimeError(f"No Ashby jobs found ({last})")


def discover_workday() -> dict[str, Any]:
    """Use a known public Workday posting (search fallback is brittle / rate-limited)."""
    # Prefer HPE — create-account form had no captcha iframe in probe.
    candidates = [
        {
            "title": "Software Engineer",
            "url": "https://hpe.wd5.myworkdayjobs.com/en-US/ACJobSite/job/Software-Engineer_1215279",
            "job_id": "Software-Engineer_1215279",
        },
        {
            "title": "Software Engineer",
            "url": "https://web.wd1.myworkdayjobs.com/en-US/ExternalCareerSite/job/Software-Engineer_R15216",
            "job_id": "R15216",
        },
        {
            "title": "Software Engineer",
            "url": "https://amat.wd1.myworkdayjobs.com/en-US/External/job/Software-Engineer_R2629330",
            "job_id": "R2629330",
        },
    ]
    # Always return HPE first when reachable; otherwise fall through.
    for c in candidates:
        status, body = _get(c["url"])
        # Workday often returns tiny JSON shell for SPA — treat non-429 as usable
        if status and status < 400:
            low = (body or "").lower()
            return {
                "ats": "workday",
                "title": c["title"],
                "job_id": c["job_id"],
                "url": c["url"],
                "source": "seeded-public-workday",
                "http_status": status,
                "body_len": len(body or ""),
                "captcha_probe": {
                    "recaptcha": "recaptcha" in low,
                    "hcaptcha": "hcaptcha" in low or "h-captcha" in low,
                    "turnstile": "turnstile" in low,
                },
            }
    # Last resort: still try HPE applyManually even if HEAD/GET probe failed
    c = candidates[0]
    return {
        "ats": "workday",
        "title": c["title"],
        "job_id": c["job_id"],
        "url": c["url"],
        "source": "seeded-public-workday-forced",
        "http_status": None,
        "captcha_probe": {},
    }


def discover_all() -> list[dict[str, Any]]:
    out = []
    for fn in (discover_greenhouse, discover_lever, discover_ashby, discover_workday):
        try:
            out.append(fn())
        except Exception as exc:  # noqa: BLE001
            out.append({"ats": fn.__name__.replace("discover_", ""), "error": str(exc)})
    return out


# silence unused import warning helpers for future DDG HTML discovery
def _duckduckgo_html(query: str) -> str:
    url = f"https://html.duckduckgo.com/html/?q={quote(query)}"
    _, body = _get(url)
    return body
