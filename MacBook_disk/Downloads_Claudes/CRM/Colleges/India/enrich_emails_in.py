#!/usr/bin/env python3
"""India colleges (flat table): website → email (parallel)."""
import argparse
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "python_scripts")))
from college_website_email_enrich import DEFAULT_WORKERS, run_college_email_enrich

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/colleges/india/faculty_emails.db"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="0 = all pending")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    args = parser.parse_args()
    run_college_email_enrich(
        db_path=DB_PATH,
        table="colleges",
        id_col="aishe_code",
        name_col="name",
        website_col="web_url",
        label="India Colleges",
        limit=args.limit,
        workers=args.workers,
    )


if __name__ == "__main__":
    main()
