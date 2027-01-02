"""
Script 10 - clean the campus contacts (Mac rewrite, 2026-12-21; Sandeep's rules and answers of 21 Dec).

Reads every csv/campus_contacts_HHMM.csv (the raw extracts), merges them (cumulative), cleans them and writes
    csv/campus_contacts_clean.csv     College + Corporate rows  <- sent on Telegram, input for WhatsApp
    csv/campus_contacts_unclear.csv   Unclear rows (kept separately for now - user 2026-12-21)
The raw files are never changed. Hand fixes: overrides.csv (Key, Field, Value, Reason; Key = end of the
profile URL, or name:<Name>, or college:<College value>). A fix with a reason is written to Notes.

Columns: Record Type, Name, College, Salutation, Email 1, Email 2, Phone 1, Phone 2, Phone 3, Phone Status,
Profile URL, Original likely type, Notes, then the extractor's other columns.

Rules (user 2026-12-21; they apply to every future extract):
- Record Type College / Corporate / Unclear, from the context:
    * a hiring requirement is always posted by a corporate; training institutes are corporates
    * a college name never ends with ".com"; an email on a company's own .com domain is not a college
    * college evidence: an .ac.in / .edu / .edu.in email, an institution name, a placement-cell post
      inviting companies ("our students", "campus placement for our batch" ...)
    * Unclear = individual commentators, job seekers, students, news commentary, LinkedIn sign-in pages
- College: cut where the name ends (", we would ...", " and coordinated ..."); a person's name or a
  bare short name is "not clear"; open brackets closed; "(from email)" tokens -> known name or "not clear"
- Names: people "Title Case" (never ALL CAPS); colleges in title case but short forms (IIT, NIT, RGPV ...)
  stay in capitals
- Emails lower-cased; two emails of one person -> Email 1 / Email 2 (one row per person)
- Phones: Phone 1-3, "98765 43210" (mobile) / "0755 2345678" (landline), no +91; Phone Status
  available-mobile / available-landline / not available (mobile wins)
- the LinkedIn share menu read as a comment by "Copy" is dropped; sign-in page text is cleared, with a note
    python3 clean_contacts.py              # writes the two files, prints the counts
    python3 clean_contacts.py --check FILE # compare with a hand-cleaned file (e.g. campus_contacts_1401_clean.csv)
"""
from __future__ import annotations
import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import post_classify as pc   # noqa: E402  DeepSeek type / organisation / country + the post's date (2027-01-01)
ROOT = HERE.parent
CSV_DIR = ROOT / "csv"
OUT = CSV_DIR / "campus_contacts_clean.csv"
OUT_UNCLEAR = CSV_DIR / "campus_contacts_unclear.csv"
# 2027-01-01 (user): separate files for colleges and corporates, posts not from India left out, the post's own date.
OUT_COLLEGES = CSV_DIR / "campus_contacts_colleges.csv"
OUT_CORPORATES = CSV_DIR / "campus_contacts_corporates.csv"
OUT_NOT_INDIA = CSV_DIR / "campus_contacts_not_india.csv"
OUT_NOT_HIRING = CSV_DIR / "campus_contacts_not_hiring.csv"   # 2027-01-01: not a hiring post
POST_COLS = ["Post Date", "Organisation", "Post Country"]
# Corporates file (user 2027-01-01): for the website - the company and its post, no phone / email / phone status /
# Status / Found in / Source file / Post IDs / Saved Profile.
CORP_FIELDS = ["Record Type", "Corporate Name", "Name", "Profile URL", "Post Date", "Post URL", "Poster / Title",
               "Text", "Post Country", "Extracted on", "Last seen on", "Notes"]
NOT_INDIA_ROWS: list[dict] = []
NOT_HIRING_ROWS: list[dict] = []
OVERRIDES = HERE / "overrides.csv"
# 2027-01-01 (user): hand-made hiring decisions for single posts - win over DeepSeek. Columns: Post (link or the
# 19-digit post ID), Decision ("hiring" / "not hiring"), Reason. Add a line, then rebuild.
MANUAL_HIRING = HERE / "manual_hiring.csv"


def load_manual_hiring() -> dict[str, tuple[str, str]]:
    """{post key: ("yes"|"no", reason)} from manual_hiring.csv."""
    out: dict[str, tuple[str, str]] = {}
    if not MANUAL_HIRING.exists():
        return out
    with MANUAL_HIRING.open(encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            post, dec = (r.get("Post") or "").strip(), (r.get("Decision") or "").strip().lower()
            if not post or post.startswith("#") or dec not in ("hiring", "not hiring"):
                continue
            key = pc.post_key(post, post)
            if key:
                out[key] = ("yes" if dec == "hiring" else "no", (r.get("Reason") or "").strip())
    return out
NOT_CLEAR = "not clear"
FRONT = ["Record Type", "Name", "College", "Salutation", "Email 1", "Email 2", "Phone 1", "Phone 2", "Phone 3",
         "Phone Status", "Profile URL", "Original likely type", "Notes"]
DROP = {"Phone", "Email", "Likely type", "Record type", "Number type"}

FREE_MAIL = {"gmail.com", "yahoo.com", "yahoo.co.in", "outlook.com", "hotmail.com", "rediffmail.com", "live.com",
             "icloud.com", "protonmail.com", "ymail.com", "aol.com", "zoho.com", "mail.com", "gmx.com"}
EDU_DOMAIN = re.compile(r"(\.ac\.in|\.edu\.in|\.edu|\.ac\.[a-z]{2}|\.res\.in|\.ernet\.in)$", re.I)
INSTITUTION = re.compile(r"\b(universit(y|ies)|college|institut(e|es|ion|ions)|school of|polytechnic|vidyapeeth|"
                         r"vidyapith|mahavidyalaya|iit|nit|iiit|iim|iiest|campus|engineering|deemed|faculty of|"
                         r"foet|school|academy of|gurukul|group of (colleges|institutions)|rgpv|aktu|lnct|"
                         r"placement (cell|office|department)|training (&|and) placement|bba|mba|b\.?tech)\b", re.I)
TRAINING = re.compile(r"\b(academy|training(?!\s*(&|and)\s*placement)|consultanc(y|ies)|consultants?|solutions|technologies|infotech|pvt|"
                      r"private limited|ltd|llp|placement services|staffing|recruit(ment|ers)?|hr services|"
                      r"job consultancy|edtech|learning hub|skills? (hub|centre|center))\b", re.I)
HIRING = re.compile(r"\b(we('| a)re hiring|hiring for|now hiring|job (role|title|description|opening)|openings?|"
                    r"vacanc(y|ies)|ctc|package|salary|stipend|eligibility|eligible|apply (now|here|at)|"
                    r"walk-?in|recruitment drive|hiring drive|send (your )?(cv|resume)|share (your )?(cv|resume)|"
                    r"interested (candidates|colleges)|calling all tpos|connecting with colleges|tpos?\b|"
                    r"placement officers?|campus partners?)\b", re.I)
COLLEGE_POST = re.compile(r"\b(our students|our (graduating|final[- ]year|outgoing) batch|inviting (companies|"
                          r"recruiters|corporates)|placement cell (of|at)|training (&|and) placement (cell|office) of|"
                          r"we (invite|welcome) (companies|recruiters|corporates)|campus recruitment at our|"
                          r"our (institute|college|university))\b", re.I)
UNIVERSITY = re.compile(r"\b(universit(y|ies)|college of|institute of|higher learning|polytechnic)\b", re.I)
COMPANY_NAME = re.compile(r"^(the connected college|campus placement|career and campus)|\b(careers?|connect(ed)?|"
                          r"campus india|jobs|hiring|talent)\b(?!.*\b(universit|institute|college of)\b)", re.I)
SIGNIN = re.compile(r"join linkedin now|sign up \| linkedin|sign in to (view|see)|agree & join linkedin|"
                    r"new to linkedin\? join now|forgot password", re.I)
SHARE_MENU = re.compile(r"linkedin\s+facebook\s+(x|twitter)\b.*report this (comment|post)", re.I | re.S)
ABBREV_OK = re.compile(r"^(?:[A-Z]{2,6}|[A-Z]\.(?:[A-Z]\.)+|[A-Z]{1,4}-[A-Z]{1,4}|[A-Z]+\d+)$")   # IIT, RGPV, B.TECH, NIT-K
SMALL = {"of", "and", "for", "the", "in", "at", "&", "de", "da", "di"}
DOMAIN_NAMES = {        # "(from email)" tokens -> college names; extend when new ones appear
    "lpu": "Lovely Professional University", "iimshillong": "IIM Shillong",
    "galgotiasuniversity": "Galgotias University", "amity": "Amity University", "klh": "KL University",
    "riimpune": NOT_CLEAR, "rathinam": NOT_CLEAR, "ganganstitute": NOT_CLEAR,
}
CUT_AT = re.compile(r"(,\s*(we|i|our|who|which|and|please|kindly)\b|\s+(we|and|who|which|where|for|to|is|has|"
                    r"would|will|are|coordinated|looking|organis|organiz|inviting|invites)\b)", re.I)


# ------------------------------------------------------------------ phones
def split_numbers(cell: str) -> list[str]:
    out: list[str] = []
    for chunk in re.split(r"[;,/|]|\bor\b|\band\b", cell or ""):
        digits = re.sub(r"\D", "", chunk)
        if not digits:
            continue
        parts = [digits]
        if len(digits) >= 20 and len(digits) % 10 == 0 and all(digits[i] in "6789" for i in range(0, len(digits), 10)):
            parts = [digits[i:i + 10] for i in range(0, len(digits), 10)]
        for d in parts:
            if len(d) == 12 and d.startswith("91"):
                d = d[2:] if d[2] in "6789" else "0" + d[2:]
            elif len(d) == 13 and d.startswith("091"):
                d = d[3:]
            elif len(d) == 11 and d.startswith("0") and d[1] in "6789":
                d = d[1:]
            if d and d not in out:
                out.append(d)
    return out


def kind(d: str) -> str:
    if len(d) == 10 and d[0] in "6789":
        return "mobile"
    if d.startswith(("1800", "1860")):
        return "toll-free"
    if (d.startswith("0") and 10 <= len(d) <= 12) or len(d) in (6, 7, 8):
        return "landline"
    return "other"


def fmt(d: str) -> str:
    k = kind(d)
    if k == "mobile":
        return f"{d[:5]} {d[5:]}"
    if k == "landline" and d.startswith("0"):
        std = 3 if d[1:3] in ("11", "20", "22", "33", "40", "44", "79", "80") else 4
        return f"{d[:std]} {d[std:]}"
    return d


def phone_status(nums: list[str]) -> str:
    ks = {kind(n) for n in nums}
    if "mobile" in ks:
        return "available-mobile"
    if ks & {"landline", "toll-free"}:
        return "available-landline"
    return "not available"


# ------------------------------------------------------------------ names
def cap_word(w: str, keep_abbrev: bool) -> str:
    if not w:
        return w
    core = re.sub(r"[^A-Za-z.\-0-9]", "", w)
    if keep_abbrev and core and ABBREV_OK.match(core):
        return w
    if "-" in w:
        return "-".join(cap_word(p, keep_abbrev) for p in w.split("-"))
    if re.match(r"^[A-Za-z]\.([A-Za-z]\.)*$", w):          # initials A.K.
        return w.upper()
    return w[:1].upper() + w[1:].lower()


def person_case(name: str) -> str:
    n = re.sub(r"\s+", " ", (name or "")).strip()
    n = re.sub(r"[’']s Post$", "", n)                         # "Shubhangi Hans' Post"
    n = re.sub(r"'\s*Post$", "", n)
    if len(n) > 30:                                           # 'HR Srinivasan - Premium MNC Job Consultancy ...'
        for sep in (" - ", " | ", " l ", " – "):
            if sep in n:
                n = n.split(sep, 1)[0].strip()
                break
    if n and (n.isupper() or n.islower()):                    # only ALL CAPS / all lower are changed
        n = " ".join(cap_word(w, keep_abbrev=False) for w in n.split(" "))
    return n


def college_case(c: str) -> str:
    if not c or c == NOT_CLEAR:
        return c
    words = c.split(" ")
    if not (c.isupper() or c.islower()):
        return c                                              # mixed case: as written on LinkedIn
    out = []
    for i, w in enumerate(words):
        lw = w.lower()
        if i and lw in SMALL:
            out.append(lw)
        elif c.isupper() and len(re.sub(r"[^A-Za-z]", "", w)) <= 4:
            out.append(w)                                     # IIT, RTU, IET, KL ... stay short forms
        else:
            out.append(cap_word(w, keep_abbrev=False))
    return " ".join(out)


def clean_college(c: str) -> tuple[str, str]:
    """(college, note)"""
    c = re.sub(r"\s+", " ", (c or "")).strip(" ,.-")
    if not c:
        return "", ""
    m = re.match(r"^(.*?)\s*\(from email\)$", c, re.I)
    if m:
        tok = m.group(1).strip().lower()
        name = DOMAIN_NAMES.get(tok)
        if name is None:
            return NOT_CLEAR, f"College guessed from the email domain '{tok}' - not clear"
        return name, ("" if name == NOT_CLEAR else f"College from the email domain ({tok})")
    if re.search(r"\.(com|co|in|net|org|io|ai)$", c, re.I) and not INSTITUTION.search(c):
        return "", "A college name never ends with .com - cleared"
    cut = CUT_AT.search(c)
    note = ""
    if cut and cut.start() > 6:
        c, note = c[:cut.start()].strip(" ,.-"), "College name cut where the sentence starts"
    if c.count("(") > c.count(")"):
        c += ")"
    if not INSTITUTION.search(c) and not re.search(r"\b[A-Z]{2,6}\b", c):
        return NOT_CLEAR, "College field looked like a person's name - not clear"
    if len(c) < 4 or c.lower() in ("govt", "government", "institutions"):
        return NOT_CLEAR, "College name too short - not clear"
    if re.match(r"^(institutions?|university|college),", c, re.I):
        return NOT_CLEAR, f"College name cut short ('{c}') - not clear"
    return college_case(c), note


# ------------------------------------------------------------------ record type
def domain(email: str) -> str:
    return email.split("@", 1)[1].lower() if "@" in (email or "") else ""


def corp_mail_of(doms: list[str], college: str) -> bool:
    """A company's own email domain - not a free mail, not .ac.in/.edu, and not the college's own domain
    (lpu.co.in for Lovely Professional University: the domain shares letters with the college's short name)."""
    initials = "".join(w[0] for w in re.findall(r"[A-Za-z]+", college or "") if w.lower() not in SMALL).lower()
    words = {w.lower() for w in re.findall(r"[A-Za-z]{3,}", college or "")}
    for d in doms:
        if d in FREE_MAIL or EDU_DOMAIN.search(d):
            continue
        base = d.split(".")[0]
        if base and (base in words or (initials and (base.startswith(initials[:3]) or initials.startswith(base)))):
            continue
        return True
    return False


def record_type(r: dict, college: str, emails: list[str]) -> tuple[str, str]:
    """(type, reason)"""
    text = r.get("Text", "") or ""
    likely = (r.get("Likely type") or "").lower()
    found = (r.get("Found in") or "").lower()
    name = r.get("Name", "") or ""
    doms = [domain(e) for e in emails if domain(e)]
    edu = any(EDU_DOMAIN.search(d) for d in doms)
    corp_mail = corp_mail_of(doms, college)
    if SIGNIN.search(text) and not edu and not (college and college != NOT_CLEAR) and not INSTITUTION.search(name):
        return "Unclear", "LinkedIn sign-in page"
    if COMPANY_NAME.search(name):
        return "Corporate", "company name"
    for t in (name, college or ""):
        if TRAINING.search(t) and not UNIVERSITY.search(t):
            return "Corporate", "training institute / company"
    if edu:
        return "College", "college email domain"
    has_college = bool(college and college != NOT_CLEAR)
    if INSTITUTION.search(name) and not COMPANY_NAME.search(name):
        return "College", "posted / written by an institution"
    if has_college and (INSTITUTION.search(college) or not corp_mail_of(doms, college)):
        return "College", "at a college (from the post / comment)"
    if college == NOT_CLEAR and likely.startswith("college") and not corp_mail:
        return "College", "at a college (which college is not clear)"
    if "post" in found:
        if COLLEGE_POST.search(text) and not corp_mail:
            return "College", "a college's own post (inviting companies)"
        if HIRING.search(text) or likely.startswith(("poster", "company")) or corp_mail:
            return "Corporate", "hiring requirement posted by a company"
        return "Unclear", "post without a clear hiring requirement"
    if corp_mail:
        return "Corporate", "company email domain"
    if likely.startswith("college - staff") or likely.startswith("college - placement"):
        return "College", "college staff / placement cell"
    if likely.startswith("student"):
        return "Unclear", "student"
    return "Unclear", "individual commenter"


# ------------------------------------------------------------------ merge
def person_key(r: dict) -> str:
    url = (r.get("Profile URL") or "").strip().lower().rstrip("/")
    if url:
        return "u:" + url
    return "n:" + re.sub(r"\s+", " ", (r.get("Name") or "").strip().lower()) + "|" + (r.get("College") or "").strip().lower()


def load_overrides() -> list[dict]:
    if not OVERRIDES.exists():
        return []
    with OVERRIDES.open(encoding="utf-8-sig", newline="") as fh:
        return [o for o in csv.DictReader(fh) if (o.get("Key") or "").strip() and not o["Key"].startswith("#")]


def override_matches(key: str, row: dict) -> bool:
    k = key.strip()
    if k.lower().startswith("name:"):
        return row["Name"].strip().lower() == k[5:].strip().lower()
    if k.lower().startswith("college:"):
        return row["College"].strip().lower() == k[8:].strip().lower()
    return (row.get("Profile URL") or "").rstrip("/").lower().endswith(k.lower().rstrip("/"))


def raw_files(extra: list[Path] | None = None) -> list[Path]:
    fs = [f for f in CSV_DIR.glob("campus_contacts_*.csv")
          if not f.name.startswith("._") and not re.search(r"_(clean|unclear|cumulative)\.csv$", f.name)]
    return sorted(fs + (extra or []), key=lambda f: f.stat().st_mtime)


def build(files: list[Path], classify: bool = True) -> tuple[list[dict], list[dict], list[str]]:
    """classify=False: the old rules only (no DeepSeek, no India filter) - used by --check."""
    groups: dict[str, dict] = {}
    cols: list[str] = []
    posts_seen: list[dict] = []
    for f in files:
        with f.open(encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                # 2027-01-01: rows made from macOS "._" companion files (exFAT disk) are no real posts
                if (r.get("Post URL") or "").startswith("file:._") or (r.get("Source file") or "").startswith("._"):
                    continue
                if classify and "post" in (r.get("Found in") or "").lower():
                    posts_seen.append({"key": pc.post_key(r.get("Post URL", ""), r.get("Post IDs", "")),
                                       "post_url": r.get("Post URL", ""), "text": r.get("Text", ""),
                                       "author": r.get("Name", "")})
                for c in r:
                    if c and c not in cols:
                        cols.append(c)
                name = (r.get("Name") or "").strip()
                if name.lower() == "copy" or SHARE_MENU.search(r.get("Text", "") or ""):
                    continue                                   # LinkedIn share menu, not a person
                k = person_key(r)
                g = groups.setdefault(k, {"row": {}, "emails": [], "phones": []})
                old = g["row"]
                newer = (r.get("Last seen on") or "") >= (old.get("Last seen on") or "")
                base, top = (old, r) if newer else (r, old)
                g["row"] = {c: ((top.get(c) or "").strip() or (base.get(c) or "").strip()) for c in set(base) | set(top)}
                for e in re.split(r"[;,\s]+", (r.get("Email") or "").lower()):
                    if "@" in e and e not in g["emails"]:
                        g["emails"].append(e)
                for p in split_numbers(r.get("Phone", "")):
                    if p not in g["phones"]:
                        g["phones"].append(p)
    # one person = one row: a row without a profile link joins the row WITH a link for the same name
    by_name: dict[str, str] = {}
    for k, g in groups.items():
        if k.startswith("u:"):
            by_name.setdefault(re.sub(r"\s+", " ", (g["row"].get("Name") or "").strip().lower()), k)
    for k in [k for k in groups if k.startswith("n:")]:
        target = by_name.get(k[2:].split("|")[0])
        if target:
            g, t = groups.pop(k), groups[target]
            t["row"] = {c: (t["row"].get(c) or g["row"].get(c) or "") for c in set(t["row"]) | set(g["row"])}
            t["emails"] += [e for e in g["emails"] if e not in t["emails"]]
            t["phones"] += [p for p in g["phones"] if p not in t["phones"]]
    rest = [c for c in cols if c not in FRONT and c not in DROP and c not in POST_COLS]
    overrides = load_overrides()
    classes = pc.ensure(posts_seen) if classify else {}
    if classify:
        for key, (hiring, reason) in load_manual_hiring().items():   # 2027-01-01 user: hand decisions win
            classes.setdefault(key, {})
            classes[key] = {**classes[key], "hiring": hiring, "manual": reason or "manual decision"}
    NOT_INDIA_ROWS.clear()
    NOT_HIRING_ROWS.clear()
    out_main, out_unclear = [], []
    for g in groups.values():
        r = g["row"]
        notes = [n for n in [(r.get("Notes") or "").strip()] if n]
        college, cnote = clean_college(r.get("College", ""))
        if cnote:
            notes.append(cnote)
        text = r.get("Text", "") or ""
        if SIGNIN.search(text):
            r["Text"] = ""
            notes.append("Post text not captured (LinkedIn sign-in page)")
        rtype, why = record_type({**r, "Text": text}, college, g["emails"])
        pkey = pc.post_key(r.get("Post URL", ""), r.get("Post IDs", ""))
        info = classes.get(pkey, {})
        is_poster = "post" in (r.get("Found in") or "").lower()
        if is_poster and info.get("type") in ("College", "Corporate"):
            if info["type"] != rtype:
                notes.append(f"Type from DeepSeek (first 200 characters of the post): {info['type']}; rules said {rtype}")
            rtype = info["type"]
        if is_poster and rtype == "College" and college in ("", NOT_CLEAR) and info.get("organisation"):
            college = info["organisation"]
            notes.append("College name from the post (DeepSeek)")
        phones = g["phones"]
        row = {c: r.get(c, "") for c in rest}
        row.update({
            "Record Type": rtype, "Name": person_case(r.get("Name", "")), "College": college,
            "Salutation": salutation(r.get("Name", ""), text),
            "Email 1": g["emails"][0] if g["emails"] else "", "Email 2": g["emails"][1] if len(g["emails"]) > 1 else "",
            "Phone 1": fmt(phones[0]) if phones else "", "Phone 2": fmt(phones[1]) if len(phones) > 1 else "",
            "Phone 3": fmt(phones[2]) if len(phones) > 2 else "", "Phone Status": phone_status(phones),
            "Profile URL": r.get("Profile URL", ""), "Original likely type": r.get("Likely type", ""),
            "Post Date": info.get("date") or pc.date_from_id(pkey), "Organisation": info.get("organisation", ""),
            "Post Country": info.get("country", "") or "Unknown",
        })
        if len(g["emails"]) > 2:
            notes.append("more emails: " + ", ".join(g["emails"][2:]))
        if len(phones) > 3:
            notes.append("more numbers: " + ", ".join(fmt(p) for p in phones[3:]))
        for o in overrides:
            if override_matches(o["Key"], row) and o.get("Field") in row:
                row[o["Field"]] = o.get("Value", "")
                if o["Field"].startswith("Phone "):
                    nums = [re.sub(r"\D", "", row[f"Phone {i}"]) for i in (1, 2, 3) if row[f"Phone {i}"]]
                    row["Phone Status"] = phone_status(nums)
                if (o.get("Reason") or "").strip():
                    notes.append(o["Reason"].strip())
        row["Corporate Name"] = corporate_name(row, info, is_poster, g["emails"]) if row["Record Type"] == "Corporate" else ""
        row["Notes"] = " | ".join(dict.fromkeys(notes))
        if info.get("hiring") == "no":                         # 2027-01-01 user: DeepSeek - not a hiring post
            NOT_HIRING_ROWS.append(row)
            continue
        if row["Post Country"] in ("", "Unknown") and is_poster:   # the poster's location from Google (profile lookup)
            gl = google_profile(row.get("Profile URL", ""))
            ctry = country_of_location(gl.get("location", ""))
            if ctry:
                row["Post Country"] = ctry
                notes.append(f"Country from the poster's Google profile result ({gl['location']})")
                row["Notes"] = " | ".join(dict.fromkeys(notes))
                if ctry != "India" and not pc.india_signal(text):
                    NOT_INDIA_ROWS.append(row)
                    continue
        if info.get("india") == "no":                          # DeepSeek: another country, and no sign of India
            NOT_INDIA_ROWS.append(row)
            continue
        (out_unclear if row["Record Type"] == "Unclear" else out_main).append(row)
    order = {"College": 0, "Corporate": 1}
    out_main.sort(key=lambda x: (order.get(x["Record Type"], 9), x["College"].lower(), x["Name"].lower()))
    out_unclear.sort(key=lambda x: x["Name"].lower())
    return out_main, out_unclear, FRONT + POST_COLS + rest


def corporate_name(row: dict, info: dict, is_poster: bool, emails: list[str]) -> str:
    """The company of a Corporate row: the post's organisation (DeepSeek) for the poster; else the company email
    domain; else the poster name when it is a company page."""
    if is_poster and info.get("organisation"):
        return info["organisation"]
    company = pc.profile_company(row.get("Profile URL", ""))   # 2027-01-01 user: the poster's latest organisation
    if company:
        return company
    company = google_profile(row.get("Profile URL", "")).get("company", "")   # from Google's result (approximate)
    if company:
        return company
    for e in emails:
        d = domain(e)
        if d and d not in FREE_MAIL and not EDU_DOMAIN.search(d):
            return d
    if is_poster and (COMPANY_NAME.search(row["Name"]) or TRAINING.search(row["Name"])):
        return row["Name"]
    return ""


PROFILE_LOOKUP_DB = ROOT / "data" / "profile_lookup.db"
_GP_CACHE: dict[str, dict] = {}


def google_profile(url: str) -> dict:
    """{company, location} of a LinkedIn profile from Google's result (09_Full_Automation/google_profile_lookup.py)."""
    m = re.search(r"linkedin\.com/in/([^/?#\s]+)", url or "")
    if not m or not PROFILE_LOOKUP_DB.exists():
        return {}
    if not _GP_CACHE:
        import sqlite3
        con = sqlite3.connect(PROFILE_LOOKUP_DB)
        for slug, company, loc in con.execute("select slug, company, location from profiles"):
            _GP_CACHE[slug.lower()] = {"company": company or "", "location": loc or ""}
        con.close()
        _GP_CACHE.setdefault("", {})
    return _GP_CACHE.get(m.group(1).strip("/").lower(), {})


def country_of_location(loc: str) -> str:
    """'Pune, Maharashtra, India' / 'Bengaluru' -> India; 'Austin, Texas, United States' -> United States."""
    if not loc:
        return ""
    if pc.india_signal(loc) or re.search(r"\bindia\b", loc, re.I):
        return "India"
    for name in pc.PREFIX_COUNTRY.values():
        if re.search(rf"\b{re.escape(name)}\b", loc, re.I):
            return name
    return ""


def write_all(main_rows: list[dict], unclear: list[dict], fields: list[str]) -> dict:
    """All output files. campus_contacts_clean.csv keeps its name and columns (WhatsApp_Posters reads it)."""
    colleges = [r for r in main_rows if r["Record Type"] == "College"]
    corporates = sorted([r for r in main_rows if r["Record Type"] == "Corporate"],
                        key=lambda x: (x["Corporate Name"].lower() or "~", x["Name"].lower()))
    write(OUT, fields, main_rows)
    write(OUT_COLLEGES, fields, colleges)
    write(OUT_CORPORATES, CORP_FIELDS, corporates)
    write(OUT_UNCLEAR, fields, unclear)
    write(OUT_NOT_INDIA, fields + ["Corporate Name"], NOT_INDIA_ROWS)
    write(OUT_NOT_HIRING, fields + ["Corporate Name"], NOT_HIRING_ROWS)
    return {"colleges": (OUT_COLLEGES, len(colleges)), "corporates": (OUT_CORPORATES, len(corporates)),
            "unclear": (OUT_UNCLEAR, len(unclear)), "not_india": (OUT_NOT_INDIA, len(NOT_INDIA_ROWS)),
            "not_hiring": (OUT_NOT_HIRING, len(NOT_HIRING_ROWS))}


SAL = [(r"^(dr|doctor)\b\.?", "Dr."), (r"^(prof|professor)\b\.?", "Prof."), (r"^mr\b\.?", "Mr."),
       (r"^mrs\b\.?", "Mrs."), (r"^(ms|miss)\b\.?", "Ms.")]


def salutation(name: str, text: str = "") -> str:
    """Best guess only - filled but NOT used yet (user 2026-12-21)."""
    n = (name or "").strip()
    for rx, val in SAL:
        if re.search(rx, n, re.I):
            return val
    first = re.sub(r"[^A-Za-z]", "", n.split()[0]) if n.split() else ""
    if first and len(first) > 2:
        m = re.search(r"\b(Dr|Prof|Professor|Mr|Mrs|Ms)\b\.?\s+" + re.escape(first) + r"\b", text or "", re.I)
        if m:
            return {"dr": "Dr.", "prof": "Prof.", "professor": "Prof.", "mr": "Mr.", "mrs": "Mrs.", "ms": "Ms."}[m.group(1).lower()]
    if re.search(r"\bI\s+am\s+(an?\s+)?(assistant\s+|associate\s+)?professor\b", text or "", re.I):
        return "Prof."
    return ""


def write(path: Path, fields: list[str], rows: list[dict]) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as fh:   # utf-8-sig: Excel opens it correctly
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def main() -> int:
    if "--check" in sys.argv:                         # compare the rules with a hand-cleaned file
        ref = Path(sys.argv[sys.argv.index("--check") + 1])
        raw = CSV_DIR / ref.name.replace("_clean", "")
        main_rows, unclear, _ = build([raw], classify=False)
        mine = {r["Profile URL"].rstrip("/").lower() or r["Name"].lower(): r for r in main_rows + unclear}
        with ref.open(encoding="utf-8-sig", newline="") as fh:
            hand = list(csv.DictReader(fh))
        same = diff = 0
        rows = []
        for h in hand:
            k = h["Profile URL"].rstrip("/").lower() or h["Name"].lower()
            m = mine.get(k)
            if not m:
                continue
            if m["Record Type"] == h["Record Type"]:
                same += 1
            else:
                diff += 1
                rows.append(f"  hand {h['Record Type']:9s} rules {m['Record Type']:9s} | {h['Name'][:28]:28s} | "
                            f"{h['Found in'][:9]:9s} | {(h['College'] or '-')[:34]}")
        print(f"Record Type: {same} same as the hand-cleaned file, {diff} different")
        print("\n".join(rows[:40]))
        return 0
    main_rows, unclear, fields = build(raw_files())
    files = write_all(main_rows, unclear, fields)
    print(f"clean: {OUT.name} - {len(main_rows)} contacts; " + "; ".join(f"{p.name} {n}" for p, n in files.values()) +
          f"; {sum(r['Phone Status'] != 'not available' for r in main_rows)} with a phone")
    return 0


if __name__ == "__main__":
    sys.exit(main())
