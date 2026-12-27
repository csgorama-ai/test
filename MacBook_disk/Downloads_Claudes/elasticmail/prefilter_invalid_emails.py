#!/usr/bin/env python3
"""Pre-verification filter for unsent international employer emails.

Scans every international source DB (Jobs/GovData_*, europe_company_scrape/*,
CRM Gulf), skips addresses already sent / verified invalid / on the shared list,
and adds the following to shared_do_not_email.db (reason 'prefilter_invalid'):

  junk_file_extension  - not a real email (e.g. logo@2x.webp, icon@3x.png)
  no_domain            - domain does not exist (DNS NXDOMAIN)
  no_mail_server       - domain has no MX and no A record, or a null MX

DNS timeouts / server failures are NOT marked. All international senders
(country GCC, employers_international, UK / US H1B) already skip that list.
"""

import argparse
import glob
import re
import sqlite3
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import dns.resolver

ELASTICMAIL_ROOT = Path(__file__).resolve().parent
CLAUDES_ROOT = ELASTICMAIL_ROOT.parent
sys.path.insert(0, str(ELASTICMAIL_ROOT / "employers_international"))
sys.path.insert(0, str(ELASTICMAIL_ROOT))

from do_not_email import init_do_not_email_db, load_do_not_email_set  # noqa: E402
from email_quality import classify_email  # noqa: E402

REASON = "prefilter_invalid"
JUNK_TLDS = {
    "png", "jpg", "jpeg", "gif", "webp", "avif", "svg", "bmp", "ico", "tif", "tiff",
    "js", "css", "json", "xml", "pdf", "mp4", "webm", "woff", "woff2", "ttf", "eot",
    "php", "html", "htm", "asp", "aspx",
}
DNS_WORKERS = 30
DNS_TIMEOUT = 5.0
# Second opinion before marking: local/VPN resolvers sometimes return false NXDOMAIN
CONFIRM_NAMESERVERS = (["8.8.8.8", "8.8.4.4"], ["1.1.1.1", "1.0.0.1"])


def source_dbs():
    out = []
    for db in sorted(glob.glob(str(CLAUDES_ROOT / "Jobs/GovData_*/data/*.db"))):
        out.append((f"GovData {Path(db).parts[-3].replace('GovData_', '')}", db, "company_emails"))
    for db in sorted(glob.glob(str(ELASTICMAIL_ROOT / "europe_company_scrape/*/data/companies_*.db"))):
        out.append((f"EuropeScrape {Path(db).parts[-3]}", db, "emails"))
    out.append(("Gulf companies", str(CLAUDES_ROOT / "CRM/Companies/Gulf/companies_gulf.db"), "emails"))
    return out


def tracker_dbs():
    return (
        glob.glob(str(ELASTICMAIL_ROOT / "*/*_sent.db"))
        + glob.glob(str(ELASTICMAIL_ROOT / "*/*/*_sent.db"))
        + glob.glob(str(CLAUDES_ROOT / "Jobs/GovData_*/data/*.db"))
    )


def has_table(conn, name):
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone())


def load_handled():
    """Emails already sent or already verified invalid in any tracker."""
    handled = set()
    for db in tracker_dbs():
        conn = sqlite3.connect(db)
        try:
            if has_table(conn, "email_sent"):
                for (e,) in conn.execute(
                    "SELECT LOWER(TRIM(email)) FROM email_sent "
                    "WHERE LOWER(COALESCE(status, '')) IN ('sent', 'invalid')"
                ):
                    if e:
                        handled.add(e)
        finally:
            conn.close()
    return handled


def load_unsent(handled, blocked):
    emails = {}
    for label, db, table in source_dbs():
        if not Path(db).exists():
            continue
        conn = sqlite3.connect(db)
        try:
            if not has_table(conn, table):
                continue
            for (raw,) in conn.execute(f"SELECT email FROM {table}"):
                for part in re.split(r"[,;\s]+", raw or ""):
                    if not part:
                        continue
                    result = classify_email(part)
                    if result["status"] not in ("ok", "suspect"):
                        continue
                    e = result["email"]
                    if e in handled or e in blocked or e in emails:
                        continue
                    emails[e] = label
        finally:
            conn.close()
    return emails


def _resolver(nameservers=None):
    r = dns.resolver.Resolver(configure=nameservers is None)
    if nameservers:
        r.nameservers = list(nameservers)
    r.timeout = DNS_TIMEOUT
    r.lifetime = DNS_TIMEOUT
    return r


def check_domain(domain):
    """Local verdict, confirmed by Google and Cloudflare DNS before marking bad."""
    status = _check_domain_with(domain, None)
    if status not in ("no_domain", "no_mail_server"):
        return status
    for servers in CONFIRM_NAMESERVERS:
        if _check_domain_with(domain, servers) != status:
            return "unknown"
    return status


def _check_domain_with(domain, nameservers):
    """Return 'ok' | 'no_domain' | 'no_mail_server' | 'unknown'."""
    r = _resolver(nameservers)
    try:
        answers = r.resolve(domain, "MX")
        hosts = [str(a.exchange).rstrip(".") for a in answers]
        if hosts and all(h == "" for h in hosts):
            return "no_mail_server"  # null MX (RFC 7505)
        return "ok"
    except dns.resolver.NXDOMAIN:
        return "no_domain"
    except dns.resolver.NoAnswer:
        for rtype in ("A", "AAAA"):
            try:
                r.resolve(domain, rtype)
                return "ok"
            except dns.resolver.NXDOMAIN:
                return "no_domain"
            except dns.resolver.NoAnswer:
                continue
            except Exception:
                return "unknown"
        return "no_mail_server"
    except Exception:
        return "unknown"


def recheck_marks(dry_run):
    db_path = init_do_not_email_db()
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT email, notes FROM do_not_email WHERE reason = ? "
            "AND notes IN ('no_domain', 'no_mail_server')",
            (REASON,),
        ).fetchall()
        domains = sorted({e.split("@", 1)[1] for e, _ in rows})
        print(f"[Recheck]  {len(rows)} domain-based marks, {len(domains)} domains")
        with ThreadPoolExecutor(DNS_WORKERS) as ex:
            status = dict(zip(domains, ex.map(check_domain, domains)))
        release = [(e,) for e, note in rows if status.get(e.split("@", 1)[1]) != note]
        print(f"[Recheck]  {len(release)} marks not confirmed by public DNS -> removing")
        if release and not dry_run:
            conn.executemany(
                "DELETE FROM do_not_email WHERE email = ? AND reason = ?",
                [(e, REASON) for (e,) in release],
            )
            conn.commit()
    finally:
        conn.close()
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="Only count; do not write")
    parser.add_argument(
        "--recheck",
        action="store_true",
        help="Re-test existing domain marks with public DNS and remove any that now resolve",
    )
    args = parser.parse_args()

    if args.recheck:
        return recheck_marks(args.dry_run)

    started = time.time()
    db_path = init_do_not_email_db()
    blocked = load_do_not_email_set()
    handled = load_handled()
    unsent = load_unsent(handled, blocked)
    print(f"[Unsent]   {len(unsent)} unique international emails (not sent / not invalid / not on list)")

    marks = {}
    for e in unsent:
        if e.rsplit(".", 1)[-1] in JUNK_TLDS:
            marks[e] = "junk_file_extension"

    domains = sorted({e.split("@", 1)[1] for e in unsent if e not in marks})
    print(f"[DNS]      checking {len(domains)} domains ({DNS_WORKERS} parallel)...")
    with ThreadPoolExecutor(DNS_WORKERS) as ex:
        domain_status = dict(zip(domains, ex.map(check_domain, domains)))
    dstats = Counter(domain_status.values())
    print(f"[DNS]      domains: {dict(dstats)}")

    for e in unsent:
        if e in marks:
            continue
        status = domain_status.get(e.split("@", 1)[1])
        if status in ("no_domain", "no_mail_server"):
            marks[e] = status

    by_reason = Counter(marks.values())
    by_source = Counter(unsent[e] for e in marks)
    print(f"[Marked]   {len(marks)} emails: {dict(by_reason)}")
    for label, n in by_source.most_common():
        print(f"           {label:32} {n}")
    print(f"[Clean]    {len(unsent) - len(marks)} emails remain sendable")

    if args.dry_run:
        print("[Dry run]  nothing written")
        return 0

    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.executemany(
            "INSERT OR IGNORE INTO do_not_email (email, reason, source_file, notes) VALUES (?, ?, ?, ?)",
            [(e, REASON, unsent[e], note) for e, note in marks.items()],
        )
        conn.commit()
        print(f"[Saved]    {cur.rowcount} rows -> {db_path} (reason '{REASON}')")
    finally:
        conn.close()
    print(f"[Done]     {time.time() - started:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
