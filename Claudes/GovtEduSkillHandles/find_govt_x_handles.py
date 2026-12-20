"""Find X (Twitter) handles of Indian government bodies and officers across all functions.

Runs the search list in config/search_config.json (national queries, central ministry
templates, per-state department / officer templates) through Jobs/multi_search.py
(Bing; no Google). From every result it keeps
  - the account that posted (x.com/<handle>/status/...), and
  - accounts @mentioned in the result title / snippet,
labelled official / person / media plus education / skill / IAS flags.
Then it opens each new handle's public x.com profile (x_profile.py, logged out) and
saves name, bio, location, website, followers / following / posts, joined date,
verification (grey "Government" badge) ... in x_profiles. The export adds the
government function(s), service (IAS / IPS ...), role and account type.
Resumable: each query is searched once (search_queries), each profile fetched once.

    python3 find_govt_x_handles.py                 # pending queries + profiles of new handles
    python3 find_govt_x_handles.py --limit 20
    python3 find_govt_x_handles.py --group national ministry
    python3 find_govt_x_handles.py --profiles-only # only fetch profiles not fetched yet
    python3 find_govt_x_handles.py --status
    python3 find_govt_x_handles.py --export output/govt_x_handles.csv
    python3 find_govt_x_handles.py --export output/govt_x_handles.csv --account-type govt_body officer
"""

from __future__ import annotations

import argparse
import os
import csv
import json
import logging
import re
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import project_paths  # noqa: F401 — puts project root + Jobs/ on sys.path

import multi_search
_NTFY_DIR = Path("/Users/sandeepjain/Downloads/Claudes/ntfy")
if _NTFY_DIR.is_dir() and str(_NTFY_DIR) not in sys.path:
    sys.path.insert(0, str(_NTFY_DIR))
try:
    from ntfy_notify import notify as ntfy_notify
except Exception:  # noqa: BLE001
    def ntfy_notify(*_a, **_k):
        return False

from email_notify import Milestones, send_notification
from handles_db import (
    connect,
    fail_query,
    finish_query,
    pending_profiles,
    pending_queries,
    queue_queries,
    save_handle,
    save_profile,
    stats,
)
from multi_search import SearchBlocked
from project_paths import DEFAULT_DB, DEFAULT_SEARCH_CONFIG, LOGS_DIR, ensure_dirs, resolve_project_path
from x_profile import XRateLimited, fetch_profile, new_client

SUMMARY_WIDTH = 62
_X_HOSTS = {"x.com", "www.x.com", "mobile.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"}
# x.com/<first path segment> values that are not accounts
_RESERVED = {
    "i", "home", "explore", "search", "hashtag", "intent", "share", "settings", "login", "signup",
    "tos", "privacy", "notifications", "messages", "compose", "about", "download", "jobs", "en",
    "account", "logout", "help", "x", "twitter",
}
_HANDLE_RE = re.compile(r"^[A-Za-z0-9_]{2,15}$")
_MENTION_RE = re.compile(r"(?<![\w@.])@([A-Za-z0-9_]{2,15})\b")
_MEDIA_RE = re.compile(
    r"news|media|times|today|bureaucrat|whisper|observ|\blive\b|\btv\b|daily|journal|report|"
    r"herald|tribune|chronicle|express|gazette|corridor|insider|samachar|khabar|patrika|bulletin|"
    r"\bpost\b|magazine|press\b|updates?\b",
    re.IGNORECASE,
)
_OFFICIAL_RE = re.compile(
    r"ministry|min(?:istry)?of|ofindia\b|hqrs?\b|^mo[a-z]{2,6}(india|goi)?$|dept|department|govt|\bgov\b|_gov|gov_|goi|"
    r"directorate|council|commission|board|mission|authority|corporation|secretariat|office|official|"
    r"ugc|aicte|ncert|ncvet|nsdc|msde|dget|\bdgt\b|nielit|nios|cbse|skillindia|skill_india|pib|cmo|"
    r"collector|\bdm\b|university|samagra|shiksha|\bscert\b|\bsdm\b|\bssdm\b",
    re.IGNORECASE,
)
_EDU_RE = re.compile(
    r"educat|\bedu|school|college|universit|ugc|aicte|ncert|cbse|scert|higher|technical|learning|"
    r"samagra|shiksha|vidya|student|teacher|academic|\bnep\b",
    re.IGNORECASE,
)
_SKILL_RE = re.compile(
    r"skill|kaushal|nsdc|msde|ncvet|\bdgt\b|\biti\b|apprentice|livelihood|employment|vocational|"
    r"entrepreneur|training",
    re.IGNORECASE,
)
_IAS_RE = re.compile(r"\bIAS\b")

# Government function from profile name + bio (an account can have several)
GOVT_FUNCTIONS = [
    ("Education", r"educat|school|college|universit|\bugc\b|aicte|ncert|cbse|scert|shiksha|vidya|samagra|\bkvs\b|navodaya"),
    ("Skills & Employment", r"skill|kaushal|nsdc|msde|ncvet|\bdgt\b|\biti\b|apprentic|employment|livelihood|vocational"),
    ("Health", r"health|hospital|medical|\bnhm\b|ayush|aiims|swasthya|\bicmr\b"),
    ("Police & Home", r"police|\bips\b|\bdgp\b|crime|traffic|home affairs|home department|\bcrpf\b|\bbsf\b|\bcisf\b|"
                      r"\bitbp\b|\bssb\b|fire (?:and|&) emergency|fire service"),
    ("Defence", r"defence|\barmy\b|\bnavy\b|air force|\bdrdo\b|military|\bcorps\b|\badgpi\b"),
    ("Finance & Tax", r"financ|treasury|\bgst\b|income tax|\bcbic\b|customs|excise|commercial tax|revenue|budget|"
                      r"\bcbdt\b|\bbank\b"),
    ("Agriculture", r"agricultur|farmer|krishi|kisan|horticult|\bicar\b"),
    ("Animal Husbandry & Fisheries", r"animal husbandry|dairy|fisher|veterinar"),
    ("Rural Development & Panchayat", r"rural development|panchayat|mgnrega|\bnrlm\b|\bgram\b"),
    ("Urban Development & Municipal", r"urban|municipal|nagar nigam|smart ?city|corporation of|housing|"
                                      r"development authority"),
    ("Transport", r"transport|\brto\b|highway|\bnhai\b|\broads?\b|\bmetro\b|aviation|airport|\bports?\b|shipping"),
    ("Railways", r"railway|\brail\b|\bdrm\b|irctc"),
    ("Power & Energy", r"\bpower\b|electric|energy|discom|renewable|petroleum|\bgas\b|\bcoal\b"),
    ("Water & Sanitation", r"\bwater\b|irrigation|\bjal\b|sanitation|swachh"),
    ("Public Works", r"public works|\bpwd\b|roads and buildings"),
    ("Environment & Forest", r"forest|environment|wildlife|climate|pollution|\bifs\b|\bifos\b|\btiger"),
    ("Industry & Commerce", r"industr|commerce|\bmsme\b|investment|\btrade\b|export|startup|textile|\bsteel\b|"
                            r"\bmines\b|mining|geology|dpiit"),
    ("Labour", r"labou?r|\besic\b|\bepfo\b"),
    ("Social Welfare", r"social (?:justice|welfare)|minorit|disabilit|divyang|backward class"),
    ("Women & Child", r"\bwomen\b|\bchild|anganwadi|\bwcd\b|\bicds\b"),
    ("Tribal Affairs", r"tribal|adivasi|scheduled tribe"),
    ("Food & Civil Supplies", r"\bfood\b|civil supplies|\bration\b|\bfci\b|consumer affairs|public distribution"),
    ("Tourism & Culture", r"touris|\bcultur|heritage|museum|archaeolog"),
    ("Sports & Youth", r"\bsports?\b|\byouth\b|\bnss\b|\bnyks\b|khelo"),
    ("IT & Digital", r"information technology|electronics|\bdigital|e-?governance|\bnic\b|meity|\bcyber"),
    ("Information & PR", r"public relations|\bi&pr\b|\bipr\b|\bdipr\b|\bpib\b|broadcast|doordarshan|all india radio"),
    ("District Administration", r"collector|district magistrate|\bdm\b|deputy commissioner|zil+a|"
                                r"district administration|\bsdm\b|tehsil"),
    ("Disaster Management", r"disaster|\bndrf\b|\bsdrf\b|\bndma\b|\bsdma\b"),
    ("Law & Justice", r"\blaw\b|justice|\bcourt\b|\blegal\b|judicia"),
    ("Elections", r"election|electoral|\bvoters?\b"),
    ("External Affairs", r"external affairs|embassy|consulate|high commission|\bmea\b|passport|diplomat"),
    ("Science & Technology", r"science|\bisro\b|\bspace\b|\bcsir\b|\bdst\b|earth sciences|meteorolog|\bimd\b"),
    ("Posts & Telecom", r"postal|india post|telecom|\bbsnl\b|communications"),
    ("CM / Governor / PMO", r"chief minister|\bcmo\b|\bpmo\b|prime minister|governor|raj bhavan|lok bhavan|rashtrapati"),
    ("Cooperation", r"co-?operat"),
]
_FUNCTION_RES = [(name, re.compile(pattern, re.IGNORECASE)) for name, pattern in GOVT_FUNCTIONS]
# Civil services (case kept: IFoS); state services after the all-India ones
_SERVICE_RE = re.compile(
    r"\b(IAS|IPS|IFS|IFoS|IRS|IRTS|IRSE|IAAS|IDAS|IRAS|ICLS|IIS|IPoS|ITS|IES|PCS|RAS|HCS|WBCS|OAS|KAS|MCS|BPSC)\b"
)
_RETIRED_RE = re.compile(r"\b(retd|retired|former|ex-)", re.IGNORECASE)
# First match wins: (role, pattern, politician?)
GOVT_ROLES = [
    ("Prime Minister", r"prime minister", True),
    ("Chief Minister", r"chief minister", True),
    ("Governor / Lt Governor", r"\b(?:lt\.? )?governor\b|lieutenant governor", False),
    ("Minister", r"\bminister\b|\bmos\b", True),
    ("MP", r"member of parliament|\bmp\b|lok sabha|rajya sabha", True),
    ("MLA", r"\bmla\b|member of legislative|vidhan sabha", True),
    ("Mayor", r"\bmayor\b", True),
    ("Chief Secretary", r"chief secretary", False),
    ("Additional Chief Secretary", r"additional chief secretary|\bacs\b", False),
    ("Principal Secretary", r"principal secretary", False),
    ("Joint / Additional Secretary", r"(?:joint|additional|deputy|under) secretary", False),
    ("Secretary", r"\bsecretary\b", False),
    ("DGP / Commissioner of Police", r"\bdgp\b|director general of police|commissioner of police|police commissioner", False),
    ("DSP / ASP", r"\bdsp\b|deputy superintendent of police|assistant superintendent of police|\basp\b|\bacp\b", False),
    ("Superintendent of Police", r"superintendent of police|\bsp\b|\bssp\b|\bdcp\b", False),
    ("ADM / Additional Collector", r"additional district magistrate|additional collector|\badm\b", False),
    ("Assistant Collector", r"assistant collector|assistant commissioner", False),
    ("Zila Parishad CEO", r"zil+a (?:parishad|panchayat)", False),
    ("Collector / DM / DC", r"collector|district magistrate|deputy commissioner|\bdm\b", False),
    ("SDM / SDO", r"\bsdm\b|sub-?divisional|\bsdo\b", False),
    ("BDO", r"block development officer|\bbdo\b", False),
    ("Tehsildar", r"tehsildar|tahsildar", False),
    ("District Education Officer", r"district education officer|\bdeo\b|basic shiksha adhikari|\bbsa\b", False),
    ("Chief Medical / District Health Officer", r"chief medical officer|district health officer|\bdho\b", False),
    ("District Skill / Employment Officer", r"district (?:skill|employment)", False),
    ("Deputy / Joint Director", r"(?:deputy|joint|assistant) director", False),
    ("Principal", r"\bprincipal\b(?! secretary)", False),
    ("Municipal Commissioner", r"municipal commissioner|commissioner,? municipal", False),
    ("Commissioner", r"commissioner", False),
    ("Director General", r"director general|\bdg\b", False),
    ("Director", r"\bdirector\b", False),
    ("CEO / MD", r"\bceo\b|managing director|\bmd\b", False),
    ("Chairman", r"chairman|chairperson", False),
    ("Vice Chancellor", r"vice[- ]chancellor|\bvc\b", False),
    ("Ambassador / High Commissioner", r"ambassador|high commissioner|consul general", False),
]
_ROLE_RES = [(name, re.compile(pattern, re.IGNORECASE), politician) for name, pattern, politician in GOVT_ROLES]
_INDIA_RE = re.compile(r"india|bharat|\.gov\.in|\.nic\.in|\.in/?$", re.IGNORECASE)
# Organisation names the search-time _OFFICIAL_RE misses (DIPR Ladakh, Kerala Police ...)
_GOVT_ORG_RE = re.compile(
    r"police|\bd?i&?pr\b|collectorate|district administration|municipal|nagar (?:nigam|palika)|zil+a|"
    r"parishad|railway|\barmy\b|\bnavy\b|air force|india post|embassy|consulate|high commission|\bpmo\b|"
    r"raj bhavan|lok bhavan|mygov|\bnhm\b|\bmission\b|nigam|\blimited\b|\bltd\b",
    re.IGNORECASE,
)


def load_search_config(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


class _ElapsedFormatter(logging.Formatter):
    """Adds +H:MM:SS since the script started after the timestamp."""

    def format(self, record: logging.LogRecord) -> str:
        secs = int(record.relativeCreated / 1000)
        record.elapsed = f"{secs // 3600}:{secs % 3600 // 60:02d}:{secs % 60:02d}"
        return super().format(record)


def clear_terminal() -> None:
    """Clear visible screen and scrollback (macOS Terminal / iTerm RAM fix)."""
    try:
        if not sys.stdout.isatty():
            return
        # ESC[3J = scrollback, ESC[H = home, ESC[2J = clear screen
        sys.stdout.write("\033[3J\033[H\033[2J")
        sys.stdout.flush()
    except Exception:
        pass


class _ConsoleRefreshHandler(logging.StreamHandler):
    """Clear Terminal every N lines (the log file keeps the full history)."""

    def __init__(self, every: int, progress_state: dict):
        super().__init__(sys.stdout)
        self.every = max(0, int(every))
        self.progress_state = progress_state
        self._lines_since_clear = 0

    def emit(self, record: logging.LogRecord) -> None:
        if self.every and self._lines_since_clear >= self.every:
            clear_terminal()
            done, total = self.progress_state.get("done", 0), self.progress_state.get("total", 0)
            pct = 100 * done / total if total else 0.0
            self.stream.write(
                f"{time.strftime('%Y-%m-%d %H:%M:%S')} | === Govt X handle search | console refreshed "
                f"(every {self.every} lines) | {done}/{total} queries ({pct:.1f}%) | "
                f"log: {self.progress_state.get('log')} ===\n"
            )
            self._lines_since_clear = 0
        super().emit(record)
        self._lines_since_clear += 1


def setup_logging(terminal_refresh: int, progress_state: dict) -> logging.Logger:
    ensure_dirs()
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_path = LOGS_DIR / f"x_handles_{stamp}.log"
    progress_state["log"] = log_path.name
    logger = logging.getLogger("govt_x_handles")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = _ElapsedFormatter("%(asctime)s | +%(elapsed)s | %(levelname)s | %(message)s")
    for handler in (logging.FileHandler(log_path, encoding="utf-8"),
                    _ConsoleRefreshHandler(terminal_refresh, progress_state)):
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.info("Log file: %s", log_path)
    return logger


def build_queries(cfg: dict[str, Any]) -> list[tuple[str, str, str]]:
    out = [(q, "national", "") for q in cfg.get("national_queries") or []]
    for group, template in (cfg.get("ministry_query_templates") or {}).items():
        for ministry in cfg.get("ministries") or []:
            out.append((template.format(ministry=ministry), group, ""))
    for group, template in (cfg.get("state_query_templates") or {}).items():
        for state in cfg.get("states") or []:
            out.append((template.format(state=state), group, state))
    return out


def handle_from_url(url: str) -> str:
    parsed = urlparse(url or "")
    if parsed.netloc.lower() not in _X_HOSTS:
        return ""
    first = (parsed.path or "/").strip("/").split("/", 1)[0]
    if not first or first.lower() in _RESERVED or not _HANDLE_RE.match(first):
        return ""
    return first


def display_name_for(handle: str, title: str, snippet: str) -> str:
    """'Ministry of Education on X: "..."' or 'Ranjit Singh Deol (@RanjitSDeol) / X'."""
    m = re.search(rf"([^.\"(|·]{{2,60}}?)\s*\(@{re.escape(handle)}\)", f"{title} {snippet}", re.IGNORECASE)
    if m:
        return m.group(1).strip(" -:")
    m = re.match(r"(.{2,60}?) on X\s*:", title or "")
    return m.group(1).strip() if m else ""


def classify(handle: str, name: str, context: str) -> dict[str, Any]:
    label = f"{handle} {name}"
    if _MEDIA_RE.search(label):
        category = "media"
    elif _OFFICIAL_RE.search(label):
        category = "official"
    else:
        category = "person"
    return {
        "category": category,
        "is_education": int(bool(_EDU_RE.search(label) or _EDU_RE.search(context))),
        "is_skill": int(bool(_SKILL_RE.search(label) or _SKILL_RE.search(context))),
        "is_ias": int(bool(_IAS_RE.search(context))) if category == "person" else 0,
    }


def handles_from_hit(hit: dict[str, Any]) -> list[dict[str, Any]]:
    title, snippet = hit.get("title") or "", hit.get("snippet") or ""
    context = f"{title} {snippet}"
    out, seen = [], set()
    author = handle_from_url(hit["url"])
    if author:
        name = display_name_for(author, title, snippet)
        out.append({"handle": author, "source": "author", "display_name": name, "url": hit["url"],
                    "text": context, **classify(author, name, context)})
        seen.add(author.lower())
    for m in _MENTION_RE.finditer(context):
        handle = m.group(1)
        if handle.lower() in seen or handle.lower() in _RESERVED:
            continue
        seen.add(handle.lower())
        name = display_name_for(handle, title, snippet)
        out.append({"handle": handle, "source": "mention", "display_name": name, "url": hit["url"],
                    "text": context, **classify(handle, name, context)})
    return out


def govt_profile_labels(row: dict[str, Any]) -> dict[str, Any]:
    """Function(s), service, role and account type from the profile (search snippet if no profile)."""
    # NFKC: '𝗦chool 𝗘ducation' (styled letters in names) -> 'School Education'
    name = unicodedata.normalize("NFKC", row.get("profile_name") or row.get("display_name") or "")
    description = unicodedata.normalize("NFKC", row.get("description") or "")
    text = f"{row['handle']} {name} {description}"
    functions = [fn for fn, rx in _FUNCTION_RES if rx.search(text)]
    services = list(dict.fromkeys(_SERVICE_RE.findall(f"{name} {description}")))
    role, politician = "", False
    for role_name, rx, is_politician in _ROLE_RES:
        if rx.search(f"{name} {description}"):
            role, politician = role_name, is_politician
            break
    govt_badge = row.get("verified_type") == "Government"
    label = f"{row['handle']} {name}"
    if (_OFFICIAL_RE.search(label) or _GOVT_ORG_RE.search(label)) and not services:
        account_type = "govt_body"
    elif politician:
        account_type = "politician"
    elif services or role:
        account_type = "officer"
    elif govt_badge or (functions and row.get("image_shape") == "Square"):
        account_type = "govt_body"
    elif (row.get("category") == "media" or _MEDIA_RE.search(label)
          or (row.get("verified_type") == "Business" and re.search(r"news|media", description, re.IGNORECASE))):
        account_type = "media"
    else:
        account_type = "person"
    india = " ".join(str(row.get(k) or "") for k in ("location", "website", "description"))
    return {
        "account_type": account_type,
        "govt_functions": "; ".join(functions),
        "service": "; ".join(services),
        "is_retired": int(bool(services and _RETIRED_RE.search(row.get("description") or ""))),
        "role": role,
        "india_signal": int(bool(_INDIA_RE.search(india) or row.get("state"))),
    }


EXPORT_COLUMNS = [
    "handle", "profile_url", "name", "account_type", "govt_functions", "service", "role", "is_retired",
    "verified_type", "is_blue_verified", "followers", "following", "posts", "joined", "location", "website",
    "bio_links", "description", "image_shape", "affiliate_label", "is_protected", "profile_status",
    "india_signal", "category", "is_education", "is_skill", "is_ias", "hits", "state", "sample_text",
    "avatar_url", "banner_url", "rest_id", "found_at", "profile_fetched_at",
]


def export_handles(conn, path: Path, categories: list[str] | None, account_types: list[str] | None = None) -> int:
    where = f"WHERE h.category IN ({','.join('?' * len(categories))})" if categories else ""
    rows = conn.execute(
        f"""
        SELECT h.handle, h.profile_url, h.display_name, h.category, h.is_education, h.is_skill, h.is_ias,
               h.hits, h.state, h.sample_text, h.found_at,
               p.name AS profile_name, p.status AS profile_status, p.description, p.location, p.website,
               p.bio_links, p.followers, p.following, p.posts, p.joined, p.verified_type, p.is_blue_verified,
               p.is_protected, p.image_shape, p.affiliate_label, p.avatar_url, p.banner_url, p.rest_id,
               p.fetched_at AS profile_fetched_at
        FROM x_handles h LEFT JOIN x_profiles p ON p.handle_lc = h.handle_lc
        {where}
        ORDER BY CASE WHEN p.verified_type = 'Government' THEN 0 ELSE 1 END,
                 COALESCE(p.followers, -1) DESC, h.hits DESC
        """,
        categories or [],
    ).fetchall()
    path.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(EXPORT_COLUMNS)
        for r in rows:
            row = dict(r)
            if row["profile_status"] in ("not_found", "suspended"):
                continue
            row.update(govt_profile_labels(row))
            if account_types and row["account_type"] not in account_types:
                continue
            row["name"] = row["profile_name"] or row["display_name"]
            writer.writerow([row.get(c) for c in EXPORT_COLUMNS])
            written += 1
    return written


class ProfileFetcher:
    """Opens public x.com profiles one at a time; pauses on HTTP 429, gives up after a few pauses."""

    def __init__(self, conn, cfg: dict[str, Any], logger: logging.Logger):
        pcfg = cfg.get("profile_fetch") or {}
        self.conn = conn
        self.logger = logger
        self.enabled = bool(pcfg.get("enabled", True))
        self.delay = float(pcfg.get("delay_seconds", 2.0))
        self.timeout = float(pcfg.get("timeout", 20))
        self.pause = float(pcfg.get("rate_limit_pause_seconds", 900))
        self.max_pauses = int(pcfg.get("max_rate_limit_pauses", 4))
        self.pauses = 0
        self.fetched = 0
        self.client = new_client() if self.enabled else None

    def run(self, retry_failed: bool = False) -> int:
        """Fetch every handle without a profile. Returns profiles fetched this call."""
        if not self.enabled:
            return 0
        handles = pending_profiles(self.conn, retry_failed)
        done = 0
        for i, handle in enumerate(handles, 1):
            while True:
                try:
                    profile = fetch_profile(self.client, handle, self.timeout)
                    break
                except XRateLimited as exc:
                    self.pauses += 1
                    if self.pauses > self.max_pauses:
                        self.logger.info("x.com keeps rate-limiting (%s) — profile fetch off for this run; "
                                         "later: --profiles-only", exc)
                        self.enabled = False
                        return done
                    self.logger.info("x.com rate limit — pausing %.0f min (%s/%s)",
                                     self.pause / 60, self.pauses, self.max_pauses)
                    time.sleep(self.pause)
            save_profile(self.conn, handle, profile)
            done += 1
            self.fetched += 1
            if profile.get("status") == "ok":
                labels = govt_profile_labels({"handle": handle, "profile_name": profile.get("name"), **profile})
                self.logger.info(
                    "  [profile %s/%s] @%-16s %-10s %-11s %9s followers | %s | %s",
                    i, len(handles), handle, labels["account_type"], profile.get("verified_type") or "-",
                    f"{profile.get('followers') or 0:,}", (profile.get("name") or "")[:35],
                    labels["govt_functions"][:50] or "-",
                )
            else:
                self.logger.info("  [profile %s/%s] @%-16s %s %s", i, len(handles), handle, profile["status"],
                                 profile.get("error") or "")
            time.sleep(self.delay)
        return done


def print_status(conn) -> None:
    print("Govt X handles:")
    for k, v in stats(conn).items():
        print(f"  {k:22} {v}")
    top = conn.execute(
        "SELECT handle, display_name, category, hits FROM x_handles WHERE category != 'media' "
        "ORDER BY hits DESC LIMIT 15"
    ).fetchall()
    if top:
        print("\nMost seen (non-media):")
        for r in top:
            print(f"  @{r['handle']:16} {r['category']:9} x{r['hits']:<3} {(r['display_name'] or '')[:45]}")
    groups = conn.execute(
        "SELECT query_group, SUM(status = 'done'), COUNT(*) FROM search_queries GROUP BY 1 ORDER BY MIN(id)"
    ).fetchall()
    if groups:
        print("\nQueries by group (done / total):")
        for g in groups:
            print(f"  {g[0]:34} {g[1]:>4} / {g[2]}")


def main() -> int:
    ensure_dirs()
    parser = argparse.ArgumentParser(description="Find X handles + public profiles of Indian govt bodies and officers")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--config", type=Path, default=DEFAULT_SEARCH_CONFIG)
    parser.add_argument("--limit", type=int, default=0, help="Queries this run (0 = all pending)")
    parser.add_argument("--group", nargs="+", default=None,
                        help="Only these query groups (national, ministry, dept_health, officer_collector, ...)")
    parser.add_argument("--status", action="store_true", help="Show stats and exit")
    parser.add_argument("--export", type=Path, default=None, help="Export handles to CSV and exit")
    parser.add_argument("--category", nargs="+", default=None,
                        help="With --export: only these search categories (official person media)")
    parser.add_argument("--account-type", nargs="+", default=None,
                        choices=["govt_body", "officer", "politician", "person", "media"],
                        help="With --export: only these account types")
    parser.add_argument("--profiles-only", action="store_true",
                        help="No searches: only fetch x.com profiles not fetched yet")
    parser.add_argument("--no-profiles", action="store_true", help="Searches only, no x.com profile fetch")
    parser.add_argument("--retry-profiles", action="store_true", help="Also re-fetch profiles that failed")
    parser.add_argument("--terminal-refresh", type=int, default=None,
                        help="Clear the Terminal every N lines (0 = never; default from config)")
    args = parser.parse_args()

    conn = connect(resolve_project_path(args.db))
    if args.status:
        print_status(conn)
        return 0
    if args.export:
        path = resolve_project_path(args.export)
        print(f"Exported {export_handles(conn, path, args.category, args.account_type)} handles -> {path}")
        return 0

    cfg = load_search_config(resolve_project_path(args.config))
    if args.no_profiles:
        cfg.setdefault("profile_fetch", {})["enabled"] = False
    terminal_refresh = args.terminal_refresh if args.terminal_refresh is not None \
        else int(cfg.get("terminal_refresh", 500))
    progress_state: dict[str, Any] = {"done": 0, "total": 0}
    logger = setup_logging(terminal_refresh, progress_state)
    profiles = ProfileFetcher(conn, cfg, logger)
    started = time.time()
    if profiles.enabled:
        logger.info("Fetching x.com profiles not fetched yet ...")
        profiles.run(args.retry_profiles)
    if args.profiles_only:
        summary = stats(conn)
        logger.info("SUMMARY | profiles fetched this run: %s", profiles.fetched)
        for key, value in summary.items():
            logger.info("  %-22s %s", f"{key}:", value)
        conn.close()
        return 0

    added = queue_queries(conn, build_queries(cfg))
    if added:
        logger.info("Queued %s new search queries", added)
    queries = pending_queries(conn, args.group)
    if args.limit:
        queries = queries[: args.limit]
    target = len(queries)
    progress_state["total"] = target
    engines = tuple(cfg.get("engines") or ()) or None
    max_results = int(cfg.get("max_results", 20))
    logger.info("This run: %s queries | engines %s | profile fetch %s | terminal cleared every %s lines",
                target, ", ".join(engines or ("default",)), "on" if profiles.enabled else "off",
                terminal_refresh or "never")
    milestones = Milestones("Govt X handle search", cfg.get("notify_milestones") or [50, 75], log=logger.info)
    progress_every = int(cfg.get("progress_every") or 1000)

    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Started: Govt X handle search",
            f"This run: {target} | ntfy every {progress_every}",
            tags="hourglass_flowing_sand",
        )

    done = new_total = 0
    for q in queries:
        try:
            hits = multi_search.search(q["query"], max_results=max_results, engines=engines,
                                       log=lambda m: logger.debug(m))
        except SearchBlocked as exc:
            fail_query(conn, q["id"], f"blocked: {exc}")
            logger.info("Search engine paused too long — stopping; run again later to continue.")
            break
        new = 0
        for hit in hits:
            for h in handles_from_hit(hit):
                new += save_handle(conn, h, q["id"], q["state"] or "")
        finish_query(conn, q["id"], len(hits), new)
        done += 1
        new_total += new
        progress_state["done"] = done
        logger.info("[%s/%s %.0f%%] %2s results, %2s new handles | %s",
                    done, target, 100 * done / max(target, 1), len(hits), new, q["query"])
        if new:
            profiles.run()
        milestones.update(done, target, extra=f"New handles this run: {new_total}, "
                                              f"profiles fetched: {profiles.fetched}")
        if progress_every and done % progress_every == 0:
            if not os.environ.get("NTFY_OUTER_WRAP"):
                ntfy_notify(
                    f"Govt X handle search: {done}/{target}",
                    f"Progress: {done}/{target} | new handles {new_total}",
                    tags="chart_with_upwards_trend",
                )

    summary = stats(conn)
    logger.info("")
    logger.info("=" * SUMMARY_WIDTH)
    logger.info("SUMMARY | this run: %s queries, %s new handles, %s profiles fetched",
                done, new_total, profiles.fetched)
    for key, value in summary.items():
        logger.info("  %-22s %s", f"{key}:", value)
    logger.info("=" * SUMMARY_WIDTH)
    conn.close()
    if done:
        send_notification(
            f"Govt X handle search finished: {new_total} new handles from {done} queries",
            f"This run: {done}/{target} queries in {(time.time() - started) / 3600:.1f} h, "
            f"{new_total} new handles, {profiles.fetched} profiles fetched.\n\n"
            + "\n".join(f"{k}: {v}" for k, v in summary.items()),
            log=logger.info,
        )
    if not os.environ.get("NTFY_OUTER_WRAP"):
        ntfy_notify(
            "Finished: Govt X handle search",
            f"queries {done}, new handles {new_total}",
            tags="white_check_mark",
        )

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        send_notification("Govt X handle search stopped with an error", f"{type(exc).__name__}: {exc}")
        if not os.environ.get("NTFY_OUTER_WRAP"):
            ntfy_notify(
                "Failed: Govt X handle search",
                f"{type(exc).__name__}: {exc}",
                tags="x",
                priority="high",
            )
        raise
