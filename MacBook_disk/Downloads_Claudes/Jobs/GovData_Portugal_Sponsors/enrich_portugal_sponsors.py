"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Portugal_Sponsors/data/portugal_sponsored_employers.db',
    'table': 'portugal_sponsors',
    'name_col': 'company_name',
    'city_col': 'city',
    'country_tlds': ['.pt', '.com', '.eu'],
    'search_hint': 'Portugal',
    'email_source': 'portugal_scraper',
    'label': 'Portugal',
    'wikidata_id_col': 'nif_number',
    'wikidata_id_prop': 'P3608',  # EU VAT number
    'wikidata_id_same_country': True,
    'wikidata_country': 'Q45',  # Portugal
}

if __name__ == "__main__":
    main_for_country(CONFIG)
