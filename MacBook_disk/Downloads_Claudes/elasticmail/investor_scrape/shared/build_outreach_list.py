"""Build the investor outreach list from every investor_scrape/<Country>/data/investors_*.db (user, 2026-12-13).

Keeps only organisations classified 'investor' or 'incubator'. For each, ranks its email addresses and keeps the best
two:  person-looking address on the org's own domain > investments@/deals@/pitch@/startups@/apply@ > info@/contact@/
hello@/team@ > anything else on its own domain.  Dropped: malformed / doubled TLDs (".com.com"), image names,
placeholder addresses, press@/careers@/jobs@/hr@/privacy@/legal@/noreply@, addresses on someone else's domain
(directory pages), domains on the shared do-not-email list, bounced / suppressed addresses.
Marked (kept, contacted last): addresses already sent a GCC / job-search / internship email by any elasticmail campaign.

Output: investor_scrape/investors_master.db (table outreach) and investor_scrape/investors_outreach.csv
Usage: python3 build_outreach_list.py
"""
from __future__ import annotations

import csv
import glob
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]                 # investor_scrape
ELASTIC = ROOT.parent                                      # elasticmail
OUT_DB = ROOT / "investors_master.db"
OUT_CSV = ROOT / "investors_outreach.csv"
EMAIL_RE = re.compile(r"^[a-z0-9._%+'-]+@([a-z0-9-]+\.)+[a-z]{2,24}$")
BAD_LOCAL = re.compile(r"^(press|media|pr|careers?|jobs?|hr|recruit\w*|talent|privacy|gdpr|dpo|legal|compliance|"
                       r"no-?reply|donotreply|unsubscribe|webmaster|abuse|postmaster|billing|accounts?|invoices?|"
                       r"support|helpdesk|admin|marketing|events?|newsletter|example|test|user|name|email|your)$", re.I)
BEST_LOCAL = re.compile(r"^(invest\w*|deals?|dealflow|pitch\w*|startups?|apply|applications?|funding|ventures?|"
                        r"portfolio|founders?|submissions?|bd|partners?)$", re.I)
GENERIC_LOCAL = re.compile(r"^(info|contact\w*|hello|hi|team|enquir\w*|inquir\w*|office|mail|general|connect|ask)$", re.I)
FILE_EXT = re.compile(r"\.(png|jpe?g|gif|svg|webp|css|js|pdf)$", re.I)


def own_domain(email: str, domain: str) -> bool:
    ed = email.split("@")[1]
    d = re.sub(r"^www\.", "", (domain or "").lower())
    root = lambda x: ".".join(x.split(".")[-2:]) if not re.search(r"\.(co|com|org|net|ac|gov)\.[a-z]{2}$", x) else ".".join(x.split(".")[-3:])
    return bool(d) and (ed == d or ed.endswith("." + d) or root(ed) == root(d))


def score(email: str, domain: str) -> int | None:
    e = email.lower().strip()
    if not EMAIL_RE.match(e) or FILE_EXT.search(e) or re.search(r"\.(com|org|net|io|in)\.(com|org|net|io)$", e):
        return None
    local = e.split("@")[0]
    if BAD_LOCAL.match(local) or len(local) > 40:
        return None
    if not own_domain(e, domain):
        return None                                        # directory / article pages list other people's addresses
    if BEST_LOCAL.match(local):
        return 3
    if GENERIC_LOCAL.match(local):
        return 2
    if re.match(r"^[a-z]+([._-][a-z]+)?$", local):
        return 4                                           # looks like a person (partner / founder)
    return 1


def load_set(paths, sql_cols=("email",)) -> set[str]:
    out = set()
    for p in paths:
        try:
            con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
            for (t,) in con.execute("select name from sqlite_master where type='table'"):
                cols = [r[1] for r in con.execute(f'pragma table_info("{t}")')]
                c = next((c for c in cols if c.lower() in sql_cols or "email" in c.lower()), None)
                if c:
                    out |= {str(r[0]).lower().strip() for r in con.execute(f'select "{c}" from "{t}"') if r[0]}
        except Exception:
            pass
    return out


def main() -> int:
    sent = load_set([p for p in glob.glob(str(ELASTIC / "**" / "*sent*.db"), recursive=True)
                     if "investor_scrape" not in p and "backup" not in p])
    dne_db = ELASTIC / "shared_do_not_email.db"
    blocked, blocked_domains = set(), set()
    try:
        con = sqlite3.connect(f"file:{dne_db}?mode=ro", uri=True)
        for t in ("do_not_email", "email_bounces", "email_suppressions"):
            cols = [r[1] for r in con.execute(f'pragma table_info("{t}")')]
            c = next((c for c in cols if "email" in c.lower()), None)
            if c:
                blocked |= {str(r[0]).lower() for r in con.execute(f'select "{c}" from "{t}"') if r[0]}
        cols = [r[1] for r in con.execute('pragma table_info("do_not_email_domains")')]
        c = next((c for c in cols if "domain" in c.lower()), None)
        if c:
            blocked_domains = {str(r[0]).lower() for r in con.execute(f'select "{c}" from do_not_email_domains') if r[0]}
    except Exception as e:
        print("do-not-email list not read:", e)
    print(f"already-sent addresses known: {len(sent)} | blocked: {len(blocked)} | blocked domains: {len(blocked_domains)}")

    rows, seen_email, seen_domain = [], set(), {}
    stats = {"orgs": 0, "orgs_with": 0, "raw": 0, "dropped": 0}
    for db in sorted(glob.glob(str(ROOT / "*" / "data" / "investors_*.db"))):
        country = Path(db).parents[1].name
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            orgs = con.execute("""select c.id, c.name, c.domain, c.website, c.city, k.class, k.based_in, k.confidence
                                  from companies c join classification k on k.company_id = c.id
                                  where k.class in ('investor', 'incubator')""").fetchall()
        except Exception:
            continue
        for cid, name, domain, website, city, cls, based_in, conf in orgs:
            stats["orgs"] += 1
            dom = re.sub(r"^www\.", "", (domain or "").lower())
            if dom in seen_domain:                          # same organisation found from two countries / searches
                continue
            emails = [str(e[0]).lower().strip() for e in con.execute("select distinct email from emails where company_id = ?", (cid,))]
            stats["raw"] += len(emails)
            ranked = []
            for e in emails:
                s = score(e, dom)
                if s is None or e in blocked or e.split("@")[1] in blocked_domains or e in seen_email:
                    stats["dropped"] += 1; continue
                ranked.append((s, e))
            ranked.sort(key=lambda x: (-x[0], x[1]))
            keep = ranked[:2]
            if not keep:
                continue
            seen_domain[dom] = True
            stats["orgs_with"] += 1
            for rank, (s, e) in enumerate(keep, 1):
                seen_email.add(e)
                rows.append({"country_search": country, "based_in": based_in or "", "class": cls, "confidence": conf or "",
                             "organisation": (name or "")[:150], "domain": dom, "website": website or "", "city": city or "",
                             "email": e, "email_rank": rank,
                             "email_kind": {4: "person", 3: "investments", 2: "general", 1: "other"}[s],
                             "already_sent_gcc": "yes" if e in sent else ""})
    out = sqlite3.connect(OUT_DB)
    out.execute("drop table if exists outreach")
    cols = list(rows[0].keys()) if rows else []
    out.execute(f"create table outreach ({', '.join(c + ' text' for c in cols)})")
    out.executemany(f"insert into outreach values ({', '.join('?' * len(cols))})", [tuple(r.values()) for r in rows])
    out.commit()
    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
    print(f"investor/incubator organisations: {stats['orgs']}  | with a usable address: {stats['orgs_with']}")
    print(f"addresses: {stats['raw']} found -> {len(rows)} kept (max 2 per organisation), {stats['dropped']} dropped")
    print(f"already sent a GCC/job email: {sum(r['already_sent_gcc'] == 'yes' for r in rows)} (kept, marked)")
    by = {}
    for r in rows:
        k = r["country_search"]; by.setdefault(k, [set(), 0]); by[k][0].add(r["domain"]); by[k][1] += 1
    for k, (d, n) in sorted(by.items(), key=lambda x: -len(x[1][0])):
        print(f"  {k:22s} {len(d):4d} organisations  {n:4d} addresses")
    kinds = {}
    for r in rows:
        kinds[r["email_kind"]] = kinds.get(r["email_kind"], 0) + 1
    print("address kinds:", kinds)
    print("written:", OUT_DB, "and", OUT_CSV)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
