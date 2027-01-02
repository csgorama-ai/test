"""
Script 8 - Move SingleFile downloads into this project and extract campus contacts to CSV.
NO emails are sent.

SingleFile still saves into the LinkedIn project's 07 downloads folder (unchanged).
This script:
  1. Finds campus-related .html saves there (and any already in inbox/).
  2. Moves them into inbox/, then processed/ after import.
  3. Opens LinkedIn posts in Edge InPrivate to read comments when needed.
  4. Saves each opened LinkedIn post as a SingleFile-style HTML under
     saved_linkedin_posts\\ (so later runs / --rebuild can reuse it without reopening).
  5. Opens and saves each poster / commenter LinkedIn profile under
     saved_linkedin_profiles\\.
  6. Writes csv/campus_contacts_HHMM.csv and csv/campus_posts_HHMM.csv
     (HHMM = time of this run). History is carried forward from the latest prior file.

Needs: Python 3 + selenium.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import os
import re
import shutil
import sys
import time
from datetime import date, datetime
from html import unescape
from pathlib import Path
from urllib.parse import unquote, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from shared.common import LINKEDIN_PROJECT, SINGLEFILE_DOWNLOADS  # noqa: E402

INBOX, PROCESSED = ROOT / "inbox", ROOT / "processed"
CSV_DIR = ROOT / "csv"   # all campus_contacts_*.csv / campus_posts_*.csv live here
# Set for each run by assign_csv_paths() → csv/campus_contacts_HHMM.csv / csv/campus_posts_HHMM.csv
CONTACTS_CSV: Path = CSV_DIR / "campus_contacts.csv"
POSTS_CSV: Path = CSV_DIR / "campus_posts.csv"
TEXT_DIR, BACKUP_DIR = ROOT / "scraped_text", ROOT / "backup"
# One SingleFile-style HTML per LinkedIn post opened by Script 8 (manual check / reuse)
SAVED_POSTS = ROOT / "saved_linkedin_posts"
SAVED_PROFILES = ROOT / "saved_linkedin_profiles"

# Also glance at LinkedIn project root for any LinkedIn-Post*.html that look campus-related
LINKEDIN_ROOT_HTML = LINKEDIN_PROJECT

WAIT_SECONDS = 2.0       # read the post before LinkedIn's login wall matters
PAGE_GAP = (6.0, 15.0)   # 2026-12-21 Mac: seconds between two LinkedIn page loads (was ~2 s on Windows)
MAX_ATTEMPTS = 2         # a failed post is retried on the next run, up to this many attempts
SAME_POST_MS = 10_000    # same author + creation time within 10 s = same post (share vs activity link)

CONTACT_FIELDS = [
    "Record Type", "Name", "College", "Email", "Phone", "Phone 1", "Phone 2", "Phone 3", "Phone Status",
    "Profile URL", "Likely type", "Status", "Notes", "Found in",
    "Extracted on", "Last seen on", "Seen in posts",
    "Poster / Title", "Post URL", "Text", "Source file", "Post IDs", "Saved Profile",
]
POST_FIELDS = [
    "Post ID", "Post URL", "Poster / Title", "Snippet", "Source file",
    "First found on", "Last found on", "Times found",
    "Scrape status", "Attempts", "Scraped on", "Emails", "Phones", "Asks for DM / comment",
    "Saved HTML", "Poster Profile URL", "Saved Profile HTML",
]

FOUND_SNIPPET, FOUND_POST, FOUND_COMMENT = "Google snippet", "Post text", "Comment"

# Used to recognise campus SingleFile saves among mixed LinkedIn-project downloads
CAMPUS_URL_MARKERS = (
    "campus hiring", "campusplacement", "campus placement", "campushiring",
    "connecting with colleges", "hiring through campus", "calling all tpos",
    "training & placement", "training and placement", "placement coordinators",
    "placement drive", '"tpo"', " tpo ", "tpcs", " tpc ",
)


def today() -> str:
    return date.today().isoformat()


def latest_csv(prefix: str) -> Path | None:
    """Newest campus_contacts_*.csv / campus_posts_*.csv under csv\\ (also checks project root for older runs)."""
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    stamped = list(CSV_DIR.glob(f"{prefix}_*.csv")) + list(ROOT.glob(f"{prefix}_*.csv"))
    plain_candidates = [CSV_DIR / f"{prefix}.csv", ROOT / f"{prefix}.csv"]
    candidates = stamped + [p for p in plain_candidates if p.exists()]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def migrate_root_csvs_into_folder() -> int:
    """Move leftover campus_*.csv from the project root into csv\\ (one-time tidy)."""
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    moved = 0
    for path in list(ROOT.glob("campus_contacts*.csv")) + list(ROOT.glob("campus_posts*.csv")):
        if not path.is_file() or path.parent.resolve() == CSV_DIR.resolve():
            continue
        dest = CSV_DIR / path.name
        if dest.exists():
            dest = CSV_DIR / f"{path.stem}__root{path.suffix}"
        try:
            shutil.move(str(path), str(dest))
            print(f"  moved -> csv\\{dest.name}")
            moved += 1
        except OSError as exc:
            print(f"  could not move {path.name}: {exc}")
    for tmp in ROOT.glob("campus_*.tmp"):
        try:
            tmp.unlink()
        except OSError:
            pass
    return moved


def assign_csv_paths() -> str:
    """Use csv/campus_contacts_HHMM.csv / csv/campus_posts_HHMM.csv for this run; seed from latest prior file."""
    global CONTACTS_CSV, POSTS_CSV
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%H%M")
    CONTACTS_CSV = CSV_DIR / f"campus_contacts_{stamp}.csv"
    POSTS_CSV = CSV_DIR / f"campus_posts_{stamp}.csv"
    prev_c, prev_p = latest_csv("campus_contacts"), latest_csv("campus_posts")
    if prev_c and prev_c.resolve() != CONTACTS_CSV.resolve():
        shutil.copy2(prev_c, CONTACTS_CSV)
    if prev_p and prev_p.resolve() != POSTS_CSV.resolve():
        shutil.copy2(prev_p, POSTS_CSV)
    return stamp


def _header_url(path: Path) -> str:
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:2500]
    except OSError:
        return ""
    m = re.search(r"url:\s*(\S+)", head)
    return m.group(1) if m else ""


def looks_campus(path: Path) -> bool:
    """True if the saved page's Google URL (or file name) looks like a campus/TPO search."""
    blob = (_header_url(path) + " " + path.name).lower()
    blob = urllib_unquote(blob)
    return any(m in blob for m in CAMPUS_URL_MARKERS)


def urllib_unquote(s: str) -> str:
    from urllib.parse import unquote_plus
    try:
        return unquote_plus(s)
    except Exception:
        return s


def collect_downloads_into_inbox() -> int:
    """Move campus-related SingleFile HTML from the LinkedIn downloads folder into inbox\\."""
    INBOX.mkdir(parents=True, exist_ok=True)
    sources: list[Path] = []
    if SINGLEFILE_DOWNLOADS.is_dir():
        sources.extend(SINGLEFILE_DOWNLOADS.glob("*.html"))
    if LINKEDIN_ROOT_HTML.is_dir():
        sources.extend(LINKEDIN_ROOT_HTML.glob("LinkedIn-Post*.html"))
    # 2026-12-25 (user): SingleFile on the Mac saves into ~/Downloads - campus pages there are moved in too
    # (looks_campus() below leaves every other download alone)
    mac_dl = Path.home() / "Downloads"
    if mac_dl.is_dir():
        sources.extend(mac_dl.glob("*.html"))
    moved = 0
    for src in sources:
        if not src.is_file() or src.name.startswith("._"):   # 2027-01-01: macOS "._" companion files are no pages
            continue
        if not looks_campus(src):
            continue
        dest = INBOX / src.name
        if dest.exists():
            dest = INBOX / f"{src.stem}__{datetime.now():%Y%m%d-%H%M%S}{src.suffix}"
        try:
            shutil.move(str(src), str(dest))
            print(f"  moved -> inbox\\{dest.name}")
            moved += 1
        except OSError as exc:
            print(f"  could not move {src.name}: {exc}")
    return moved


# =====================================================================================
# Email / phone extraction (copied from the main project so this folder runs on its own)
# =====================================================================================
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
NOISE_EMAILS = {"csgorama@gmail.com", "example@example.com", "email@domain.com"}
NOISE_EMAIL_SUFFIXES = ("@google.com", "@googlemail.com", "@gstatic.com", "@sentry.io")


def extract_emails(text: str) -> list[str]:
    found, seen = [], set()
    for match in EMAIL_RE.findall(text or ""):
        cleaned = match.rstrip(".,;:)")
        cleaned = cleaned.split("?")[0].split("#")[0]
        norm = cleaned.lower()
        if (norm in NOISE_EMAILS or norm.endswith(NOISE_EMAIL_SUFFIXES)
                or norm.endswith((".png", ".jpg")) or norm in seen):
            continue
        seen.add(norm)
        found.append(cleaned)
    return found


URL_RE = re.compile(r"https?://\S+|www\.\S+", re.I)
IN_PHONE_RE = re.compile(r"(?<![\d+])(?:\+91[\s-]?|91[\s-]|0)?([6-9]\d{2}[\s-]?\d{3}[\s-]?\d{4}|[6-9]\d{4}[\s-]?\d{5})(?![\d])")
INTL_PHONE_RE = re.compile(r"(?<![\d])\+(?!91)(\d{1,3})[\s-]?(\d[\d\s-]{6,13}\d)(?![\d])")
# 2026-12-22: landlines - 0755-2345678, 0755 2345678, 022 2345 6789, +91 80 2345 6789 (the STD code is always
# followed by a space or hyphen, so a 0-prefixed mobile is not read as a landline)
LAND_PHONE_RE = re.compile(r"(?<![\d+])(?:\+91[\s-]?|0)([1-9]\d{1,3})[\s-]+(\d{3,4}[\s-]?\d{3,4})(?![\d])")


def extract_phones(text: str) -> list[str]:
    """Indian numbers as plain 10 digits. Other countries as '+code number' (text, so Excel leaves it alone).
    Links are removed first, so LinkedIn post IDs are never read as phone numbers."""
    clean = URL_RE.sub(" ", text or "")
    found: list[str] = []
    spans = []
    for m in LAND_PHONE_RE.finditer(clean):
        area, num = m.group(1), re.sub(r"\D", "", m.group(2))
        if len(area) + len(num) == 10 and len(num) >= 6:
            found.append("0" + area + num)
            spans.append(m.span())
    for m in IN_PHONE_RE.finditer(clean):
        if any(a <= m.start() < b or a < m.end() <= b for a, b in spans):
            continue
        digits = re.sub(r"\D", "", m.group(1))
        if len(digits) == 10:
            found.append(digits)
    for m in INTL_PHONE_RE.finditer(clean):
        digits = re.sub(r"\D", "", m.group(2))
        if 7 <= len(digits) <= 12:
            found.append(f"+{m.group(1)} {digits}")
    return list(dict.fromkeys(found))


def phone_key(phone: str) -> str:
    return re.sub(r"\D", "", phone)


# =====================================================================================
# Reading saved pages (Google results parser copied from the main project)
# =====================================================================================
def clean_html_text(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", unescape(text)).strip()


def parse_google_results(html: str) -> list[dict]:
    pattern = re.compile(
        r"<a[^>]*class=zReHs[^>]*href=(https://www\.linkedin\.com/posts/[^\s>]+)"
        r'[^>]*>.*?<h3[^>]*class="?LC20lb[^">]*"?[^>]*>(.*?)</h3>', re.S)
    results, seen = [], set()
    for m in pattern.finditer(html):
        url = m.group(1).rstrip('"').split("#")[0]
        if url in seen:
            continue
        seen.add(url)
        window = html[m.end(): m.end() + 4000]
        sm = re.search(r'class="?VwiC3b[^">]*"?[^>]*>(.*?)</div>', window, re.S)
        results.append({"url": url, "title": clean_html_text(m.group(2)),
                        "snippet": clean_html_text(sm.group(1)) if sm else ""})
    if not results:   # fallback when Google's markup changes
        snippets = re.findall(r'class="?VwiC3b[^">]*"?[^>]*>(.*?)</div>', html, re.S)
        urls = list(dict.fromkeys(u.split("#")[0] for u in re.findall(r"(https://www\.linkedin\.com/posts/[^\s\"'<>]+)", html)))
        for i, u in enumerate(urls):
            results.append({"url": u, "title": "", "snippet": clean_html_text(snippets[i]) if i < len(snippets) else ""})
    return results


def items_from_file(path: Path) -> list[dict]:
    html = path.read_text(encoding="utf-8", errors="ignore")
    items = parse_google_results(html)
    if items:
        return items
    # Not a Google results page: a single LinkedIn post saved directly
    m = re.search(r"url:\s*(\S+)", html[:2000])
    t = re.search(r"(?is)<title>(.*?)</title>", html)
    body = re.sub(r"(?is)<(script|style|svg|noscript)[^>]*>.*?</\1>", " ", html)
    url = m.group(1) if m else f"file:{path.name}"
    if url.startswith("http") and "linkedin.com/posts/" not in url.lower():
        return []
    return [{"url": url,
             "title": unescape(t.group(1)).strip() if t else path.stem, "snippet": clean_html_text(body)}]


# =====================================================================================
# Post identity (de-duplication of posts)
# =====================================================================================
POST_ID_RE = re.compile(r"/posts/([^/?]+?)-(?:activity|share|ugcPost)-(\d{15,20})")


def post_identity(url: str) -> tuple[str, int] | None:
    """(author handle, creation time in ms) from a LinkedIn post link."""
    m = POST_ID_RE.search(url or "")
    if not m:
        return None
    return m.group(1).split("_")[0].lower(), int(m.group(2)) >> 22


def find_post(posts: dict, url: str) -> str | None:
    """Key of an already-known post: same link, or same author + creation time (share vs activity link)."""
    plain = (url or "").split("?")[0].split("#")[0].rstrip("/").lower()
    ident = post_identity(url)
    for key, p in posts.items():
        if p["Post URL"].split("?")[0].rstrip("/").lower() == plain:
            return key
        other = post_identity(p["Post URL"])
        if ident and other and ident[0] == other[0] and abs(ident[1] - other[1]) <= SAME_POST_MS:
            return key
    return None


def new_post_id(url: str) -> str:
    m = POST_ID_RE.search(url or "")
    return m.group(2) if m else (url or "")[-60:]


# =====================================================================================
# Splitting a post page into the post and its comments (one block per person)
# =====================================================================================
# LinkedIn titles use ASCII or curly apostrophes (' / ’)
POSTER_NAME = re.compile(r"^(.*?)(?:['’]s Post|\s+posted this|\s+on LinkedIn)", re.I)
AI_TITLE_LINE = re.compile(r"^This title was summarized by AI from the post below\.?$", re.I)
NOISE_LINE = re.compile(r"^(Like|Comment|Reply|Share|Send|Report this comment|See more comments|"
                        r"[\d,]+\s+(Reactions?|Comments?|Replies))$", re.I)
TIME_LINE = re.compile(r"^\d+\s?(s|m|h|d|w|mo|y|yr)s?(\s+Edited)?$", re.I)
FOLLOWERS_LINE = re.compile(r"^[\d,]+\s+followers$", re.I)
END_OF_COMMENTS = re.compile(r"^(To view or add a comment, sign in|Explore content categories|More Relevant Posts|"
                             r"Explore topics|Sign in to view more content|Never miss a beat on the app)$", re.I)
TITLE_LIKE_NAME = re.compile(
    r"(?i)#|campus hiring|placement drive|we are (?:hiring|looking)|collaborates with|"
    r"\b(?:opportunity|internship|batch 20)\b|\.{3}$|\u2026$"
)
COLLEGE_IN_NAME = re.compile(
    r"\b(University|College|Institute|Institutions?|Vidyapeeth|Polytechnic|Academy|School)\b", re.I
)
# "Greetings from Acme Private Limited" is a company, not a college
COMPANY_GREETING = re.compile(
    r"(?i)\b(private\s+limited|pvt\.?\s*ltd\.?|ltd\.?|llp|inc\.?|llc|gmbh|solutions|consultan(?:t|cy)|"
    r"technologies|software|services|corp\.?|company)\b"
)
PLACEMENT_OF_RE = re.compile(
    r"(?:Placement Cell|Training\s*(?:and|&)\s*Placement(?:\s+(?:Cell|Department|Division|Office))?|"
    r"Department of Training\s*(?:and|&)\s*Placement|T(?:raining)?\s*&\s*P(?:lacement)?(?:\s+Cell)?)"
    r"\s+(?:of|at)\s+(?:the\s+)?(.{3,120})",
    re.I,
)
# "Department of Training & Placement, PIIT Greater Noida is organizing…"
PLACEMENT_COMMA_RE = re.compile(
    r"(?:Department of\s+)?Training\s*(?:and|&)\s*Placement\s*,\s*(.{3,80}?)(?=\s+is\s+|\s+are\s+|[.\n!]|$)",
    re.I,
)
# "Name's Post" or plural possessive "Prospects' Post"
AUTHOR_POST_LINE = re.compile(r"^(.+?)['’]s? Post$", re.I)


SHARE_MENU_RE = re.compile(r"LinkedIn\s+Facebook\s+(X|Twitter)\b|Report this (comment|post)\s*$", re.I)


def clean_person_name(name: str) -> str:
    """1i: 'Shubhangi Hans' Post' -> 'Shubhangi Hans'; 'HR Srinivasan - Premium MNC Job Consultancy  INDIA l USA'
    -> 'HR Srinivasan' (a long name with a headline after ' - ' / ' | ' / ' l '); double spaces removed."""
    n = re.sub(r"\s+", " ", (name or "")).strip()
    n = re.sub(r"['’]s?\s+Post$", "", n).strip()
    if len(n) > 30:
        for sep in (" - ", " | ", " l ", " – ", ", "):
            if sep in n:
                n = n.split(sep, 1)[0].strip()
                break
    return n[:80]


def poster_name(title: str) -> str:
    m = POSTER_NAME.match(title or "")
    return m.group(1).strip() if m else (title or "").strip()


def name_looks_like_title(name: str) -> bool:
    """True when Name is an AI/Google headline instead of a person or org."""
    n = (name or "").strip()
    if not n:
        return True
    if len(n) > 55:
        return True
    if TITLE_LIKE_NAME.search(n):
        return True
    # Hashtag dump or pipe-separated SEO title
    if n.count("#") >= 2 or " | " in n:
        return True
    return False


def _plausible_author(line: str) -> bool:
    s = (line or "").strip()
    if not s or len(s) < 2 or len(s) > 90:
        return False
    if AI_TITLE_LINE.match(s) or NOISE_LINE.match(s) or TIME_LINE.match(s) or FOLLOWERS_LINE.match(s):
        return False
    if s.lower() in {"linkedin", "sign in", "join now", "get the app", "top content"}:
        return False
    if s.startswith(("http://", "https://", "#")):
        return False
    return True


def author_from_body(body: str, title: str = "") -> str:
    """Real poster name from page text. Handles LinkedIn AI-summarized titles."""
    lines = [l.strip() for l in (body or "").splitlines() if l.strip()]
    for i, l in enumerate(lines):
        if AI_TITLE_LINE.match(l) and i + 1 < len(lines) and _plausible_author(lines[i + 1]):
            return lines[i + 1]
    for l in lines[:40]:
        m = AUTHOR_POST_LINE.match(l)
        if m and _plausible_author(m.group(1)):
            return m.group(1).strip()
    try:
        j = next(i for i, l in enumerate(lines) if l == "Join now")
        rest = lines[j + 1 : j + 12]
        if rest:
            m = AUTHOR_POST_LINE.match(rest[0])
            if m and _plausible_author(m.group(1)):
                return m.group(1).strip()
            # AI headline, note, then author
            if len(rest) >= 3 and AI_TITLE_LINE.match(rest[1]) and _plausible_author(rest[2]):
                return rest[2]
            # "Name's Post" then author (or author then followers/time)
            if len(rest) >= 2:
                m0 = AUTHOR_POST_LINE.match(rest[0])
                if m0 and _plausible_author(rest[1]) and (
                    FOLLOWERS_LINE.match(rest[2]) if len(rest) > 2 else True
                ):
                    # Prefer the short profile name under the "'s Post" chrome line
                    if _plausible_author(rest[1]) and not name_looks_like_title(rest[1]):
                        return rest[1]
                    return m0.group(1).strip()
            if len(rest) >= 2 and _plausible_author(rest[0]) and (
                FOLLOWERS_LINE.match(rest[1]) or TIME_LINE.match(rest[1])
            ):
                return rest[0]
            if len(rest) >= 3 and _plausible_author(rest[0]) and FOLLOWERS_LINE.match(rest[1]) and (
                TIME_LINE.match(rest[2]) or TIME_LINE.match(rest[2].replace(" Edited", ""))
            ):
                return rest[0]
    except StopIteration:
        pass
    return poster_name(title)


def split_blocks(body: str, title: str) -> list[dict]:
    """[{found_in, name, text}] - the post itself, then one block per comment."""
    lines = [l.strip() for l in (body or "").splitlines() if l.strip()]
    cut = next((i for i in range(len(lines) - 1) if lines[i] == "Like" and lines[i + 1] == "Comment"), None)
    if cut is None:
        cut = next((i for i, l in enumerate(lines) if re.fullmatch(r"[\d,]+\s+Comments?", l)), len(lines))
    if cut == len(lines):
        # 2026-12-22 (1a): no "Like / Comment" bar - end the post where the first comment starts (the line before
        # the first comment's time stamp), so phones / emails in comments are never given to the poster
        first_reply = next((i for i in range(len(lines) - 1) if lines[i] == "Like" and lines[i + 1] == "Reply"), None)
        if first_reply:
            t = next((i for i in range(6, first_reply) if TIME_LINE.match(lines[i])), None)
            if t and t - 1 > 3:
                cut = t - 1
    author = clean_person_name(author_from_body("\n".join(lines[:cut]), title))
    blocks = [{"found_in": FOUND_POST, "name": author, "text": "\n".join(lines[:cut])}]

    current: list[str] = []

    def close() -> None:
        rest = [l for l in current]
        while rest and NOISE_LINE.match(rest[0]):
            rest.pop(0)
        if not rest:
            return
        name = rest.pop(0)
        if rest and TIME_LINE.match(rest[0]):
            rest.pop(0)
        text = "\n".join(rest)
        # 2026-12-22 (1d): LinkedIn's share menu ("Copy  LinkedIn  Facebook  X ... Report this comment") is no person
        if name.strip().lower() in ("copy", "copy link") or SHARE_MENU_RE.search(name + "\n" + text):
            return
        blocks.append({"found_in": FOUND_COMMENT, "name": clean_person_name(name), "text": text})

    i = cut
    while i < len(lines):
        if END_OF_COMMENTS.match(lines[i]):
            break
        if lines[i] == "Like" and i + 1 < len(lines) and lines[i + 1] == "Reply":
            close()
            current = []
            i += 2
            continue
        current.append(lines[i])
        i += 1
    close()   # a last comment without its own Like/Reply bar
    return blocks


# =====================================================================================
# "Likely type" (a guess; correct it in Excel if needed)
# =====================================================================================
FREE_MAIL = {"gmail.com", "yahoo.com", "yahoo.co.in", "hotmail.com", "outlook.com", "live.com",
             "rediffmail.com", "icloud.com", "protonmail.com", "ymail.com"}
PLACEMENT_WORDS = re.compile(r"tpo|tnp|t&p|tpc|placement|pcell|cdc|careercell|career\.cell|training|\btap\b|\.tap|ocs|cicell", re.I)
PLACEMENT_WORDS_ACADEMIC = re.compile(PLACEMENT_WORDS.pattern + r"|career|\bplc\b|\.plc", re.I)
ACADEMIC_DOMAIN = re.compile(r"(\.ac\.[a-z]{2,3}$|\.edu(\.[a-z]{2,3})?$|univ|university|institute|"
                             r"\biit|\bnit|\biiit|\biim|\bamity|\blpu\b|vidyapeeth|vidyalaya)", re.I)
STUDENT_LOCAL = re.compile(r"\d{2,}")


def likely_type(email: str, found_in: str, name: str = "", college: str = "", has_phone: bool = True) -> str:
    """Guess contact type from email / where it was found. Prefer email signals over post vs comment."""
    local, _, domain = (email or "").lower().partition("@")
    if email:
        if domain in FREE_MAIL:
            if PLACEMENT_WORDS.search(local):
                return "College - placement cell (personal mail)"
            if found_in in (FOUND_POST, FOUND_SNIPPET) and not college:
                return "Poster (company / agency)"
            return "College - likely (personal mail)"
        if ACADEMIC_DOMAIN.search(domain):
            if PLACEMENT_WORDS_ACADEMIC.search(local):
                return "College - placement cell"
            return "Student" if STUDENT_LOCAL.search(local) else "College - staff"
        if PLACEMENT_WORDS.search(local):
            return "College - placement cell (check domain)"
        if found_in in (FOUND_POST, FOUND_SNIPPET):
            return "Poster (company / agency)"
        return "Company (commented) - check"
    if college or (name and COLLEGE_IN_NAME.search(name)):
        return "College - likely (phone only)" if not email else "College - staff"
    if found_in in (FOUND_POST, FOUND_SNIPPET):
        return "Poster (company / agency)"
    # 2026-12-22 (1f): only a commenter WITH a phone is a likely college contact
    return "College - likely (phone only)" if has_phone else "Commenter (no contact details)"


# =====================================================================================
# College name (from the comment text; a guess - correct it in Excel if needed)
# =====================================================================================
GREET_RE = re.compile(r"greetings\s+(?:of the day\s*!?\s*)?from\s+(?:the\s+)?(.{3,160})", re.I)
INST_RE = re.compile(r"((?:(?:[A-Z][\w&.'()-]*|of|and|&)\s+){0,8}(?:University|College|Institute|Institutions?|Vidyapeeth|"
                     r"Polytechnic|Academy|School)\b(?:\s+of\s+(?:[A-Z&][\w&.'-]*\s*){1,6})?"
                     r"(?:,\s*(?:University\s+[Oo]f\s+[A-Z][a-z]+|[A-Z][a-z]+))?)")
ACRONYM_RE = re.compile(r"\b((?:IIT|NIT|IIIT|IIM)\s+[A-Z][a-z]+)")
CUT_RE = re.compile(
    r"[.!\n|:;]\s|[!\n|]|\s*,\s*(?:I|We)\b|\s(?:We|I|I'm|I am|This is|Our)\s|"
    r"\s(?i:hope|kindly|please|looking|and we|is a|are a)\s|"
    r"\s(?i:is\s+(?:pleased|happy|proud|organizing|hosting|conducting|looking|inviting))\b|"
    r"\s*,\s*(?i:we|i|our|who|which|please|kindly)\b|"
    r"\s(?i:and\s+(?:coordinated|organi[sz]ed|conducted|we|our|would)|would\s+(?:love|like|be)|we\s+would)\b"
)
CELL_WORDS = (r"(?:udaan\s+)?(?:department of training\s*(?:and|&)\s*placement|placements and corporate interface|"
              r"training\s*(?:and|&)\s*placement|career development|corporate relations|placements?)"
              r"\s*(?:cell|department|office|team|centre|center|division|section|wing|unit)?")
PREFIX_RE = re.compile(rf"^(?:the\s+)?{CELL_WORDS}\s*(?:\([^)]*\))?\s*(?:,|of|at|-|–)?\s*(?:the\s+)?", re.I)
SUFFIX_RE = re.compile(rf"[\s,–-]*{CELL_WORDS}$", re.I)
GENERIC = {"university", "college", "institute", "institutions", "school", "academy", "govt", "government"}
OF_WORDS = {"management", "technology", "technologies", "engineering", "science", "sciences", "arts", "commerce",
            "business", "studies", "information", "computer", "applications", "pharmacy", "law", "education",
            "medical", "higher", "learning", "research", "advanced", "professional", "and", "&", "the", "agriculture",
            "architecture", "design", "hotel", "humanities", "social", "economics", "mass", "communication",
            "journalism", "nursing", "dental", "geoinformatics", "planning", "fashion", "physical", "excellence",
            "teachers", "training", "aeronautics", "marine", "mines", "textile", "chemical", "biotechnology"}
COLLEGE_WORD_RE = re.compile(r"\b(universit(y|ies)|college|institut(e|es|ion|ions)|vidyapeeth|vidyapith|polytechnic|"
                             r"school|academy|mahavidyalaya|campus|group of)\b|\b(IIT|NIT|IIIT|IIM|IIEST|AKTU|RGPV)\b", re.I)
DOMAIN_COLLEGE = {"lpu": "Lovely Professional University", "iimshillong": "IIM Shillong",
                  "galgotiasuniversity": "Galgotias University", "amity": "Amity University", "klh": "KL University"}


def _trim_of_part(c: str) -> str:
    """'BGS School of Management Vinayak Banakar' -> 'BGS School of Management': after ' of ' keep the first word
    (often a place: 'University of Lucknow') and then only words that belong in an institution's name."""
    m = re.search(r"\b(?:University|College|Institute|Institutions?|School|Academy|Group)\s+of\s+", c)
    if not m:
        return c
    head, tail = c[:m.end()], c[m.end():].split(" ")
    keep = []
    for i, w in enumerate(tail):
        bare = re.sub(r"[^\w&]", "", w).lower()
        if i == 0 or bare in OF_WORDS or w.startswith("(") or re.fullmatch(r"[A-Z]{2,6}\)?,?", w):
            keep.append(w)
            if w.endswith(","):                      # 'Technology,' then a place name: keep one more word
                continue
        elif keep and keep[-1].endswith(","):
            keep.append(w)
            break
        else:
            break
    return (head + " ".join(keep)).strip()


def clean_college(raw: str) -> str:
    raw = re.sub(r",(?=[A-Za-z])", ", ", raw or "")              # 'Technology,Lucknow' -> 'Technology, Lucknow'
    raw = re.sub(r"\b(Dr|Mr|Mrs|Ms|Prof|St|Sri|Shri|Smt)\.\s+", r"\1.§", raw)   # 'Dr. X' is no sentence end
    c = CUT_RE.split(raw.replace("*", " ").strip(), maxsplit=1)[0].replace("§", " ")
    for _ in range(3):
        c = PREFIX_RE.sub("", c.strip(" .,"))
    c = SUFFIX_RE.sub("", c.strip(" .,"))
    c = _trim_of_part(re.sub(r"\s+", " ", c).strip(" .,-–:"))
    if c.count("(") > c.count(")"):                  # 'Pimpri Chinchwad University (PCU' -> '... (PCU)'
        c = c + ")"
    return c.strip(" .,-–:")[:90]


def college_from(text: str, email: str, found_in: str, name: str = "") -> str:
    """College for TPO/college posters and commenters. Company visit posts usually stay blank."""

    def usable(c: str) -> bool:
        # 2026-12-22 (1b): a college needs an institution word or a short form (IIT, LPU ...); bare person names
        # ('Ravi Jaiswal', 'Chaurasia Saman Khan') and cut-off pieces ('Institutions, Unnao') are rejected
        return (len(c) >= 3 and c.lower() not in GENERIC and c.lower() != (name or "").strip().lower()
                and not c.lower().startswith(("my ", "your ", "our "))
                and not COMPANY_GREETING.search(c)
                and (COLLEGE_WORD_RE.search(c) or re.search(r"\b[A-Z]{2,6}\b", c))
                and not re.match(r"^(institutions?|university|college|school|group)\b", c, re.I)
                and not re.search(r"\.(com|co|net|io|ai)$", c, re.I))

    t = (text or "").replace("*", "")
    # Poster is the college page itself (full name or short campus handle like "PIIT Gr Noida")
    if name and not COMPANY_GREETING.search(name):
        if COLLEGE_IN_NAME.search(name) or re.search(
            r"(?i)\b(PIIT|BITS|IIT|NIT|IIIT|IIM|VIT|SRM|LPU|DPU|MAIT|NSUT|DTU|NIET|GL\s*Bajaj)\b", name
        ):
            return re.sub(r"\s+", " ", name).strip(" .,-–:()")[:90]
    # "Greetings from <college>" — common on TPO outreach posts (skip company greetings)
    m = GREET_RE.search(t)
    if m:
        raw = m.group(1)
        if not COMPANY_GREETING.search(raw):
            c = clean_college(raw)
            if usable(c):
                return c
    # "Placement Cell of <college>" / "Training & Placement, <college>"
    for rx in (PLACEMENT_OF_RE, PLACEMENT_COMMA_RE):
        m = rx.search(t)
        if m and usable(clean_college(m.group(1))):
            return clean_college(m.group(1))
    # Comments: institute / IIT-NIT scan. Poster rows only if the page is clearly a college/TPO post.
    scan_institutes = found_in == FOUND_COMMENT or (
        found_in == FOUND_POST and (
            bool(COLLEGE_IN_NAME.search(name or ""))
            or bool(GREET_RE.search(t))
            or bool(PLACEMENT_OF_RE.search(t))
            or bool(PLACEMENT_COMMA_RE.search(t))
        )
    )
    if scan_institutes:
        for rx in (INST_RE, ACRONYM_RE):
            for m in rx.finditer(t):
                c = clean_college(m.group(1))
                if usable(c) and len(c) >= 4:
                    return c
    domain = (email or "").lower().partition("@")[2]
    if domain and domain not in FREE_MAIL and ACADEMIC_DOMAIN.search(domain):
        stem = re.split(r"\.(?:ac|edu|org|net|co)\b", domain)[0].split(".")[-1]
        return DOMAIN_COLLEGE.get(stem.lower(), "")      # 2026-12-22 (1c): a known name, or blank
    return ""


# =====================================================================================
# CSV database
# =====================================================================================
def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)   # PermissionError if the file is open in Excel


def join(values) -> str:
    return "; ".join(v for v in dict.fromkeys(values) if v)


def split(value: str) -> list[str]:
    return [v for v in (value or "").split("; ") if v]


def contact_key(row: dict) -> str:
    if row.get("Email"):
        return row["Email"].lower()
    phones = split(row.get("Phone", ""))
    if phones:
        return "phone:" + phone_key(phones[0])
    profile = normalize_profile_url(row.get("Profile URL", ""))
    if profile:
        return "profile:" + profile.lower()
    name = re.sub(r"\s+", " ", (row.get("Name") or "").strip().lower())
    college = re.sub(r"\s+", " ", (row.get("College") or "").strip().lower())
    return f"name:{name}|{college}"


def keep_contact_block(block: dict) -> bool:
    """Keep poster rows always; keep commenters with email/phone/college/TPO wording."""
    emails, phones = extract_emails(block.get("text", "")), extract_phones(block.get("text", ""))
    if emails or phones:
        return True
    if block.get("found_in") == FOUND_SNIPPET:
        return False
    if block.get("found_in") == FOUND_POST:
        return bool((block.get("name") or "").strip())
    college = college_from(block.get("text", ""), "", block.get("found_in", ""), block.get("name", ""))
    if college:
        return True
    return bool(TPO_COMMENT_RE.search(block.get("text") or "") and (block.get("name") or "").strip())


class Database:
    def __init__(self) -> None:
        self.posts: dict[str, dict] = {
            r["Post ID"]: r for r in read_csv(POSTS_CSV)
            if r.get("Post ID") and "linkedin.com/posts/" in (r.get("Post URL") or "").lower()
        }
        self.contacts: dict[str, dict] = {}
        for r in read_csv(CONTACTS_CSV):
            if r.get("Email") or r.get("Phone") or r.get("Name") or r.get("Profile URL"):
                self.contacts[contact_key(r)] = r
        self.added = 0

    # --- contacts ---
    def _phone_owner(self, phone: str, name: str = "") -> str | None:
        """The row that already holds this number - only when it is the same person (2026-12-22, 1a)."""
        k = phone_key(phone)
        want = re.sub(r"\s+", " ", (name or "").strip().lower())
        for key, c in self.contacts.items():
            if any(phone_key(p) == k for p in split(c.get("Phone", ""))):
                have = re.sub(r"\s+", " ", (c.get("Name") or "").strip().lower())
                if not want or not have or have == want:
                    return key
        return None

    def add_block(self, post: dict, block: dict) -> int:
        emails, phones = extract_emails(block["text"]), extract_phones(block["text"])
        if not keep_contact_block(block):
            return 0
        rows = [(e, phones) for e in emails] or [("", phones)]
        added = 0
        profile = normalize_profile_url(block.get("profile_url", ""))
        for email, ph in rows:
            key = email.lower() if email else None
            if not key and ph:
                key = self._phone_owner(ph[0], block.get("name", "")) or "phone:" + phone_key(ph[0])
            if not key:
                key = contact_key({
                    "Email": "", "Phone": "", "Profile URL": profile,
                    "Name": block.get("name", ""), "College": college_from(
                        block["text"], "", block["found_in"], block.get("name", "")
                    ),
                })
            row = self.contacts.get(key)
            college = college_from(block["text"], email, block["found_in"], block["name"])
            if row is not None and not (row.get("College") or "").strip() and college:
                row["College"] = college          # fill a college found in a later post
            # Replace AI/Google headlines with the real author once the post page is read
            if row is not None and name_looks_like_title(row.get("Name", "")) and not name_looks_like_title(
                block.get("name", "")
            ):
                row["Name"] = block["name"][:80]
            if row is not None and (not (row.get("Name") or "").strip()) and block.get("name"):
                row["Name"] = block["name"][:80]
            if row is None:
                row = self.contacts[key] = {
                    "Name": (block.get("name") or "")[:80], "College": college, "Email": email, "Phone": "",
                    "Profile URL": profile,
                    "Likely type": likely_type(email, block["found_in"], block["name"], college, bool(ph)),
                    "Status": "new", "Notes": "",
                    "Found in": block["found_in"], "Extracted on": today(), "Last seen on": today(),
                    "Poster / Title": post["Poster / Title"][:150], "Post URL": post["Post URL"],
                    "Text": re.sub(r"\s+", " ", block["text"])[:30000], "Source file": post["Source file"],
                    "Post IDs": "", "Saved Profile": "",
                }
                added += 1
            elif college and not (row.get("Likely type") or "").startswith("College"):
                # Re-label when college/email signals appear after a first company guess
                row["Likely type"] = likely_type(
                    row.get("Email") or email, row.get("Found in") or block["found_in"],
                    row.get("Name") or block["name"], row.get("College") or college,
                )
            if profile and not (row.get("Profile URL") or "").strip():
                row["Profile URL"] = profile
            if profile:
                saved = saved_profile_path(profile)
                if saved.exists():
                    row["Saved Profile"] = saved.name
            row["Phone"] = join(split(row.get("Phone", "")) + ph)
            row["Post IDs"] = join(split(row.get("Post IDs", "")) + [post["Post ID"]])
            row["Seen in posts"] = str(len(split(row["Post IDs"])))
            row["Last seen on"] = today()
            # an email row now holds these phones: drop phone-only rows for the same numbers
            if email:
                for p in ph:
                    other = self._phone_owner(p, row.get("Name", ""))
                    if other and other.startswith("phone:") and other != key:
                        old = self.contacts.pop(other)
                        if row["Status"] == "new" and old.get("Status") not in ("", "new"):
                            row["Status"] = old["Status"]
                        row["Notes"] = join(split(row.get("Notes", "")) + split(old.get("Notes", "")))
                        row["Post IDs"] = join(split(row["Post IDs"]) + split(old.get("Post IDs", "")))
                        row["Seen in posts"] = str(len(split(row["Post IDs"])))
        post["Emails"] = join(split(post.get("Emails", "")) + emails)
        post["Phones"] = join(split(post.get("Phones", "")) + phones)
        if profile and block.get("found_in") == FOUND_POST and not (post.get("Poster Profile URL") or "").strip():
            post["Poster Profile URL"] = profile
        self.added += added
        return added

    # --- posts ---
    def add_post(self, item: dict, source_file: str) -> tuple[dict, bool]:
        url = item.get("url") or ""
        if url.startswith("http") and "linkedin.com/posts/" not in url.lower():
            dummy = {"Post ID": "", "Post URL": url, "Poster / Title": item.get("title") or "",
                     "Snippet": "", "Source file": source_file, "Asks for DM / comment": ""}
            return dummy, False
        key = find_post(self.posts, item["url"])
        if key:
            p = self.posts[key]
            if p["Last found on"] != today():
                p["Times found"] = str(int(p.get("Times found") or 1) + 1)
            p["Last found on"] = today()
            return p, False
        snippet = re.sub(r"\s+", " ", item["snippet"] or "")
        p = {
            "Post ID": new_post_id(item["url"]), "Post URL": item["url"].split("#")[0],
            "Poster / Title": item["title"] or "", "Snippet": snippet[:300], "Source file": source_file,
            "First found on": today(), "Last found on": today(), "Times found": "1",
            "Scrape status": "pending" if item["url"].startswith("http") else "not a link",
            "Attempts": "0", "Scraped on": "", "Emails": "", "Phones": "",
            "Asks for DM / comment": "", "Saved HTML": "",
            "Poster Profile URL": "", "Saved Profile HTML": "",
        }
        self.posts[p["Post ID"]] = p
        return p, True

    def save(self) -> None:
        fill_record_type_and_phones(self.contacts.values())
        write_csv(POSTS_CSV, POST_FIELDS, sorted(self.posts.values(), key=lambda r: r["First found on"]))
        write_csv(CONTACTS_CSV, CONTACT_FIELDS,
                  sorted(self.contacts.values(), key=lambda r: (r["Extracted on"], r["Post URL"])))


def fill_record_type_and_phones(rows) -> None:
    """2026-12-22 (1f, 1g): Record Type (College / Corporate / Unclear) and Phone 1-3 / Phone Status, with the same
    rules and formats as Script 10 (10_Clean_Contacts_CSV/clean_contacts.py), so new CSVs come out clean."""
    try:
        sys.path.insert(0, str(ROOT / "10_Clean_Contacts_CSV"))
        import clean_contacts as cc
    except Exception as e:  # noqa: BLE001
        print(f"  (Record Type / phone columns not filled: {e})")
        return
    for r in rows:
        if r.get("Name"):
            r["Name"] = clean_person_name(r["Name"])        # also older rows carried over from earlier runs (1i)
        nums = cc.split_numbers(r.get("Phone", ""))
        for i in range(3):
            r[f"Phone {i + 1}"] = cc.fmt(nums[i]) if i < len(nums) else ""
        r["Phone Status"] = cc.phone_status(nums)
        college, _ = cc.clean_college(r.get("College", ""))
        emails = [e for e in re.split(r"[;,\s]+", (r.get("Email") or "").lower()) if "@" in e]
        r["Record Type"], _ = cc.record_type(r, college, emails)


DM_RE = re.compile(r"\bdm\b|direct message|comment|inbox me|message me|reach out|connect with me|let'?s connect", re.I)


# =====================================================================================
# Step 1: import, Step 2: open posts
# =====================================================================================
def import_inbox(db: Database) -> list[Path]:
    # 2027-01-01: skip macOS "._" companion files (exFAT disk) - they were imported as 16 fake "posts"
    files = sorted(p for p in INBOX.iterdir()
                   if p.is_file() and p.suffix.lower() == ".html" and not p.name.startswith("._"))
    for path in files:
        new_posts = seen_before = new_contacts = 0
        for item in items_from_file(path):
            post, is_new = db.add_post(item, path.name)
            if not post.get("Post ID"):
                continue
            new_posts += is_new
            seen_before += not is_new
            if DM_RE.search(item["snippet"] or ""):
                post["Asks for DM / comment"] = "yes"
            new_contacts += db.add_block(post, {"found_in": FOUND_SNIPPET, "name": poster_name(post["Poster / Title"]),
                                                "text": f"{item['title']}\n{item['snippet']}"})
        print(f"  {path.name[:60]}: new posts={new_posts} already known={seen_before} new contacts={new_contacts}")
    return files


def move_to_processed(files: list[Path]) -> None:
    for path in files:
        dest = PROCESSED / path.name
        if dest.exists():
            dest = PROCESSED / f"{path.stem}__{datetime.now():%Y%m%d-%H%M%S}{path.suffix}"
        shutil.move(str(path), str(dest))


def saved_post_path(post_id: str) -> Path:
    safe = re.sub(r"[^\w.-]+", "_", post_id or "unknown")[:100] or "unknown"
    return SAVED_POSTS / f"{safe}.html"


def html_to_body_text(html: str) -> str:
    """Visible text from a saved LinkedIn HTML page (keeps line breaks for split_blocks)."""
    html = re.sub(r"(?is)<(script|style|svg|noscript)[^>]*>.*?</\1>", " ", html or "")
    html = re.sub(r"(?i)<br\s*/?>", "\n", html)
    html = re.sub(r"(?i)</(p|div|li|tr|h[1-6]|section|article|blockquote)>", "\n", html)
    text = unescape(re.sub(r"<[^>]+>", " ", html))
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


PROFILE_HREF_RE = re.compile(
    r"https?://(?:[a-z]+\.)?linkedin\.com/(in|company|school)/([A-Za-z0-9_\-%]+)/?",
    re.I,
)
JSONLD_RE = re.compile(
    r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>',
    re.I | re.S,
)
SIGNUP_WALL_RE = re.compile(r"<title>\s*Sign Up\s*\|\s*LinkedIn\s*</title>", re.I)
SIGNIN_TEXT_RE = re.compile(r"Join LinkedIn now|Sign Up \| LinkedIn|Agree & Join LinkedIn|New to LinkedIn\? Join now|"
                            r"Sign in to view more content", re.I)


def is_signin_page(body: str) -> bool:
    """2026-12-22 (1e): LinkedIn showed its sign-in / sign-up page instead of the post."""
    b = body or ""
    return bool(SIGNIN_TEXT_RE.search(b[:3000])) and len(re.sub(SIGNIN_TEXT_RE, "", b).strip()) < 1500
TPO_COMMENT_RE = re.compile(
    r"tpo|tnp|placement|training\s*(?:and|&)\s*placement|greetings from|college|university|institute",
    re.I,
)


def normalize_profile_url(url: str) -> str:
    m = PROFILE_HREF_RE.search(url or "")
    if not m:
        return ""
    kind, slug = m.group(1).lower(), unquote(m.group(2)).strip("/")
    if not slug:
        return ""
    return f"https://www.linkedin.com/{kind}/{slug}"


def profile_file_stem(url: str) -> str:
    m = PROFILE_HREF_RE.search(url or "")
    if not m:
        return re.sub(r"[^\w.-]+", "_", url or "unknown")[:80] or "unknown"
    return f"{m.group(1).lower()}_{unquote(m.group(2)).strip('/')}"[:120]


def saved_profile_path(url: str) -> Path:
    return SAVED_PROFILES / f"{profile_file_stem(url)}.html"


def saved_html_is_usable(path: Path) -> bool:
    """False for login walls, Google pages, or empty/corrupt saves."""
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:20000]
    except OSError:
        return False
    url = _header_url(path)
    if url and "linkedin.com/posts/" not in url.lower() and "linkedin.com/feed/update/" not in url.lower():
        return False
    if SIGNUP_WALL_RE.search(head) or "Sign Up | LinkedIn" in head:
        return False
    try:    # 2026-12-22: judge the WHOLE page - the first 20 KB of a logged-out page is mostly the sign-in banner
        if is_signin_page(html_to_body_text(path.read_text(encoding="utf-8", errors="ignore"))):
            return False
    except OSError:
        return False
    return path.stat().st_size > 2000


def _jsonld_objects(html: str) -> list[dict]:
    found: list[dict] = []
    for raw in JSONLD_RE.findall(html or ""):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict):
                found.append(item)
    return found


def _person_name(obj) -> str:
    if isinstance(obj, dict):
        return (obj.get("name") or "").strip()
    return ""


def _person_url(obj) -> str:
    if isinstance(obj, dict):
        return normalize_profile_url(obj.get("url") or "")
    return ""


def profile_url_near_name(html: str, name: str) -> str:
    """Best-effort profile link whose nearby text matches this person's name."""
    name = (name or "").strip()
    if not html or len(name) < 3:
        return ""
    needle = re.escape(name)
    for m in re.finditer(needle, html, re.I):
        window = html[max(0, m.start() - 500) : m.end() + 500]
        hit = PROFILE_HREF_RE.search(window)
        if hit:
            return normalize_profile_url(hit.group(0))
    return ""


def blocks_from_jsonld(html: str) -> list[dict]:
    """Poster + comments from LinkedIn JSON-LD (keeps emails that visible text hides)."""
    posting = None
    for item in _jsonld_objects(html):
        kind = str(item.get("@type") or "")
        if kind in ("SocialMediaPosting", "DiscussionForumPosting") or item.get("articleBody") or item.get("comment"):
            posting = item
            break
        if kind == "VideoObject" and (item.get("description") or item.get("comment") or item.get("creator")):
            posting = item
            break
    if not posting:
        return []
    author = posting.get("author") or posting.get("creator") or {}
    poster_name_ = _person_name(author) or (posting.get("headline") or posting.get("name") or "")
    poster_url = _person_url(author) or profile_url_near_name(html, poster_name_)
    body = posting.get("articleBody") or posting.get("description") or posting.get("text") or ""
    blocks = [{
        "found_in": FOUND_POST,
        "name": poster_name_,
        "text": body,
        "profile_url": poster_url,
    }]
    for comment in posting.get("comment") or []:
        if not isinstance(comment, dict):
            continue
        c_author = comment.get("author") or {}
        c_name = _person_name(c_author)
        c_text = comment.get("text") or ""
        c_url = _person_url(c_author) or profile_url_near_name(html, c_name)
        if not c_name and not c_text:
            continue
        blocks.append({
            "found_in": FOUND_COMMENT,
            "name": c_name,
            "text": c_text,
            "profile_url": c_url,
        })
    return blocks


def profile_fields_from_html(html: str) -> dict:
    """Name / headline / college hints from a saved LinkedIn profile page."""
    out = {"name": "", "college": "", "headline": ""}
    for item in _jsonld_objects(html):
        kind = str(item.get("@type") or "")
        if kind in ("Person", "Organization", "CollegeOrUniversity") or item.get("name"):
            out["name"] = out["name"] or (item.get("name") or "").strip()
            works = item.get("worksFor") or item.get("alumniOf") or item.get("affiliation")
            if isinstance(works, list) and works:
                works = works[0]
            if isinstance(works, dict):
                org = (works.get("name") or "").strip()
            else:
                org = str(works or "").strip()
            headline = (item.get("jobTitle") or item.get("description") or "")
            if isinstance(headline, list):
                headline = " ".join(str(x) for x in headline)
            out["headline"] = out["headline"] or str(headline).strip()[:200]
            if org and (COLLEGE_IN_NAME.search(org) or ACADEMIC_DOMAIN.search(org) or TPO_COMMENT_RE.search(org)):
                out["college"] = out["college"] or org[:90]
            if not out["college"]:
                guess = college_from(f"{out['headline']}\n{org}", "", FOUND_COMMENT, out["name"])
                if guess:
                    out["college"] = guess
            if out["name"]:
                break
    if not out["name"]:
        t = re.search(r"(?is)<title>(.*?)</title>", html or "")
        if t:
            title = unescape(re.sub(r"<[^>]+>", " ", t.group(1))).strip()
            title = re.sub(r"\s*\|\s*LinkedIn\s*$", "", title, flags=re.I)
            if title and "sign up" not in title.lower():
                out["name"] = title[:80]
    return out


def _singlefile_wrap(html: str, url: str, source: str) -> str:
    stamp = datetime.now().astimezone().strftime("%a %b %d %Y %H:%M:%S GMT%z (%Z)")
    header = (
        "<!--\n"
        " Page saved with SingleFile \n"
        f" url: {url} \n"
        f" saved date: {stamp} \n"
        f" source: {source} \n"
        "-->\n"
    )
    stripped = html.lstrip()
    if not (stripped.lower().startswith("<!doctype") or stripped.lower().startswith("<html")
            or stripped.startswith("<!--")):
        html = "<!DOCTYPE html>\n<html>\n" + html + "\n</html>\n"
    return header + html


def save_linkedin_singlefile(driver, post: dict) -> Path | None:
    """Write a SingleFile-compatible HTML snapshot of the open LinkedIn post."""
    SAVED_POSTS.mkdir(parents=True, exist_ok=True)
    path = saved_post_path(post["Post ID"])
    url = post.get("Post URL") or ""
    try:
        html = driver.page_source or ""
    except Exception:  # noqa: BLE001
        return None
    if len(html) < 200:
        return None
    try:
        path.write_text(
            _singlefile_wrap(html, url, "Campus Hiring Script 08 (LinkedIn post snapshot)"),
            encoding="utf-8", errors="replace",
        )
    except OSError as exc:
        print(f"  could not save HTML for {post['Post ID']}: {exc}")
        return None
    if not saved_html_is_usable(path):
        print(f"  saved HTML looks blocked/unusable: {path.name}")
        return None
    post["Saved HTML"] = path.name
    return path


def save_profile_singlefile(driver, url: str) -> Path | None:
    """Save one LinkedIn profile / company / school page as SingleFile-style HTML."""
    url = normalize_profile_url(url)
    if not url:
        return None
    SAVED_PROFILES.mkdir(parents=True, exist_ok=True)
    path = saved_profile_path(url)
    try:
        html = driver.page_source or ""
    except Exception:  # noqa: BLE001
        return None
    if len(html) < 200:
        return None
    try:
        path.write_text(
            _singlefile_wrap(html, url, "Campus Hiring Script 08 (LinkedIn profile snapshot)"),
            encoding="utf-8", errors="replace",
        )
    except OSError as exc:
        print(f"  could not save profile {url}: {exc}")
        return None
    return path


def append_scraped_text(out: Path, post: dict, body: str) -> None:
    with out.open("a", encoding="utf-8") as fh:
        fh.write(
            f"{'=' * 80}\nURL: {post['Post URL']}\nTITLE: {post['Poster / Title']}\n"
            f"SCRAPED_AT: {datetime.now():%Y-%m-%dT%H:%M:%S}\n"
            f"{'-' * 80}\n{body}\n\n"
        )


def extract_from_saved_html(db: Database, post: dict, path: Path, out: Path | None = None) -> int:
    """Re-read a previously saved LinkedIn HTML and update contacts (no browser)."""
    if not saved_html_is_usable(path):
        return 0
    try:
        html = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return 0
    body = html_to_body_text(html)
    if (len(body) < 200 or is_signin_page(body)) and not blocks_from_jsonld(html):
        return 0
    if out is not None:
        append_scraped_text(out, post, body)
    post["Saved HTML"] = path.name
    return process_page(db, post, body, html)


def post_needs_open(post: dict, rescrape: bool) -> bool:
    """True if this LinkedIn URL should be opened or re-read from a saved HTML snapshot."""
    if not (post.get("Post URL") or "").startswith("http"):
        return False
    if rescrape:
        return True
    path = saved_post_path(post["Post ID"])
    if path.exists() and saved_html_is_usable(path):
        # Re-extract from disk when the post never finished cleanly, or profile not saved yet
        if post.get("Scrape status") in ("pending", "failed"):
            return True
        return not (post.get("Saved Profile HTML") or "").strip()
    if post.get("Scrape status") in ("pending", "failed") and int(post.get("Attempts") or 0) < MAX_ATTEMPTS:
        return True
    # Already scraped as text only — open once more to write the SingleFile HTML snapshot
    return post.get("Scrape status") == "scraped"


DISMISS_JS = """
const vis = e => !!(e && (e.offsetWidth || e.offsetHeight || e.getClientRects().length));
const sel = ['.contextual-sign-in-modal button.modal__dismiss', 'button.contextual-sign-in-modal__modal-dismiss',
             '[role=dialog] button[aria-label="Dismiss"]', 'button.modal__dismiss', 'button[aria-label="Dismiss"]'];
for (const s of sel) { const b = [...document.querySelectorAll(s)].find(vis); if (b) { b.click(); return s; } }
return '';"""


def dismiss_signin_popup(driver) -> bool:
    """2027-01-01 (user): LinkedIn's "Sign in to view more content" pop-up is closed (its Dismiss button) instead of
    being left on the page. Human pace: 0.6-1.8 s before the click. Never raises."""
    try:
        time.sleep(random.uniform(0.6, 1.8))
        hit = driver.execute_script(DISMISS_JS)
        if hit:
            time.sleep(random.uniform(0.8, 1.5))
        return bool(hit)
    except Exception:  # noqa: BLE001
        return False


def open_posts(db: Database, limit: int, rescrape: bool) -> None:
    todo = [p for p in db.posts.values() if post_needs_open(p, rescrape)]
    if limit:
        todo = todo[:limit]
    if not todo:
        # Still refresh from any saved HTML that was never linked (e.g. after --rebuild)
        refreshed = reuse_saved_html(db, only_missing=True)
        if refreshed:
            print(f"Re-extracted {refreshed} post(s) from {SAVED_POSTS.name}\\ (no browser).")
        else:
            print("No posts waiting to be opened.")
        save_missing_profiles(db)
        return

    TEXT_DIR.mkdir(exist_ok=True)
    SAVED_POSTS.mkdir(parents=True, exist_ok=True)
    out = TEXT_DIR / f"campus_posts_{today()}.txt"

    from_disk: list[tuple[dict, Path]] = []
    need_browser: list[dict] = []
    for p in todo:
        path = saved_post_path(p["Post ID"])
        if path.exists() and saved_html_is_usable(path) and not rescrape:
            from_disk.append((p, path))
        else:
            need_browser.append(p)

    for i, (p, path) in enumerate(from_disk, 1):
        p["Attempts"] = str(int(p["Attempts"] or 0) + 1)
        added = extract_from_saved_html(db, p, path, out)
        if p.get("Scrape status") != "scraped":
            # Empty / unusable save — open in the browser instead
            need_browser.append(p)
            print(f"  [saved {i}/{len(from_disk)}] unusable, will reopen | {path.name}")
            continue
        print(f"  [saved {i}/{len(from_disk)}] reused {path.name} | new contacts={added} | "
              f"{(p.get('Poster / Title') or '')[:45]}")

    driver = None
    if need_browser:
        try:
            from selenium import webdriver
            from selenium.webdriver.edge.options import Options
        except ImportError:
            print("selenium is not installed. Run:  python -m pip install -r requirements.txt")
            return
        options = Options()
        for arg in ("--inprivate", "--disable-extensions", "--window-size=1200,900"):
            options.add_argument(arg)
        options.add_experimental_option("excludeSwitches", ["enable-logging"])
        print(f"Opening {len(need_browser)} post(s) in Edge InPrivate "
              f"(about {len(need_browser) * 3 // 60 + 1} min); each page is saved to {SAVED_POSTS.name}\\ ...")
        driver = webdriver.Edge(options=options)
        try:
            driver.set_page_load_timeout(10)
            for i, p in enumerate(need_browser, 1):
                if i > 1:
                    time.sleep(random.uniform(*PAGE_GAP))      # human pace between LinkedIn pages (Mac rule)
                p["Attempts"] = str(int(p["Attempts"] or 0) + 1)
                html = ""
                try:
                    try:
                        driver.get(p["Post URL"])
                    except Exception:  # noqa: BLE001 - a load timeout still leaves readable text
                        pass
                    time.sleep(WAIT_SECONDS)
                    if dismiss_signin_popup(driver):                   # 2027-01-01 user: close the login pop-up
                        print(f"  [{i}/{len(need_browser)}] sign-in pop-up closed")
                    body = driver.find_element("tag name", "body").text
                    html = driver.page_source or ""
                except Exception as exc:  # noqa: BLE001
                    p["Scrape status"] = "failed"
                    print(f"  [{i}/{len(need_browser)}] FAILED {exc.__class__.__name__}")
                    continue
                if (len(body) < 200 or is_signin_page(body)) and not blocks_from_jsonld(html):
                    p["Scrape status"] = "failed"
                    print(f"  [{i}/{len(need_browser)}] page empty or blocked")
                    continue
                saved = save_linkedin_singlefile(driver, p)
                append_scraped_text(out, p, body)
                added = process_page(db, p, body, html)
                tag = saved.name if saved else "HTML save failed"
                print(f"  [{i}/{len(need_browser)}] new contacts={added} | saved {tag} | "
                      f"{p['Poster / Title'][:45]}")
                if i % 10 == 0:
                    db.save()
        finally:
            pass
    elif from_disk:
        print(f"All {len(from_disk)} post(s) reused from {SAVED_POSTS.name}\\.")

    try:
        save_missing_profiles(db, driver)
    finally:
        if driver is not None:
            driver.quit()
    print(f"Full post text saved to {out}")
    print(f"LinkedIn HTML snapshots: {SAVED_POSTS}")
    print(f"LinkedIn profile snapshots: {SAVED_PROFILES}")
    return


def save_missing_profiles(db: Database, driver=None) -> int:
    """Open and save LinkedIn profiles that contacts/posts still need."""
    needed: list[str] = []
    seen = set()
    for p in db.posts.values():
        url = normalize_profile_url(p.get("Poster Profile URL", ""))
        if url and url not in seen:
            seen.add(url)
            needed.append(url)
    for c in db.contacts.values():
        url = normalize_profile_url(c.get("Profile URL", ""))
        if url and url not in seen:
            seen.add(url)
            needed.append(url)
    missing = [u for u in needed if not saved_profile_path(u).exists()]
    # 2027-01-01 (user): the company of a corporate poster comes from their profile, opened WITHOUT logging in.
    # CAMPUS_PROFILE_TARGETS = a file with the profile links still missing a company (written by
    # run_full_automation.py). Only those are opened (at most CAMPUS_PROFILE_MAX, default 30), also when an earlier
    # save was a sign-in wall.
    tfile = os.environ.get("CAMPUS_PROFILE_TARGETS", "")
    if tfile and os.path.isfile(tfile):
        targets = [normalize_profile_url(l.strip()) for l in open(tfile, encoding="utf-8") if l.strip()]
        targets = [t for t in dict.fromkeys(targets) if t]
        missing = [t for t in targets if not saved_profile_path(t).exists()
                   or not saved_html_is_usable(saved_profile_path(t))][:int(os.environ.get("CAMPUS_PROFILE_MAX", "30"))]
        needed = list(dict.fromkeys(needed + targets))
        print(f"Profiles: {len(targets)} corporate poster(s) without a company; opening {len(missing)} (logged out)")
    # Refresh CSV columns from files already on disk
    for url in needed:
        path = saved_profile_path(url)
        if path.exists():
            _mark_profile_saved(db, url, path)
    if not missing:
        print(f"Profiles: {len(needed)} known, all already saved under {SAVED_PROFILES.name}\\")
        return 0
    # 2026-12-25 (user): LinkedIn profiles are of no use - emails / phones come from the post and its comments only.
    # Profiles are no longer opened (LinkedIn answered most of them with its sign-up page anyway).
    # Set CAMPUS_OPEN_PROFILES=1 to open them again.
    if os.environ.get("CAMPUS_OPEN_PROFILES") != "1":
        print(f"Profiles: {len(missing)} not opened (switched off - only posts and their comments are read)")
        return 0

    own_driver = False
    if driver is None:
        try:
            from selenium import webdriver
            from selenium.webdriver.edge.options import Options
        except ImportError:
            print("selenium is not installed. Run:  python -m pip install -r requirements.txt")
            return 0
        options = Options()
        for arg in ("--inprivate", "--disable-extensions", "--window-size=1200,900"):
            options.add_argument(arg)
        options.add_experimental_option("excludeSwitches", ["enable-logging"])
        print(f"Opening {len(missing)} LinkedIn profile(s) to save under {SAVED_PROFILES.name}\\ ...")
        driver = webdriver.Edge(options=options)
        own_driver = True
    else:
        print(f"Saving {len(missing)} LinkedIn profile(s) under {SAVED_PROFILES.name}\\ ...")
    saved_n = 0
    try:
        driver.set_page_load_timeout(12)
        for i, url in enumerate(missing, 1):
            if i > 1:
                time.sleep(random.uniform(*PAGE_GAP))          # human pace between LinkedIn pages (Mac rule)
            try:
                try:
                    driver.get(url)
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(WAIT_SECONDS)
                dismiss_signin_popup(driver)                           # 2027-01-01 user: close the login pop-up
                path = save_profile_singlefile(driver, url)
            except Exception as exc:  # noqa: BLE001
                print(f"  [profile {i}/{len(missing)}] FAILED {exc.__class__.__name__} | {url}")
                continue
            if not path:
                print(f"  [profile {i}/{len(missing)}] empty | {url}")
                continue
            html = path.read_text(encoding="utf-8", errors="ignore")
            fields = profile_fields_from_html(html)
            _mark_profile_saved(db, url, path, fields)
            saved_n += 1
            print(f"  [profile {i}/{len(missing)}] saved {path.name} | {(fields.get('name') or url)[:50]}")
            if i % 10 == 0:
                db.save()
    finally:
        if own_driver:
            driver.quit()
    return saved_n


def _mark_profile_saved(db: Database, url: str, path: Path, fields: dict | None = None) -> None:
    fields = fields or {}
    for p in db.posts.values():
        if normalize_profile_url(p.get("Poster Profile URL", "")) == url:
            p["Saved Profile HTML"] = path.name
            if fields.get("name") and name_looks_like_title(p.get("Poster / Title", "")):
                p["Poster / Title"] = fields["name"]
    for c in db.contacts.values():
        if normalize_profile_url(c.get("Profile URL", "")) != url:
            continue
        c["Saved Profile"] = path.name
        if fields.get("name") and (
            not (c.get("Name") or "").strip() or name_looks_like_title(c.get("Name", ""))
        ):
            c["Name"] = fields["name"][:80]
        if fields.get("college") and not (c.get("College") or "").strip():
            c["College"] = fields["college"]


def reuse_saved_html(db: Database, only_missing: bool = False) -> int:
    """Extract contacts from saved_linkedin_posts\\ HTML. Returns how many posts were processed."""
    if not SAVED_POSTS.is_dir():
        return 0
    n = 0
    for path in sorted(p for p in SAVED_POSTS.glob("*.html") if not p.name.startswith("._")):
        url = _header_url(path)
        key = find_post(db.posts, url) if url else None
        if not key:
            # File name is usually the Post ID
            stem = path.stem
            if stem in db.posts:
                key = stem
        if not key:
            continue
        post = db.posts[key]
        if only_missing and post.get("Scrape status") == "scraped" and (post.get("Saved HTML") or "").strip():
            continue
        if extract_from_saved_html(db, post, path) or post.get("Scrape status") == "scraped":
            n += 1
    return n


def process_page(db: Database, post: dict, body: str, html: str = "") -> int:
    json_blocks = blocks_from_jsonld(html) if html else []
    if json_blocks:
        blocks = json_blocks
        author = (blocks[0].get("name") or "").strip() or author_from_body(body, post.get("Poster / Title", ""))
        blocks[0]["name"] = author
        if not blocks[0].get("profile_url"):
            blocks[0]["profile_url"] = profile_url_near_name(html, author)
        # Visible comments can add people JSON-LD skipped
        seen_names = {(b.get("name") or "").strip().lower() for b in blocks}
        for extra in split_blocks(body, author or post.get("Poster / Title", ""))[1:]:
            key = (extra.get("name") or "").strip().lower()
            if key and key not in seen_names:
                extra["profile_url"] = profile_url_near_name(html, extra.get("name", ""))
                blocks.append(extra)
                seen_names.add(key)
    else:
        author = author_from_body(body, post.get("Poster / Title", ""))
        blocks = split_blocks(body, author or post.get("Poster / Title", ""))
        if blocks and author:
            blocks[0]["name"] = author
        if html and blocks:
            blocks[0]["profile_url"] = profile_url_near_name(html, blocks[0].get("name", ""))
            for b in blocks[1:]:
                b["profile_url"] = profile_url_near_name(html, b.get("name", ""))
    if author and (name_looks_like_title(post.get("Poster / Title", "")) or not post.get("Poster / Title")):
        post["Poster / Title"] = author
    elif author and post.get("Poster / Title", "").endswith(("'s Post", "’s Post")):
        post["Poster / Title"] = author
    elif author:
        post["Poster / Title"] = author
    if blocks and DM_RE.search((blocks[0].get("text") or "")[:3000]):
        post["Asks for DM / comment"] = "yes"
    post["Scrape status"], post["Scraped on"] = "scraped", today()
    added = sum(db.add_block(post, b) for b in blocks)
    # Snippet-only rows keep the Google/AI headline; refresh Name once the author is known
    if author and not name_looks_like_title(author):
        pid = post.get("Post ID", "")
        for c in db.contacts.values():
            if pid and pid in split(c.get("Post IDs", "")) and name_looks_like_title(c.get("Name", "")):
                c["Name"] = author[:80]
            is_poster = (c.get("Found in") in (FOUND_POST, FOUND_SNIPPET)
                         and (name_looks_like_title(c.get("Name", ""))
                              or (c.get("Name") or "").strip().lower() == author.strip().lower()))
            if is_poster and not (c.get("College") or "").strip():
                college = college_from(
                    blocks[0]["text"] if blocks else body,
                    c.get("Email", ""),
                    c.get("Found in") or FOUND_POST,
                    author,
                )
                if college and pid and pid in split(c.get("Post IDs", "")):
                    c["College"] = college
    return added


# =====================================================================================
# One-time conversion of the first version of the CSV files
# =====================================================================================
def migrate_old_format(force: bool = False) -> None:
    """Rebuild both CSVs from the saved post text when the layout changed (or with --rebuild).
    Status and Notes you typed are carried over, matched by email or phone."""
    old_contacts, old_posts = read_csv(CONTACTS_CSV), read_csv(POSTS_CSV)
    # 2026-12-22 Mac: only a really old layout is rebuilt; new columns are simply added on save
    old_c = bool(old_contacts) and not {"Name", "Email", "Phone", "Post IDs"} <= set(old_contacts[0].keys())
    old_p = bool(old_posts) and "Post ID" not in old_posts[0]
    if not (force or old_c or old_p):
        return
    BACKUP_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    for f in (CONTACTS_CSV, POSTS_CSV):
        if f.exists():
            shutil.copy2(f, BACKUP_DIR / f"{f.stem}_before_new_layout_{stamp}{f.suffix}")
    print(f"Converting to the new layout (old files backed up in {BACKUP_DIR.name}\\)...")

    keep = {}   # Status / Notes / College the user may have typed, by email or phone digits
    for r in old_contacts:
        if "Type" in r:      # first layout: one value per row
            v = r.get("Contact", "")
            keys = [v.lower() if r.get("Type") == "Email" else phone_key(v)[-10:]]
        else:                # later layouts: Email + Phone columns
            keys = [(r.get("Email") or "").lower()] + [phone_key(p)[-10:] for p in split(r.get("Phone", ""))]
        if (r.get("Status") or "new") != "new" or r.get("Notes"):
            for k in keys:
                if k:
                    keep.setdefault(k, (r.get("Status") or "new", r.get("Notes") or ""))

    CONTACTS_CSV.unlink(missing_ok=True)
    POSTS_CSV.unlink(missing_ok=True)
    db = Database()
    for r in old_posts:
        first = (r.get("First found on") or r.get("Imported") or today())[:10]
        p, _ = db.add_post({"url": r["Post URL"], "title": r.get("Poster / Title", ""), "snippet": r.get("Snippet", "")},
                           r.get("Source file", ""))
        p.update({"First found on": first, "Last found on": (r.get("Last found on") or first)[:10],
                  "Times found": r.get("Times found") or "1", "Attempts": r.get("Attempts") or "0",
                  "Scrape status": r.get("Scrape status") or "pending",
                  "Scraped on": (r.get("Scraped on") or r.get("Scraped at") or "")[:10],
                  "Asks for DM / comment": r.get("Asks for DM / comment", ""),
                  "Saved HTML": r.get("Saved HTML", ""),
                  "Poster Profile URL": r.get("Poster Profile URL", ""),
                  "Saved Profile HTML": r.get("Saved Profile HTML", "")})
        if p.get("Post ID"):
            db.add_block(p, {"found_in": FOUND_SNIPPET, "name": poster_name(p["Poster / Title"]),
                             "text": f"{p['Poster / Title']}\n{p['Snippet']}"})
    # Prefer saved LinkedIn HTML snapshots; fall back to plain scraped_text dumps
    from_html = reuse_saved_html(db, only_missing=False)
    for f in sorted(list(TEXT_DIR.glob("campus_posts_*.txt")) + list(TEXT_DIR.glob("tpo_posts_*.txt"))):
        for chunk in f.read_text(encoding="utf-8", errors="ignore").split("=" * 80):
            m = re.search(r"^URL:\s*(\S+)", chunk, re.M)
            if not m or ("-" * 80) not in chunk:
                continue
            key = find_post(db.posts, m.group(1))
            if not key:
                continue
            post = db.posts[key]
            # Skip text dump when a SingleFile HTML snapshot already refined this post
            saved = saved_post_path(post["Post ID"])
            if saved.exists() and saved_html_is_usable(saved):
                continue
            process_page(db, post, chunk.split("-" * 80, 1)[1])
    for c in db.contacts.values():
        c["Extracted on"] = c["Last seen on"] = db.posts.get(split(c["Post IDs"])[0], {}).get("Scraped on") or c["Extracted on"]
        for k in [c["Email"].lower()] + [phone_key(p)[-10:] for p in split(c["Phone"])]:
            if k in keep:
                c["Status"], c["Notes"] = keep[k]
                break
    db.save()
    print(f"  posts: {len(db.posts)} | contacts: {len(db.contacts)} | from saved HTML: {from_html}")


def quarantine_bad_saved_html() -> int:
    """Move login-wall / Google pages out of saved_linkedin_posts so they get opened again."""
    bad_dir = SAVED_POSTS / "_unusable"
    moved = 0
    if not SAVED_POSTS.is_dir():
        return 0
    for path in list(SAVED_POSTS.glob("*.html")):
        if path.name.startswith("._"):      # 2027-01-01: macOS companion file, not a saved page
            continue
        if saved_html_is_usable(path):
            continue
        bad_dir.mkdir(parents=True, exist_ok=True)
        dest = bad_dir / path.name
        if dest.exists():
            dest = bad_dir / f"{path.stem}__{datetime.now():%H%M%S}{path.suffix}"
        try:
            shutil.move(str(path), str(dest))
            print(f"  moved unusable save -> saved_linkedin_posts\\_unusable\\{dest.name}")
            moved += 1
        except OSError as exc:
            print(f"  could not move {path.name}: {exc}")
    return moved


def reset_extraction(db: Database) -> None:
    """Clear scrape flags and dates so Script 8 re-reads saved HTML / reopens missing pages."""
    quarantine_bad_saved_html()
    for p in db.posts.values():
        p["Scrape status"] = "pending" if (p.get("Post URL") or "").startswith("http") else p.get("Scrape status", "")
        p["Attempts"] = "0"
        p["Scraped on"] = ""
        path = saved_post_path(p["Post ID"])
        p["Saved HTML"] = path.name if path.exists() and saved_html_is_usable(path) else ""
        p["Saved Profile HTML"] = ""
        p["Emails"] = ""
        p["Phones"] = ""
    for c in db.contacts.values():
        c["Extracted on"] = ""
        c["Last seen on"] = ""
        c["Saved Profile"] = ""
    print(f"Reset {len(db.posts)} post(s) and {len(db.contacts)} contact date(s).")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Move campus SingleFile downloads into this project and extract contacts CSV. No email is sent."
    )
    ap.add_argument("--no-scrape", action="store_true", help="Only import; do not open posts in Edge.")
    ap.add_argument("--max-posts", type=int, default=0, help="Open at most this many posts this run (0 = all).")
    ap.add_argument("--rescrape", action="store_true",
                    help="Open posts again even if already opened (also rewrites saved_linkedin_posts HTML).")
    ap.add_argument("--rebuild", action="store_true",
                    help="Rebuild both CSVs from saved LinkedIn HTML + scraped_text (keeps Status / Notes).")
    ap.add_argument("--reset-scrape", action="store_true",
                    help="Reset scrape flags and extraction dates so the next run re-reads posts/profiles.")
    ap.add_argument("--move-only", action="store_true",
                    help="Only move campus HTML from the LinkedIn downloads folder into inbox\\.")
    args = ap.parse_args()
    for d in (INBOX, PROCESSED, TEXT_DIR, SAVED_POSTS, SAVED_PROFILES, CSV_DIR):
        d.mkdir(exist_ok=True)

    root_moved = migrate_root_csvs_into_folder()
    if root_moved:
        print(f"Moved {root_moved} CSV file(s) from project root into csv\\")

    stamp = assign_csv_paths()
    print(f"This run will write: csv\\campus_contacts_{stamp}.csv , csv\\campus_posts_{stamp}.csv")

    print(f"Looking for campus SingleFile saves in:\n  {SINGLEFILE_DOWNLOADS}")
    moved = collect_downloads_into_inbox()
    print(f"Moved {moved} campus file(s) into inbox\\")
    if args.move_only:
        return 0

    try:
        migrate_old_format(args.rebuild)
        db = Database()
        if args.reset_scrape:
            reset_extraction(db)
            db.save()
            print("Scrape flags and extraction dates reset. Run Script 8 again to extract.")
            return 0
        c0, p0 = len(db.contacts), len(db.posts)
        files = import_inbox(db)
        db.save()
    except PermissionError:
        print(f"\nCould not write {CONTACTS_CSV.name} / {POSTS_CSV.name} - is one open in Excel? Close it and run again.")
        return 1
    move_to_processed(files)
    if not files:
        print(f"No new .html files in {INBOX.name}\\")

    if not args.no_scrape:
        try:
            open_posts(db, args.max_posts, args.rescrape)
        finally:
            saved = True
            try:
                db.save()
            except PermissionError:
                saved = False
        if not saved:
            print("\nCould not save - close the CSV files in Excel and run again (the posts will be opened again).")
            return 1

    status: dict = {}
    for p in db.posts.values():
        status[p["Scrape status"]] = status.get(p["Scrape status"], 0) + 1
    types: dict = {}
    for c in db.contacts.values():
        types[c["Likely type"]] = types.get(c["Likely type"], 0) + 1
    print(f"\nPosts: {len(db.posts)} (+{len(db.posts) - p0}) | {status}")
    print(f"Contacts: {len(db.contacts)} (+{len(db.contacts) - c0}) | with email: "
          f"{sum(1 for c in db.contacts.values() if c['Email'])} | with phone: {sum(1 for c in db.contacts.values() if c['Phone'])}")
    for t, n in sorted(types.items(), key=lambda kv: -kv[1]):
        print(f"  {n:>4}  {t}")
    print(f"Files: {CONTACTS_CSV} , {POSTS_CSV}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
