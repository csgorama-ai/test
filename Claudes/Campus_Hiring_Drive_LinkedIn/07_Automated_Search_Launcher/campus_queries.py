"""Campus hiring / TPO Google search cards for Script 7.

One phrase per card — no OR lists (Google soft-blocks long OR queries).
"""

from __future__ import annotations

from urllib.parse import quote_plus

# (card name, Google query body without after:/before:)
CAMPUS_CARDS: list[tuple[str, str]] = [
    (
        "Campus Hiring Drive | Connecting with Colleges",
        'site:linkedin.com/posts/ "CAMPUS HIRING DRIVE"',
    ),
    (
        "Campus Placement Drive Opportunity",
        'site:linkedin.com/posts/ "Campus Placement Drive Opportunity"',
    ),
    (
        "Hiring Through Campus Placements",
        'site:linkedin.com/posts/ "Hiring Through Campus Placements"',
    ),
    (
        "Campus Hiring Drive 2026-2027 | TPOs & TPCs",
        'site:linkedin.com/posts/ "Campus Hiring Drive 2026"',
    ),
    (
        "Campus Hiring Drive 2027",
        'site:linkedin.com/posts/ "Campus Hiring Drive 2027"',
    ),
    # Extra phrases from the same post style (still one phrase each — no OR)
    (
        "Calling All TPOs",
        'site:linkedin.com/posts/ "Calling All TPOs"',
    ),
    (
        "Connecting with Colleges",
        'site:linkedin.com/posts/ "CONNECTING WITH COLLEGES"',
    ),
    (
        "We're Hiring Through Campus Placements",
        'site:linkedin.com/posts/ "We\'re Hiring Through Campus Placements"',
    ),
]


def build_search_url(card_name: str, after: str, before: str) -> str:
    body = next((q for name, q in CAMPUS_CARDS if name == card_name), None)
    if body is None:
        body = f'site:linkedin.com/posts/ "{card_name}"'
    query = f"{body} after:{after} before:{before}"
    return "https://www.google.com/search?q=" + quote_plus(query)
