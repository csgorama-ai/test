"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Finland_Sponsors/data/finland_sponsored_employers.db',
    'table': 'finland_sponsors',
    'name_col': 'company_name',
    'city_col': 'city',
    'country_tlds': ['.fi', '.com', '.eu'],
    'search_hint': 'Finland',
    'email_source': 'finland_scraper',
    'label': 'Finland',
    'wikidata_id_col': 'business_id',
    'wikidata_id_prop': 'P12980',  # Finnish Business ID
    'wikidata_country': 'Q33',  # Finland
}

if __name__ == "__main__":
    main_for_country(CONFIG)
