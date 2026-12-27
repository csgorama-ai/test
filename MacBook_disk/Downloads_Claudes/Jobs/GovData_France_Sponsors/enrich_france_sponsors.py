"""Thin wrapper: parallel website + email enrichment via govdata_enrich_engine."""
import sys
from pathlib import Path

JOBS_ROOT = Path(__file__).resolve().parents[1]
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from govdata_enrich_engine import main_for_country

CONFIG = {
    'db_path': '/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_France_Sponsors/data/france_sponsored_employers.db',
    'table': 'france_sponsors',
    'name_col': 'company_name',
    'city_col': 'city',
    'country_tlds': ['.fr', '.com', '.eu'],
    'search_hint': 'France',
    'email_source': 'france_scraper',
    'label': 'France',
    'wikidata_id_col': 'siren_siret',
    'wikidata_id_prop': 'P1616',  # SIREN number
    'wikidata_country': 'Q142',  # France
}

if __name__ == "__main__":
    main_for_country(CONFIG)
