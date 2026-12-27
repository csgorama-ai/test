"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_NewZealand_Sponsors/data/newzealand_sponsored_employers.db',
    'table': 'newzealand_sponsors',
    'name_col': 'company_name',
    'city_col': 'city',
    'country_tlds': ['.co.nz', '.nz', '.com'],
    'search_hint': 'New Zealand',
    'email_source': 'newzealand_scraper',
    'label': 'NewZealand',
}

if __name__ == "__main__":
    main_for_country(CONFIG)
