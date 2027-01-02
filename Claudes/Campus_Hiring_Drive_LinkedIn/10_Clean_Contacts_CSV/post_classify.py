"""Post-level facts for the Campus contacts (user 2027-01-01): who posted it (College / Corporate), the organisation's
name, whether it is from India, and the date the post was PUBLISHED on LinkedIn.

- Post date: JSON-LD "datePublished" in saved_linkedin_posts/<id>.html; else decoded from the LinkedIn activity id in
  the post URL (id >> 22 = milliseconds since 1970). Empty when neither exists (e.g. a Google-snippet-only row).
- Hiring post or not (2027-01-01): not a hiring post -> left out. Same request.
- College / Corporate + organisation name + country: DeepSeek reads the FIRST 300 CHARACTERS of the post text (the
  whole text when it is shorter) and the poster's name. 15 posts per request, 6-15 s between requests (human pace).
- India: kept when DeepSeek says India, or the full post text / its emails / phones show India (+91 or an Indian mobile,
  .in domain, India / Indian states and cities, Rs / LPA / lakh ...). DROPPED when DeepSeek names another country and
  nothing in the post points to India. "Unknown" with no signal is kept (marked "Unknown").
- Cache: data/post_classes.db - every post is sent to DeepSeek once. Without a key / on an API error the post stays
  unclassified (the old rules decide, country "Unknown") and is tried again on the next run.
"""
from __future__ import annotations

import datetime as dt
import html as _html
import json
import random
import re
import sqlite3
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAVED = ROOT / "saved_linkedin_posts"
SAVED_PROFILES = ROOT / "saved_linkedin_profiles"
# LinkedIn profile links carry the member's country: https://in.linkedin.com/in/... = India (2027-01-01)
PREFIX_COUNTRY = {"in": "India", "uk": "United Kingdom", "us": "United States", "ca": "Canada", "au": "Australia",
                  "sg": "Singapore", "ae": "United Arab Emirates", "my": "Malaysia", "pk": "Pakistan", "bd": "Bangladesh",
                  "lk": "Sri Lanka", "np": "Nepal", "de": "Germany", "fr": "France", "nl": "Netherlands", "se": "Sweden",
                  "ie": "Ireland", "it": "Italy", "es": "Spain", "ch": "Switzerland", "za": "South Africa", "ng": "Nigeria",
                  "ke": "Kenya", "ph": "Philippines", "id": "Indonesia", "sa": "Saudi Arabia", "qa": "Qatar",
                  "nz": "New Zealand", "br": "Brazil", "mx": "Mexico", "jp": "Japan", "cn": "China", "hk": "Hong Kong",
                  "eg": "Egypt", "tr": "Turkey"}
DB = ROOT / "data" / "post_classes.db"
KEY = Path("/Volumes/Seagate/Claudes/keysai/deepseek_key.json")
HEAD_CHARS = 300          # 2027-01-01 user: 300 characters (was 200) for more confidence
BATCH = 15
GAP = (6, 15)

ACT_RE = re.compile(r"(?:activity|share|ugcPost)[-:](\d{15,20})")
INDIA_RE = re.compile(
    r"\b(india|indian|bharat|aicte|naac|nirf|ugc|iit|iim|nit|iiit|vtu|aktu|anna university|mumbai|delhi|new delhi|"
    r"bengaluru|bangalore|hyderabad|chennai|kolkata|pune|ahmedabad|jaipur|lucknow|noida|gurugram|gurgaon|indore|bhopal|"
    r"nagpur|chandigarh|coimbatore|kochi|thiruvananthapuram|visakhapatnam|vijayawada|patna|ranchi|bhubaneswar|guwahati|"
    r"dehradun|kanpur|varanasi|mysuru|mysore|surat|vadodara|nashik|aurangabad|madurai|trichy|tiruchirappalli|mangalore|"
    r"maharashtra|karnataka|tamil nadu|kerala|telangana|andhra pradesh|uttar pradesh|madhya pradesh|rajasthan|gujarat|"
    r"west bengal|bihar|odisha|punjab|haryana|uttarakhand|jharkhand|chhattisgarh|assam|goa|lpa|lakh|lakhs|crore|inr)\b"
    r"|₹|\+91|\brs\.?\s?\d", re.I)
IN_MOBILE_RE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
IN_DOMAIN_RE = re.compile(r"@[\w.-]+\.in\b", re.I)


def _db() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=30)
    c.execute("""create table if not exists posts (key text primary key, post_url text, post_date text, head text,
                 author text, type text, organisation text, country text, india text, reason text, classified_at text)""")
    have = {r[1] for r in c.execute("pragma table_info(posts)")}
    for col in ("author_url", "country_source", "org_source", "hiring", "hiring_action", "hiring_action_reason"):
        if col not in have:
            c.execute(f"alter table posts add column {col} text")
    c.commit()
    return c


def post_key(post_url: str, post_ids: str = "") -> str:
    m = ACT_RE.search(post_url or "") or re.search(r"(?<!\d)(\d{19})(?!\d)", post_ids or "")
    if m:
        return m.group(1)
    u = (post_url or "").strip()
    return "url:" + u if u.startswith("http") else ""


def date_from_id(key: str) -> str:
    if not key.isdigit():
        return ""
    try:
        d = dt.datetime.fromtimestamp((int(key) >> 22) / 1000, dt.timezone.utc)
        return d.date().isoformat() if 2015 <= d.year <= dt.date.today().year + 1 else ""
    except (ValueError, OverflowError, OSError):
        return ""


def from_saved_html(key: str) -> dict:
    """{text, date, author} from the saved post page (JSON-LD), or {}."""
    p = SAVED / f"{key}.html"
    if not key.isdigit() or not p.exists():
        return {}
    h = p.read_text(encoding="utf-8", errors="ignore")
    for m in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', h, re.S | re.I):
        try:
            data = json.loads(_html.unescape(m.group(1)))
        except Exception:  # noqa: BLE001
            continue
        for d in (data if isinstance(data, list) else [data]):
            if not isinstance(d, dict) or "articleBody" not in d and "datePublished" not in d:
                continue
            a = d.get("author") or {}
            a = a[0] if isinstance(a, list) and a else a
            return {"text": d.get("articleBody") or d.get("text") or "",
                    "date": (d.get("datePublished") or d.get("uploadDate") or "")[:10],
                    "author": (a.get("name") if isinstance(a, dict) else "") or "",
                    "author_url": (a.get("url") if isinstance(a, dict) else "") or ""}
    return {}


def prefix_country(url: str) -> str:
    m = re.match(r"https?://([a-z]{2})\.linkedin\.com/", url or "")
    return PREFIX_COUNTRY.get(m.group(1), "") if m else ""


def profile_company(profile_url: str) -> str:
    """The member's current company from their saved profile page (opened logged out): JSON-LD worksFor, else the page
    title 'Name - Company | LinkedIn' (not when that part is a place or 'Professional Profile'). '' if not known."""
    m = re.search(r"linkedin\.com/(in|company|school)/([^/?#]+)", profile_url or "")
    if not m:
        return ""
    p = SAVED_PROFILES / f"{m.group(1).lower()}_{m.group(2)}.html"
    if not p.exists():
        return ""
    h = p.read_text(encoding="utf-8", errors="ignore")
    if re.search(r"<title>\s*(sign up|sign in|linkedin login|join linkedin)", h, re.I):
        return ""
    for j in re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>', h, re.S):
        try:
            d = json.loads(_html.unescape(j))
        except Exception:  # noqa: BLE001
            continue
        for x in (d.get("@graph") if isinstance(d, dict) and d.get("@graph") else [d]):
            w = x.get("worksFor") if isinstance(x, dict) else None
            w = w[0] if isinstance(w, list) and w else w
            if isinstance(w, dict) and (w.get("name") or "").strip():
                return w["name"].strip()
    t = re.search(r"<title>(.*?)</title>", h, re.S)
    parts = [x.strip() for x in re.split(r"\s[-–|]\s", _html.unescape(t.group(1)))] if t else []
    if len(parts) >= 3 and parts[-1].lower() == "linkedin":
        c = parts[1]
        if not re.search(r"professional profile|\b(india|maharashtra|karnataka|pradesh|delhi|area)\b|,", c, re.I):
            return c[:100]
    return ""


def india_signal(text: str) -> bool:
    t = text or ""
    return bool(INDIA_RE.search(t) or IN_MOBILE_RE.search(t) or IN_DOMAIN_RE.search(t))


def _deepseek_client():
    try:
        k = json.loads(KEY.read_text(encoding="utf-8-sig"))
        from openai import OpenAI
        return (OpenAI(api_key=k["api_key"], base_url=(k.get("base_url") or "https://api.deepseek.com/v1"),
                       timeout=60.0, max_retries=1), k.get("model") or "deepseek-chat")
    except Exception as e:  # noqa: BLE001
        print(f"   (DeepSeek not available: {type(e).__name__}) - posts stay unclassified this run")
        return None, None


# 2027-01-01 (user): "hiring" must mean a concrete HIRING ACTION. Posts that only talk ABOUT the hiring world
# (news, opinions, tips, awards, "follow us" promotions) are NOT hiring. Non-campus and non-fresher hiring DO count.
HIRING_RULES = """  STRICT rule: "yes" ONLY when the post shows a clear, concrete ACTION by the poster that someone can act on or
  that actually took place. At least one of these must be in the post itself:
    * a way to act: an email address, phone number, apply link or form, "send / share your CV", "DM / comment to
      apply", "contact us / reach out at ...";
    * a job / internship opening the poster is filling now, for a named role (any level: campus, fresher or
      experienced hiring all count);
    * a recruitment / placement / hiring drive, walk-in or campus event that the poster is organising, has
      scheduled or has just held, with something concrete (date, venue, college or company named);
    * a college / placement cell inviting companies to recruit, or a company / recruiter inviting colleges / TPOs
      to set up placement drives - with a contact or a clear call to get in touch.
  "no" = everything without such an action, for example:
    * general commentary about placements, hiring, jobs, skills, AI, the job market, salaries or careers;
    * news (offers withdrawn, layoffs, hiring trends), opinions, motivation, greetings;
    * tips and advice (resume, interview, career, skills), even when they mention a company or "placement";
    * a personal award, achievement, gratitude or "selected at X" story, even when it mentions hiring;
    * placement statistics or success stories with no drive / event / contact / opening in the post;
    * "follow / join our network / page / group" for job updates; course, training, product or webinar promotion.
  Judge the MAIN purpose of the post, not single words like "hiring", "placement" or "selected". When there is no
  clear action, answer "no"."""

PROMPT = """You classify LinkedIn posts about campus hiring / placements. For each post you get the poster's name and
ONLY the first 300 characters of the post. Decide:
- "hiring": "yes" ONLY if the post contains a concrete HIRING ACTION; "no" otherwise:
""" + HIRING_RULES + """
- "type": "College" if the post is made by (or on behalf of) a college, university, school, institute or its
  placement / training cell / faculty / students; "Corporate" if made by (or on behalf of) a company, startup,
  recruiter, HR / talent team or staffing / training company; "Unclear" if you cannot tell.
- "organisation": the name of the college or the company the post is from (short official name), or "" if unknown.
- "country": the country the post is from ("India", another country name, or "Unknown").
Answer ONLY with a JSON array, one object per post, in the same order:
[{"n": 1, "hiring": "yes|no", "type": "...", "organisation": "...", "country": "..."}, ...]

Posts:
"""


def _classify_batch(client, model, items: list[dict]) -> list[dict]:
    lines = [f'{i}. poster: {it["author"] or "?"} | first 300 characters: {json.dumps(it["head"], ensure_ascii=False)}'
             for i, it in enumerate(items, 1)]
    r = client.chat.completions.create(model=model, temperature=0, max_tokens=1800,
                                       messages=[{"role": "user", "content": PROMPT + "\n".join(lines)}])
    txt = (r.choices[0].message.content or "").strip()
    txt = txt[txt.find("["): txt.rfind("]") + 1]
    out = json.loads(txt)
    return out if isinstance(out, list) else []


def ensure(posts: list[dict], log=print) -> dict[str, dict]:
    """posts: [{key, post_url, text, author}] -> {key: {date, type, organisation, country, india}} (from the cache;
    posts not classified yet are sent to DeepSeek first)."""
    con = _db()
    known = {r[0]: r for r in con.execute("select key, post_date, type, organisation, country, india from posts "
                                          "where type is not null and hiring is not null")}
    todo, seen = [], set()
    for p in posts:
        k = p["key"]
        if not k or k in known or k in seen:
            continue
        seen.add(k)
        s = from_saved_html(k)
        text = (s.get("text") or p.get("text") or "").strip()
        author = s.get("author") or p.get("author") or ""
        author_url = s.get("author_url") or ""
        date = s.get("date") or date_from_id(k)
        head = re.sub(r"\s+", " ", text)[:HEAD_CHARS]          # first 300 CHARACTERS (all of it when shorter)
        con.execute("insert or ignore into posts(key, post_url, post_date, head, author) values (?,?,?,?,?)",
                    (k, p.get("post_url", ""), date, head, author))
        con.execute("update posts set post_date=coalesce(nullif(post_date,''), ?), head=?, author=?, author_url=? "
                    "where key=?", (date, head, author, author_url, k))
        todo.append({"key": k, "head": head, "author": author, "full": text})
    con.commit()
    todo = [t for t in todo if t["head"]]
    if todo:
        client, model = _deepseek_client()
        if client:
            log(f"   DeepSeek: classifying {len(todo)} new post(s), {BATCH} per request, {GAP[0]}-{GAP[1]} s apart")
            for b in range(0, len(todo), BATCH):
                chunk = todo[b: b + BATCH]
                if b:
                    time.sleep(random.uniform(*GAP))
                try:
                    res = _classify_batch(client, model, chunk)
                except Exception as e:  # noqa: BLE001
                    log(f"   DeepSeek request failed ({type(e).__name__}: {str(e)[:80]}) - these stay unclassified")
                    continue
                for i, it in enumerate(chunk):
                    a = next((x for x in res if isinstance(x, dict) and int(x.get("n", -1) or -1) == i + 1), None) \
                        or (res[i] if i < len(res) and isinstance(res[i], dict) else None)
                    if not a:
                        continue
                    typ = a.get("type") if a.get("type") in ("College", "Corporate", "Unclear") else "Unclear"
                    country = (a.get("country") or "Unknown").strip() or "Unknown"
                    if country.lower() == "india" or india_signal(it["full"] + " " + it["author"]):
                        india = "yes"
                    elif country.lower() in ("unknown", ""):
                        india = "unknown"
                    else:
                        india = "no"
                    hiring = "no" if str(a.get("hiring", "")).strip().lower() == "no" else "yes"
                    con.execute("update posts set type=?, organisation=?, country=?, india=?, hiring=?, reason=?, "
                                "classified_at=?, country_source=NULL, org_source=NULL where key=?",
                                (typ, (a.get("organisation") or "").strip()[:120], country, india, hiring,
                                                "deepseek first 300 characters",
                                                dt.datetime.now().isoformat(timespec="seconds"), it["key"]))
                con.commit()
    _second_pass(con, log)
    _action_pass(con, log)
    out = {}
    for r in con.execute("select key, post_date, type, organisation, country, india, hiring, length(coalesce(head,'')), "
                         "hiring_action from posts"):
        # 2027-01-01: a very short post ("Great opportunity") is too little to judge - never left out as "not hiring"
        # ... unless the strict hiring-action check (user-approved) said "no"
        keep_short = (r[7] or 0) < 60 and r[8] != "no"
        out[r[0]] = {"date": r[1] or "", "type": r[2] or "", "organisation": r[3] or "", "country": r[4] or "",
                     "india": r[5] or "", "hiring": "" if keep_short else (r[6] or "")}
    con.close()
    return out


ORG_PROMPT = """For each LinkedIn post below (by a company / recruiter), give the name of the COMPANY the post is from or
hiring for - as written in the post (short official name), or "" if the post does not name one. Answer ONLY with a JSON
array in the same order: [{"n": 1, "organisation": "..."}, ...]

Posts:
"""

COUNTRY_PROMPT = """For each organisation below (a company, college or university), give the country where it is based
("India", another country name, or "Unknown" if you do not know it). Answer ONLY with a JSON array in the same order:
[{"n": 1, "country": "..."}, ...]

Organisations:
"""


def _ask(client, model, prompt: str, lines: list[str]) -> list[dict]:
    r = client.chat.completions.create(model=model, temperature=0, max_tokens=1800,
                                       messages=[{"role": "user", "content": prompt + "\n".join(lines)}])
    txt = (r.choices[0].message.content or "").strip()
    out = json.loads(txt[txt.find("["): txt.rfind("]") + 1])
    return out if isinstance(out, list) else []


def _pick(res: list, i: int):
    return next((x for x in res if isinstance(x, dict) and int(x.get("n", -1) or -1) == i + 1), None) \
        or (res[i] if i < len(res) and isinstance(res[i], dict) else None)


ACTION_PROMPT = """For each LinkedIn post below, decide whether it contains a concrete HIRING ACTION.
""" + HIRING_RULES + """
Answer ONLY with a JSON array, one object per post, in the same order:
[{"n": 1, "hiring": "yes|no", "reason": "at most 12 words"}, ...]

Posts:
"""


def _action_pass(con, log=print) -> None:
    """2027-01-01 (user): second, stricter check of every post DeepSeek called hiring - it reads up to 1000
    characters (saved page, else the cached start). "no" -> the post is left out as not hiring. Each post once."""
    rows = con.execute("select key, author, coalesce(head,'') from posts where hiring='yes' "
                       "and hiring_action is null").fetchall()
    if not rows:
        return
    client, model = _deepseek_client()
    if not client:
        return
    items = [(k, a or "?", re.sub(r"\s+", " ", from_saved_html(k).get("text", "") or h)[:1000]) for k, a, h in rows]
    log(f"   DeepSeek: hiring-action check for {len(items)} post(s), {BATCH} per request, {GAP[0]}-{GAP[1]} s apart")
    flipped = 0
    for b in range(0, len(items), BATCH):
        chunk = items[b: b + BATCH]
        if b:
            time.sleep(random.uniform(*GAP))
        try:
            res = _ask(client, model, ACTION_PROMPT,
                       [f"{i}. poster: {a} | post: {json.dumps(t, ensure_ascii=False)}"
                        for i, (_, a, t) in enumerate(chunk, 1)])
        except Exception as e:  # noqa: BLE001
            log(f"   DeepSeek request failed ({type(e).__name__}) - these are checked next run")
            continue
        for i, (k, _, _) in enumerate(chunk):
            got = _pick(res, i)
            if not got:
                continue
            verdict = "no" if str(got.get("hiring", "")).strip().lower() == "no" else "yes"
            con.execute("update posts set hiring_action=?, hiring_action_reason=? where key=?",
                        (verdict, (got.get("reason") or "").strip()[:200], k))
            if verdict == "no":
                con.execute("update posts set hiring='no' where key=?", (k,))
                flipped += 1
        con.commit()
    log(f"   hiring-action check: {flipped} post(s) now counted as not hiring")


def _second_pass(con, log=print) -> None:
    """2027-01-01 (user): fill the gaps.
    1. Country from the poster's profile link (in.linkedin.com = India) when DeepSeek said Unknown.
    2. Corporate posts without an organisation: DeepSeek reads the FULL post (first 1500 characters) for the company.
    3. Still Unknown: DeepSeek gives the country of the organisation by its name.
    Each post is asked once (org_source / country_source remember it)."""
    for (k,) in con.execute("select key from posts where author_url is null").fetchall():
        con.execute("update posts set author_url=? where key=?", (from_saved_html(k).get("author_url", ""), k))
    for k, url, country in con.execute("select key, author_url, country from posts where type is not null").fetchall():
        pcn = prefix_country(url)
        if pcn and (country or "Unknown") == "Unknown":
            con.execute("update posts set country=?, india=?, country_source='profile link' where key=?",
                        (pcn, "yes" if pcn == "India" else "no", k))
        elif pcn == "India":
            con.execute("update posts set india='yes' where key=? and india <> 'yes'", (k,))
    con.commit()
    # 2027-01-01: 'no text' (saved page had no text) is asked again once, with the cached post start ('head')
    need_org = con.execute("select key from posts where type='Corporate' and coalesce(organisation,'')='' "
                           "and (org_source is null or org_source='no text')").fetchall()
    heads = dict(con.execute("select key, coalesce(head,'') from posts").fetchall())

    def need_cty():
        return con.execute("select key, organisation from posts where type is not null and "
                           "coalesce(country,'Unknown')='Unknown' and coalesce(organisation,'')<>'' "
                           "and country_source is null").fetchall()
    if not need_org and not need_cty():
        return
    client, model = _deepseek_client()
    if not client:
        return
    first = True
    if need_org:
        items = [(k, re.sub(r"\s+", " ", from_saved_html(k).get("text", "") or heads.get(k, "") or "")[:1500])
                 for (k,) in need_org]
        items = [x for x in items if x[1]]
        log(f"   DeepSeek: company name from the full post for {len(items)} corporate post(s)")
        for b in range(0, len(items), BATCH):
            chunk = items[b: b + BATCH]
            if not first:
                time.sleep(random.uniform(*GAP))
            first = False
            try:
                res = _ask(client, model, ORG_PROMPT,
                           [f"{i}. {json.dumps(t, ensure_ascii=False)}" for i, (_, t) in enumerate(chunk, 1)])
            except Exception as e:  # noqa: BLE001
                log(f"   DeepSeek request failed ({type(e).__name__})")
                continue
            for i, (k, _) in enumerate(chunk):
                org = (((_pick(res, i) or {}).get("organisation")) or "").strip()[:120]
                con.execute("update posts set organisation=?, org_source=? where key=?",
                            (org, "deepseek full post" if org else "none found", k))
            con.commit()
        for (k,) in need_org:
            con.execute("update posts set org_source=case when org_source is null or org_source='no text' "
                        "then 'no text (asked again)' else org_source end where key=? "
                        "and coalesce(organisation,'')=''", (k,))
        con.commit()
    items = need_cty()
    if items:
        log(f"   DeepSeek: country of {len(items)} organisation(s) with no country yet")
        for b in range(0, len(items), BATCH):
            chunk = items[b: b + BATCH]
            if not first:
                time.sleep(random.uniform(*GAP))
            first = False
            try:
                res = _ask(client, model, COUNTRY_PROMPT, [f"{i}. {o}" for i, (_, o) in enumerate(chunk, 1)])
            except Exception as e:  # noqa: BLE001
                log(f"   DeepSeek request failed ({type(e).__name__})")
                continue
            for i, (k, _) in enumerate(chunk):
                c = (((_pick(res, i) or {}).get("country")) or "Unknown").strip() or "Unknown"
                india = "yes" if c.lower() == "india" else ("unknown" if c.lower() == "unknown" else "no")
                if india == "no" and india_signal(from_saved_html(k).get("text", "")):
                    india = "yes"                          # the post itself points to India
                con.execute("update posts set country=?, india=?, country_source='deepseek organisation' where key=?",
                            (c, india, k))
            con.commit()


if __name__ == "__main__":      # python3 post_classify.py  -> show the cache
    c = _db()
    for row in c.execute("select type, india, count(*) from posts group by 1, 2 order by 3 desc"):
        print(row)
