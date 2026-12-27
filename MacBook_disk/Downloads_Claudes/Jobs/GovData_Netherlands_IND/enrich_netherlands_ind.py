"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Netherlands_IND/data/netherlands_ind_sponsors.db',
    'table': 'netherlands_sponsors',
    'name_col': 'company_name',
    'city_col': None,
    'country_tlds': ['.nl', '.com', '.eu'],
    'search_hint': 'Netherlands',
    'email_source': 'netherlands_scraper',
    'label': 'Netherlands',
    'wikidata_id_col': 'kvk_number',
    'wikidata_id_prop': 'P3220',  # KvK company ID
    'wikidata_country': 'Q55',  # Netherlands
}

if __name__ == "__main__":
    main_for_country(CONFIG)
