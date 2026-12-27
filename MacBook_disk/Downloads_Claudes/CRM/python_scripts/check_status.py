import glob
import os
import sqlite3
import sys
import ctypes

# Disable Windows QuickEdit Mode to prevent script pausing on mouse click
if sys.platform == "win32":
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-10)  # STD_INPUT_HANDLE
    mode = ctypes.c_uint32()
    kernel32.GetConsoleMode(handle, ctypes.byref(mode))
    mode.value &= ~0x0040  # Remove ENABLE_QUICK_EDIT_MODE flag
    kernel32.SetConsoleMode(handle, mode)

dbs = {
    # Colleges
    "India (Colleges)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/india/faculty_emails.db",
        "colleges",
        "faculty_emails",
    ),
    "Pakistan (Colleges)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/pakistan/colleges_pakistan.db",
        "colleges_pakistan",
        None,
    ),
    "Bangladesh (Colleges)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/bangladesh/colleges_bangladesh.db",
        "colleges_bangladesh",
        None,
    ),
    "Sri Lanka (Colleges)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/sri_lanka/colleges_srilanka.db",
        "colleges",
        None,
    ),
    "Nepal (Colleges)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/nepal/colleges_nepal.db",
        "colleges",
        None,
    ),
    "Indonesia (Colleges)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/indonesia/colleges_indonesia.db",
        "colleges_indonesia",
        None,
    ),
    # Companies / Startups
    "India (Startups)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/nasscom_companies.db",
        "companies",
        "company_emails",
    ),
    "Pakistan (Startups)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/pakistan/startups_pakistan.db",
        "startups",
        None,
    ),
    "Bangladesh (Startups)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/bangladesh/startups_bangladesh.db",
        "startups",
        None,
    ),
    "India (Companies)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/companies_india.db",
        "companies",
        "emails",
    ),
    "Pakistan (Companies)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/pakistan/companies_pakistan.db",
        "companies",
        "emails",
    ),
    "Bangladesh (Companies)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/bangladesh/companies_bangladesh.db",
        "companies",
        "emails",
    ),
    "Indonesia (Companies)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/indonesia/companies_indonesia.db",
        "companies",
        "emails",
    ),
    # Naukri
    "India (Naukri)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/Companies/India/companies_india.db",
        "companies",
        "emails",
    ),
    "Gulf (Naukri)": (
        r"/Users/sandeepjain/Downloads/Claudes/CRM/Companies/Gulf/companies_gulf.db",
        "companies",
        "emails",
    ),
    # Staffing USA / Global IT
    "Staffing USA (Global IT)": (
        r"/Users/sandeepjain/Downloads/Claudes/Jobs/StaffingUSA/data/db/staffing_usa.db",
        "companies",
        "company_emails",
    ),
    # Government Employer Databases
    "UK Licensed Sponsors (Gov)": (
        r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors/data/uk_sponsored_employers.db",
        "uk_sponsors",
        "company_emails",
    ),
    "US H-1B Sponsors (Gov)": (
        r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B/data/us_h1b_employers.db",
        "h1b_employers",
        "company_emails",
    ),
    "Canada LMIA Employers (Gov)": (
        r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA/data/canada_lmia_employers.db",
        "canada_sponsors",
        None,
    ),
    "Netherlands IND Sponsors (Gov)": (
        r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Netherlands_IND/data/netherlands_ind_sponsors.db",
        "netherlands_sponsors",
        None,
    ),
    "Ireland DETE Sponsors (Gov)": (
        r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Ireland_DETE/data/ireland_dete_sponsors.db",
        "ireland_sponsors",
        None,
    ),
    "Singapore MOM Sponsors (Gov)": (
        r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM/data/singapore_mom_sponsors.db",
        "singapore_sponsors",
        None,
    ),
}

# Measured / conservative companies-per-hour for EST. SCRAPE (HRS)
SCRAPE_SPEED_PER_HOUR = {
    "India (Colleges)": 1600.0,  # faculty parallel workers
    "Pakistan (Colleges)": 800.0,
    "Bangladesh (Colleges)": 800.0,
    "Sri Lanka (Colleges)": 800.0,
    "Nepal (Colleges)": 800.0,
    "Indonesia (Colleges)": 800.0,
    "India (Startups)": 1200.0,
    "Pakistan (Startups)": 800.0,
    "Bangladesh (Startups)": 800.0,
    "India (Companies)": 1200.0,  # scrape_emails 15 workers
    "Pakistan (Companies)": 1200.0,
    "Bangladesh (Companies)": 1200.0,
    "Indonesia (Companies)": 1200.0,
    "India (Naukri)": 1200.0,
    "Gulf (Naukri)": 1200.0,
    "Staffing USA (Global IT)": 800.0,
    "UK Licensed Sponsors (Gov)": 5000.0,  # measured ~7–8k/hr; conservative
    "US H-1B Sponsors (Gov)": 5000.0,
    "Canada LMIA Employers (Gov)": 5000.0,
    "Netherlands IND Sponsors (Gov)": 5000.0,
    "Ireland DETE Sponsors (Gov)": 5000.0,
    "Singapore MOM Sponsors (Gov)": 5000.0,
    "default": 1200.0,
}

GOV_SPEED = 5000.0
LISTED_GOV_DB_NAMES = {os.path.basename(p) for p, _t, _e in dbs.values()}


def print_separator():
    print("-" * 125)


def pending_pct_str(pending: int, base: int) -> str:
    """Pending % of scrapable base (websites, else total)."""
    if base <= 0:
        return "—"
    pct = round(100.0 * pending / base)
    return f"{min(pct, 100)}%"


def fmt_hours(pending: int, speed: float) -> tuple[str, float]:
    if pending <= 0:
        return "0 hrs (Done)", 0.0
    hours = pending / max(speed, 1.0)
    rounded = round(hours)
    if rounded == 0:
        return "~1 hr", hours
    return f"~{rounded} hrs", hours


def table_cols(cur, table: str) -> set[str]:
    return {c[1] for c in cur.execute(f"PRAGMA table_info({table})")}


def table_names(cur) -> set[str]:
    return {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def url_column(cols: set[str]) -> str | None:
    for c in ("website", "web_url", "link"):
        if c in cols:
            return c
    return None


def count_with_url(cur, table: str, url_col: str | None) -> int:
    if not url_col:
        return 0
    return cur.execute(
        f"""
        SELECT COUNT(*) FROM {table}
        WHERE {url_col} IS NOT NULL AND TRIM(COALESCE({url_col}, '')) != ''
          AND UPPER(TRIM(COALESCE({url_col}, ''))) NOT IN ('NOT_FOUND', 'NONE', 'N/A')
        """
    ).fetchone()[0]


def count_flat_emails(cur, table: str) -> int:
    return cur.execute(
        f"""
        SELECT COUNT(*) FROM {table}
        WHERE email IS NOT NULL AND TRIM(email) != ''
        """
    ).fetchone()[0]


def count_sent_safe(cur, table: str, tables: set[str], cols: set[str], email_table: str | None) -> int:
    if "email_sent" in tables:
        try:
            return cur.execute(
                """
                SELECT COUNT(DISTINCT email) FROM email_sent
                WHERE status IN ('delivered', 'sent', 'sent_email')
                """
            ).fetchone()[0]
        except Exception:
            pass
    if email_table and "campaign_deliveries" in tables:
        cd_cols = table_cols(cur, "campaign_deliveries")
        try:
            if "email" in cd_cols:
                return cur.execute(
                    """
                    SELECT COUNT(DISTINCT email) FROM campaign_deliveries
                    WHERE status IN ('delivered', 'sent', 'sent_email')
                    """
                ).fetchone()[0]
            if "faculty_id" in cd_cols:
                return cur.execute(
                    """
                    SELECT COUNT(DISTINCT faculty_id) FROM campaign_deliveries
                    WHERE status IN ('delivered', 'sent', 'sent_email')
                    """
                ).fetchone()[0]
        except Exception:
            pass
    if "email_sent" in cols:
        return cur.execute(f"SELECT COUNT(*) FROM {table} WHERE email_sent = 1").fetchone()[0]
    return 0


def pending_scrape_queue(cur) -> int | None:
    if "scrape_queue" not in table_names(cur):
        return None
    return cur.execute(
        "SELECT COUNT(*) FROM scrape_queue WHERE status = 'pending'"
    ).fetchone()[0]


def pending_company_email_queue(
    cur, table: str, email_table: str, url_col: str
) -> int:
    """Same queue as CRM/python_scripts/scrape_emails.py: has URL, no email rows yet."""
    return cur.execute(
        f"""
        SELECT COUNT(*) FROM {table} c
        WHERE c.{url_col} IS NOT NULL AND TRIM(COALESCE(c.{url_col}, '')) != ''
          AND UPPER(TRIM(COALESCE(c.{url_col}, ''))) NOT IN ('NOT_FOUND', 'NONE', 'N/A')
          AND NOT EXISTS (SELECT 1 FROM {email_table} e WHERE e.company_id = c.id)
        """
    ).fetchone()[0]


def pending_gov_enrich(cur, table: str) -> int:
    """Same queue as Jobs/govdata_enrich_engine.py."""
    return cur.execute(
        f"""
        SELECT COUNT(*) FROM {table}
        WHERE (
            website IS NULL OR TRIM(COALESCE(website, '')) = ''
            OR email IS NULL OR TRIM(COALESCE(email, '')) = ''
        )
        AND COALESCE(website, '') NOT IN ('NOT_FOUND', 'NONE_FOUND')
        AND UPPER(TRIM(COALESCE(website, ''))) NOT IN (
            'HTTPS://NONE_FOUND', 'HTTP://NONE_FOUND',
            'HTTPS://NONE_FOUND/', 'HTTP://NONE_FOUND/'
        )
        AND UPPER(TRIM(COALESCE(email, ''))) NOT IN ('NONE_FOUND', 'NOT_FOUND')
        """
    ).fetchone()[0]


def pending_flat_email_gap(cur, table: str, url_col: str | None) -> int:
    """Rows the website→email enricher can still process (has URL, no email yet)."""
    if url_col and "email" in table_cols(cur, table):
        return cur.execute(
            f"""
            SELECT COUNT(*) FROM {table}
            WHERE {url_col} IS NOT NULL AND TRIM(COALESCE({url_col}, '')) != ''
              AND UPPER(TRIM(COALESCE({url_col}, ''))) NOT IN (
                  'NOT_FOUND', 'NONE_FOUND', 'NONE', 'N/A',
                  'HTTPS://NONE_FOUND', 'HTTP://NONE_FOUND',
                  'HTTPS://NONE_FOUND/', 'HTTP://NONE_FOUND/'
              )
              AND (email IS NULL OR TRIM(COALESCE(email, '')) = '')
              AND UPPER(TRIM(COALESCE(email, ''))) NOT IN ('NONE_FOUND', 'NOT_FOUND')
            """
        ).fetchone()[0]
    if "email" in table_cols(cur, table):
        return cur.execute(
            f"""
            SELECT COUNT(*) FROM {table}
            WHERE email IS NULL OR TRIM(COALESCE(email, '')) = ''
            """
        ).fetchone()[0]
    return 0


def compute_pending(
    cur,
    *,
    country: str,
    table: str,
    email_table: str | None,
    cols: set[str],
    tables: set[str],
    url_col: str | None,
) -> int:
    # 1) Faculty / queue-driven scrapers
    if country == "India (Colleges)" or (
        "scrape_queue" in tables and country in {"India (Colleges)"}
    ):
        q = pending_scrape_queue(cur)
        if q is not None:
            return q

    # 2) Gov enrichers (website OR email gap) — ignore stale status columns
    if "(Gov)" in country and "website" in cols and "email" in cols:
        return pending_gov_enrich(cur, table)

    # 3) Company email scrapers (separate emails table)
    if email_table and email_table in tables and url_col:
        et_cols = table_cols(cur, email_table)
        if "company_id" in et_cols:
            return pending_company_email_queue(cur, table, email_table, url_col)

    # 4) Flat college / startup tables with email column
    if "email" in cols:
        return pending_flat_email_gap(cur, table, url_col)

    # 5) scrape_queue fallback (e.g. nasscom if no company_id path)
    q = pending_scrape_queue(cur)
    if q is not None:
        return q

    return 0


def speed_for(country: str) -> float:
    return float(SCRAPE_SPEED_PER_HOUR.get(country, SCRAPE_SPEED_PER_HOUR["default"]))


def main():
    print("\n")
    print_separator()
    print(
        f"{'CATEGORY / COUNTRY':<30} | {'TOTAL':<8} | {'WEBSITES':<9} | {'EMAILS':<9} | "
        f"{'UNSCRAPED':<10} | {'PEND%':<5} | {'SENT':<7} | {'EST. SCRAPE (HRS)':<18}"
    )
    print_separator()

    total_rows = 0
    total_websites = 0
    total_emails = 0
    total_pending = 0
    total_sent = 0
    total_est_hours = 0.0

    for country, (path, table, email_table) in dbs.items():
        if not os.path.exists(path):
            print(f"{country:<30} | {'[DATABASE NOT FOUND]':<78}")
            continue

        try:
            conn = sqlite3.connect(path)
            cur = conn.cursor()
            tables = table_names(cur)
            cols = table_cols(cur, table)
            url_col = url_column(cols)

            c_total = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            c_web = count_with_url(cur, table, url_col)

            if email_table and email_table in tables:
                c_email = cur.execute(
                    f"""
                    SELECT COUNT(DISTINCT email) FROM {email_table}
                    WHERE email IS NOT NULL AND TRIM(email) != '' AND email != 'NONE_FOUND'
                    """
                ).fetchone()[0]
            elif "email" in cols:
                c_email = count_flat_emails(cur, table)
            else:
                c_email = 0

            c_sent = count_sent_safe(cur, table, tables, cols, email_table)
            c_pending = compute_pending(
                cur,
                country=country,
                table=table,
                email_table=email_table,
                cols=cols,
                tables=tables,
                url_col=url_col,
            )

            est_str, row_hrs = fmt_hours(c_pending, speed_for(country))
            pct_base = c_web if c_web > 0 else c_total
            pct_str = pending_pct_str(c_pending, pct_base)

            print(
                f"{country:<30} | {c_total:<8} | {c_web:<9} | {c_email:<9} | "
                f"{c_pending:<10} | {pct_str:<5} | {c_sent:<7} | {est_str:<18}"
            )
            if country in ("Indonesia (Colleges)", "India (Naukri)"):
                print()

            total_rows += c_total
            total_websites += c_web
            total_emails += c_email
            total_pending += c_pending
            total_sent += c_sent
            total_est_hours += row_hrs
            conn.close()
        except Exception as e:
            print(f"{country:<30} | ERROR: {str(e)[:50]}")

    # Aggregate other GovData_* countries not listed above
    other_total = other_web = other_email = other_pending = other_sent = other_count = 0
    other_hrs = 0.0

    for db_path in glob.glob(
        r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_*/data/*.db"
    ):
        if os.path.basename(db_path) in LISTED_GOV_DB_NAMES:
            continue
        try:
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            tables = table_names(cur)
            target = None
            for t in tables:
                if t.endswith("_sponsors") or t.endswith("_employers") or t == "h1b_employers":
                    target = t
                    break
            if not target:
                conn.close()
                continue

            other_count += 1
            cols = table_cols(cur, target)
            other_total += cur.execute(f"SELECT COUNT(*) FROM {target}").fetchone()[0]
            url_col = url_column(cols)
            other_web += count_with_url(cur, target, url_col)

            if "company_emails" in tables:
                other_email += cur.execute(
                    """
                    SELECT COUNT(DISTINCT email) FROM company_emails
                    WHERE email IS NOT NULL AND TRIM(email) != '' AND email != 'NONE_FOUND'
                    """
                ).fetchone()[0]
            elif "email" in cols:
                other_email += count_flat_emails(cur, target)

            if "website" in cols and "email" in cols:
                other_pending += pending_gov_enrich(cur, target)
            elif url_col:
                other_pending += cur.execute(
                    f"""
                    SELECT COUNT(*) FROM {target}
                    WHERE {url_col} IS NULL OR TRIM(COALESCE({url_col}, '')) = ''
                    """
                ).fetchone()[0]

            other_sent += count_sent_safe(cur, target, tables, cols, None)
            conn.close()
        except Exception:
            pass

    if other_count > 0:
        est_str, other_hrs = fmt_hours(other_pending, GOV_SPEED)
        other_pct = pending_pct_str(
            other_pending, other_web if other_web > 0 else other_total
        )
        print(
            f"Other Govt Sponsors ({other_count} Ct)  | {other_total:<8} | {other_web:<9} | "
            f"{other_email:<9} | {other_pending:<10} | {other_pct:<5} | {other_sent:<7} | "
            f"{est_str:<18}"
        )
        total_rows += other_total
        total_websites += other_web
        total_emails += other_email
        total_pending += other_pending
        total_sent += other_sent
        total_est_hours += other_hrs

    total_hrs_rounded = max(1, round(total_est_hours)) if total_pending else 0
    total_pct = pending_pct_str(
        total_pending, total_websites if total_websites > 0 else total_rows
    )
    print_separator()
    if total_pending == 0:
        print(
            f"{'TOTAL':<30} | {total_rows:<8} | {total_websites:<9} | {total_emails:<9} | "
            f"{total_pending:<10} | {total_pct:<5} | {total_sent:<7} | 0 hrs (Done)"
        )
    else:
        print(
            f"{'TOTAL':<30} | {total_rows:<8} | {total_websites:<9} | {total_emails:<9} | "
            f"{total_pending:<10} | {total_pct:<5} | {total_sent:<7} | ~{total_hrs_rounded} hrs"
        )
    print_separator()
    print(
        "UNSCRAPED = real scraper queue (not total−emails). "
        "PEND% = unscraped / websites. "
        "ETA: Colleges faculty ~1600/hr | company emails ~1200/hr | Gov enrich ~5000/hr."
    )
    print("\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback

        print("\n========================================================")
        traceback.print_exc()
        print("========================================================")
        input("\n[FATAL ERROR] The script crashed! Press Enter to close this window...")
