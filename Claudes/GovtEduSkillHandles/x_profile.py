"""Public profile details of an X account from its logged-out page (https://x.com/<handle>).

x.com renders the profile for logged-out visitors with the account data embedded in the
page (the same details anyone sees without logging in): name, bio, location, website,
bio links, followers / following / posts, joined date, verification (X grey badge =
"Government"), affiliate label, protected, picture shape (Square = organisation).
No login and no X API.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from multi_search import USER_AGENT

_STR = r'"((?:[^"\\]|\\.)*)"'
# '$username\x00_profile\x00EduMinOfIndia",u:1792081783133,s:"success",l:$R[7]={...userByScreenNameQuery'
_PROFILE_BLOCK_RE = re.compile(
    r'\$username[\x00 ]_profile[\x00 ]([A-Za-z0-9_]+)",u:\d+,s:"(\w+)",l:(.*?)userByScreenNameQuery', re.S
)
_GQL_BLOCK_RE = re.compile(r"user_result_by_screen_name:(.*?)(?:GraphQLRequestStream\.Started|$)", re.S)
_WEBSITE_RE = re.compile(
    r"\burl:\$R\[\d+\]=\{urls:\$R\[\d+\]=\[\$R\[\d+\]=\{display_url:" + _STR + r",expanded_url:" + _STR
)
_EXPANDED_URL_RE = re.compile(r"expanded_url:" + _STR)


class XRateLimited(Exception):
    """x.com answered 429 — pause before the next profile."""


def _js_string(raw: str) -> str:
    text = re.sub(r"\\x([0-9a-fA-F]{2})", r"\\u00\1", raw)
    try:
        return json.loads(f'"{text}"')
    except ValueError:
        return raw


def _field(block: str, key: str) -> Any:
    """String / int / bool value of 'key:' in the embedded page data, else None."""
    m = re.search(rf"(?<![\w$]){key}:(?:{_STR}|(-?\d+)\b|!([01])|(true|false))", block or "")
    if not m:
        return None
    if m.group(1) is not None:
        return _js_string(m.group(1))
    if m.group(2) is not None:
        return int(m.group(2))
    if m.group(3) is not None:
        return m.group(3) == "0"
    return m.group(4) == "true"


def _date(ms: Optional[int]) -> Optional[str]:
    if not ms:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


def parse_profile(html: str) -> Optional[dict[str, Any]]:
    """Profile fields from a logged-out x.com profile page, or None when the page has none."""
    m = _PROFILE_BLOCK_RE.search(html or "")
    if not m:
        return None
    block = m.group(3)
    g = _GQL_BLOCK_RE.search(html)
    gql = g.group(1) if g else ""
    site = _WEBSITE_RE.search(gql)
    website = _js_string(site.group(2)) if site else ""
    bio_part = gql[gql.find("profile_bio:"): gql.find("profile_image_shape")] if "profile_bio:" in gql else ""
    bio_links = [u for u in (_js_string(x) for x in _EXPANDED_URL_RE.findall(bio_part)) if u != website]
    status = _field(block, "profileStatus") or m.group(2)
    return {
        "screen_name": _field(block, "screenName") or m.group(1),
        "name": _field(block, "name"),
        "description": _field(block, "description"),
        "location": _field(block, "location"),
        "website": website or None,
        "bio_links": "; ".join(dict.fromkeys(bio_links)) or None,
        "followers": _field(block, "followers"),
        "following": _field(block, "following"),
        "posts": _field(block, "tweets"),
        "joined": _date(_field(block, "createdAtMs")),
        "verified_type": _field(gql, "verified_type"),
        "is_blue_verified": int(bool(_field(gql, "is_blue_verified"))),
        "is_protected": int(bool(_field(gql, "protected"))),
        "image_shape": _field(gql, "profile_image_shape"),
        "affiliate_label": _field(block, "affiliateLabelDescription"),
        "avatar_url": _field(block, "avatarUrl"),
        "banner_url": _field(block, "bannerUrl"),
        "rest_id": _field(block, "restId"),
        "status": "ok" if status == "Available" and not _field(block, "isUnavailable") else str(status).lower(),
    }


def fetch_profile(client: httpx.Client, handle: str, timeout: float = 20.0) -> dict[str, Any]:
    """{'status': ok | not_found | <x status> | failed, ...profile fields, 'error'}."""
    try:
        resp = client.get(f"https://x.com/{handle}", timeout=timeout, follow_redirects=True)
    except httpx.HTTPError as exc:
        return {"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:300]}
    if resp.status_code == 429:
        raise XRateLimited(f"x.com HTTP 429 for @{handle}")
    if resp.status_code == 404:
        return {"status": "not_found"}
    if resp.status_code != 200:
        return {"status": "failed", "error": f"HTTP {resp.status_code}"}
    profile = parse_profile(resp.text)
    if profile is None:
        return {"status": "failed", "error": "no profile data in page"}
    return profile


def new_client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"})
