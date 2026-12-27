"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors/data/uk_sponsored_employers.db',
    'table': 'uk_sponsors',
    'name_col': 'organisation_name',
    'city_col': 'town_city',
    'country_tlds': ['.co.uk', '.com', '.uk', '.io'],
    'search_hint': 'UK',
    'email_source': 'uk_scraper',
    'label': 'UK',
    'wikidata_country': 'Q145',  # United Kingdom (no Companies House number in DB; name match only)
}

if __name__ == "__main__":
    main_for_country(CONFIG)
