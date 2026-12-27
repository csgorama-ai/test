"""Populate canada_sponsors from the official TFWP Positive LMIA Employers List.

Source: open.canada.ca dataset 90fed587-1364-4f33-a9ee-208181dc0b97
(one English XLSX per quarter). Safe to re-run: INSERT OR IGNORE on employer_name.

Usage:
    python populate_canada_open_data.py              # latest 9 quarters (~2 years)
    python populate_canada_open_data.py --quarters 4
    python populate_canada_open_data.py --streams "High Wage,Global Talent Stream"
"""
import argparse
import io
import re
import sqlite3
from pathlib import Path

import openpyxl
import requests

CANADA_DB = Path(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA/data/canada_lmia_employers.db')
DATASET_API = "https://open.canada.ca/data/api/action/package_show?id=90fed587-1364-4f33-a9ee-208181dc0b97"
DEFAULT_QUARTERS = 9
USER_AGENT = "GovDataEnricher/1.0 (csgorama@gmail.com)"


def init_db(conn):
    cursor = conn.cursor()
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS canada_sponsors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employer_name TEXT UNIQUE,
        province TEXT,
        city TEXT,
        occupation TEXT,
        approved_positions INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        website TEXT DEFAULT "",
        email TEXT DEFAULT "",
        careers_url TEXT
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS company_emails (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        company_id INTEGER,
        company_name TEXT,
        website TEXT,
        email TEXT UNIQUE,
        source TEXT DEFAULT 'canada_lmia_scraper',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    cols = {c[1] for c in cursor.execute("PRAGMA table_info(canada_sponsors)")}
    if "program_stream" not in cols:
        cursor.execute("ALTER TABLE canada_sponsors ADD COLUMN program_stream TEXT")
    if "lmia_quarter" not in cols:
        cursor.execute("ALTER TABLE canada_sponsors ADD COLUMN lmia_quarter TEXT")
    conn.commit()


def list_quarter_files(session):
    """English XLSX resources, newest quarter first: [(quarter, url), ...]."""
    resp = session.get(DATASET_API, timeout=60)
    resp.raise_for_status()
    out = []
    for res in resp.json()["result"]["resources"]:
        if (res.get("format") or "").upper() != "XLSX":
            continue
        if "en" not in (res.get("language") or []):
            continue
        m = re.match(r"(\d{4}Q\d)", res.get("name") or "")
        if m:
            out.append((m.group(1), res["url"]))
    out.sort(reverse=True)
    return out


def city_from_address(address):
    """'St. John's, NL A1B 1W3' -> 'St. John's'"""
    text = (address or "").strip()
    return text.split(",")[0].strip().title() if "," in text else ""


def find_header(rows):
    for idx, row in enumerate(rows[:15]):
        cells = [str(c or "").strip().lower() for c in row]
        if "employer" in cells:
            return idx, cells
    return None, None


def load_quarter(session, cursor, quarter, url, streams):
    resp = session.get(url, timeout=180)
    resp.raise_for_status()
    wb = openpyxl.load_workbook(io.BytesIO(resp.content), read_only=True)
    rows = list(wb.worksheets[0].iter_rows(values_only=True))
    wb.close()

    header_idx, cells = find_header(rows)
    if header_idx is None:
        print(f"  -> Header row not found, skipped")
        return 0, 0

    def col(name):
        return cells.index(name) if name in cells else None

    i_prov = col("province/territory")
    i_stream = col("program stream")
    i_emp = col("employer")
    i_addr = col("address")
    i_occ = col("occupation")
    i_pos = col("approved positions")

    added = 0
    seen = 0
    for row in rows[header_idx + 1:]:
        name = str(row[i_emp] or "").strip() if i_emp is not None and i_emp < len(row) else ""
        if not name or len(name) <= 2:
            continue
        stream = str(row[i_stream] or "").strip() if i_stream is not None else ""
        if streams and stream.lower() not in streams:
            continue
        prov = str(row[i_prov] or "").strip() if i_prov is not None else ""
        city = city_from_address(row[i_addr]) if i_addr is not None else ""
        occ = str(row[i_occ] or "").strip() if i_occ is not None else ""
        try:
            positions = int(row[i_pos]) if i_pos is not None and row[i_pos] is not None else None
        except (TypeError, ValueError):
            positions = None
        seen += 1
        cursor.execute('''
        INSERT OR IGNORE INTO canada_sponsors
            (employer_name, province, city, occupation, approved_positions, program_stream, lmia_quarter)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (name, prov, city, occ, positions, stream, quarter))
        if cursor.rowcount > 0:
            added += 1
    return seen, added


def main():
    parser = argparse.ArgumentParser(description="Populate Canada LMIA employers from open.canada.ca")
    parser.add_argument("--quarters", type=int, default=DEFAULT_QUARTERS,
                        help=f"Latest N quarters to load (default {DEFAULT_QUARTERS})")
    parser.add_argument("--streams", default="",
                        help="Comma-separated program streams to keep (default: all)")
    args = parser.parse_args()
    streams = {s.strip().lower() for s in args.streams.split(",") if s.strip()}

    print("=== POPULATING CANADA LMIA EMPLOYERS (open.canada.ca) ===")
    CANADA_DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(CANADA_DB, timeout=60.0)
    init_db(conn)
    cursor = conn.cursor()
    before = cursor.execute("SELECT COUNT(*) FROM canada_sponsors").fetchone()[0]

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    files = list_quarter_files(session)[:max(1, args.quarters)]
    print(f"Quarters: {', '.join(q for q, _ in files)}")
    if streams:
        print(f"Streams : {', '.join(sorted(streams))}")

    total_new = 0
    for idx, (quarter, url) in enumerate(files, 1):
        print(f"[{idx}/{len(files)}] {quarter}  {url.split('/')[-1]}")
        try:
            seen, added = load_quarter(session, cursor, quarter, url, streams)
            conn.commit()
            print(f"  -> {seen} rows, {added} new unique employers")
            total_new += added
        except Exception as exc:
            print(f"  -> Download/parse error: {exc}")

    final_count = cursor.execute("SELECT COUNT(*) FROM canada_sponsors").fetchone()[0]
    conn.close()
    print("\n==========================================================")
    print(f"CANADA LMIA POPULATION COMPLETE! {before} -> {final_count} employers (+{total_new})")
    print("==========================================================")


if __name__ == '__main__':
    main()
