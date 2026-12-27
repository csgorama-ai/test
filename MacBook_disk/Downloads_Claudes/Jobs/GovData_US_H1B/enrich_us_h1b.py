"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B/data/us_h1b_employers.db',
    'table': 'h1b_employers',
    'name_col': 'employer_name',
    'city_col': 'city',
    'country_tlds': ['.com', '.io', '.co', '.net', '.us'],
    'search_hint': 'USA',
    'email_source': 'us_scraper',
    'label': 'US',
}

if __name__ == "__main__":
    main_for_country(CONFIG)
