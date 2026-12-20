"""Write the college numbers as a Google Contacts CSV (user 2026-12-17), so chats show the college name.
No network: it only writes files. Sandeep imports them himself at contacts.google.com (Import -> select file),
into the Google account that phone 1 (7249072620) and phone 2 (8275472153) sync contacts with.

    python3 make_google_contacts_csv.py            # all college mobiles
    python3 make_google_contacts_csv.py --chunk 1000   # files of 1000 (default 2000; Google takes up to 3000 per import)

Output: logs_and_reports/google_contacts/colleges_part_N.csv
Every contact: name 'PHC <college> <last 4 digits>', mobile +91..., label 'PlacementHub Colleges'.
Running it again writes the same names, so importing again gives duplicates: use Contacts -> Merge & fix.
"""
from __future__ import annotations
import csv
import os
import sys

from college_contact_names import college_rows

HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "mumbai_colleges_tracker.db")
OUT_DIR = os.path.join(HERE, "logs_and_reports", "google_contacts")
LABEL = "PlacementHub Colleges"
CHUNK = int(sys.argv[sys.argv.index("--chunk") + 1]) if "--chunk" in sys.argv else 2000
# Google Contacts CSV header (the format contacts.google.com exports and imports)
HEADER = ["Name", "Given Name", "Organization 1 - Name", "Labels", "Phone 1 - Type", "Phone 1 - Value"]


def main() -> int:
    rows = college_rows(DB_FILE)
    os.makedirs(OUT_DIR, exist_ok=True)
    for old in os.listdir(OUT_DIR):                     # a fresh set each time
        if old.startswith("colleges_part_") and old.endswith(".csv"):
            os.remove(os.path.join(OUT_DIR, old))
    parts = [rows[i:i + CHUNK] for i in range(0, len(rows), CHUNK)]
    for k, part in enumerate(parts, 1):
        path = os.path.join(OUT_DIR, f"colleges_part_{k}.csv")
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(HEADER)
            for name, n in part:
                org = name[4:].rsplit(" ", 1)[0]          # college name without prefix and digits
                w.writerow([name, name, org, f"{LABEL} ::: * myContacts", "Mobile", f"+91{n}"])
        print(f"[✓] {path}: {len(part)} contacts")
    print(f"Total {len(rows)} college numbers in {len(parts)} file(s).")
    print("Import: contacts.google.com -> Import -> choose each file (same Google account as phones 1 and 2).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
