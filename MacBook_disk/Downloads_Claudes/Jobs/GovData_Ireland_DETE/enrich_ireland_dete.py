"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Ireland_DETE/data/ireland_dete_sponsors.db',
    'table': 'ireland_sponsors',
    'name_col': 'company_name',
    'city_col': 'location',
    'country_tlds': ['.ie', '.com', '.co.uk'],
    'search_hint': 'Ireland',
    'email_source': 'ireland_scraper',
    'label': 'Ireland',
    'wikidata_country': 'Q27',  # Ireland
}

if __name__ == "__main__":
    main_for_country(CONFIG)
