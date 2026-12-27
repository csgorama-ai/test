"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM/data/singapore_mom_sponsors.db',
    'table': 'singapore_sponsors',
    'name_col': 'company_name',
    'city_col': 'location',
    'country_tlds': ['.sg', '.com.sg', '.com', '.io'],
    'search_hint': 'Singapore',
    'email_source': 'singapore_scraper',
    'label': 'Singapore',
}

if __name__ == "__main__":
    main_for_country(CONFIG)
