"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Denmark_SIRI/data/denmark_siri_certified.db',
    'table': 'denmark_siri_companies',
    'name_col': 'company_name',
    'city_col': None,
    'country_tlds': ['.dk', '.com', '.eu'],
    'search_hint': 'Denmark',
    'email_source': 'denmark_siri_scraper',
    'label': 'Denmark',
    'wikidata_id_col': 'cvr_number',
    'wikidata_id_prop': 'P1059',  # Danish CVR number
    'wikidata_country': 'Q35',  # Denmark
}

if __name__ == "__main__":
    main_for_country(CONFIG)
