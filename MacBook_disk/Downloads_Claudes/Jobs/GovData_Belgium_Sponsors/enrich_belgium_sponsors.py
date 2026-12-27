"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Belgium_Sponsors/data/belgium_sponsored_employers.db',
    'table': 'belgium_sponsors',
    'name_col': 'company_name',
    'city_col': 'city',
    'country_tlds': ['.be', '.com', '.eu'],
    'search_hint': 'Belgium',
    'email_source': 'belgium_scraper',
    'label': 'Belgium',
    'wikidata_id_col': 'kbo_number',
    'wikidata_id_prop': 'P3376',  # Belgian enterprise number (KBO)
    'wikidata_country': 'Q31',  # Belgium
}

if __name__ == "__main__":
    main_for_country(CONFIG)
