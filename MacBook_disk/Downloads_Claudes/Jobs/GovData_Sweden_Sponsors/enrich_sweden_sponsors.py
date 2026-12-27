"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Sweden_Sponsors/data/sweden_sponsored_employers.db',
    'table': 'sweden_sponsors',
    'name_col': 'company_name',
    'city_col': 'city',
    'country_tlds': ['.se', '.com'],
    'search_hint': 'Sweden',
    'email_source': 'sweden_scraper',
    'label': 'Sweden',
    'wikidata_id_col': 'org_number',
    'wikidata_id_prop': 'P6460',  # Swedish organisation number
    'wikidata_country': 'Q34',  # Sweden
}

if __name__ == "__main__":
    main_for_country(CONFIG)
