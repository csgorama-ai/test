"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Germany_Sponsors/data/germany_sponsored_employers.db',
    'table': 'germany_sponsors',
    'name_col': 'company_name',
    'city_col': 'city',
    'country_tlds': ['.de', '.com', '.eu'],
    'search_hint': 'Germany',
    'email_source': 'germany_scraper',
    'label': 'Germany',
    'wikidata_country': 'Q183',  # Germany (HRB numbers are not unique; name match only)
}

if __name__ == "__main__":
    main_for_country(CONFIG)
