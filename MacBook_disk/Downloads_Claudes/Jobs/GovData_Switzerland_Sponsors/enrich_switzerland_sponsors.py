"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Switzerland_Sponsors/data/switzerland_sponsored_employers.db',
    'table': 'switzerland_sponsors',
    'name_col': 'company_name',
    'city_col': 'city',
    'country_tlds': ['.ch', '.com', '.de'],
    'search_hint': 'Switzerland',
    'email_source': 'switzerland_scraper',
    'label': 'Switzerland',
    'wikidata_country': 'Q39',  # Switzerland
}

if __name__ == "__main__":
    main_for_country(CONFIG)
