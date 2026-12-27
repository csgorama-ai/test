"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Australia_Sponsors/data/australia_sponsored_employers.db',
    'table': 'australia_sponsors',
    'name_col': 'company_name',
    'city_col': 'city',
    'country_tlds': ['.com.au', '.com', '.io', '.co'],
    'search_hint': 'Australia',
    'email_source': 'australia_scraper',
    'label': 'Australia',
}

if __name__ == "__main__":
    main_for_country(CONFIG)
