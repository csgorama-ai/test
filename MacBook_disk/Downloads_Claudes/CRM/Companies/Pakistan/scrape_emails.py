"""Pakistan company email scraper — delegates to shared parallel CRM scraper."""
import sys
from pathlib import Path

CRM_ROOT = Path(__file__).resolve().parents[2]
CONFIG = CRM_ROOT / "Configs" / "config_pakistan.json"
sys.path.insert(0, str(CRM_ROOT / "python_scripts"))

# Prefer shared parallel implementation
sys.argv = [sys.argv[0], "--workers", "15", str(CONFIG)]
from scrape_emails import run_email_scraper  # noqa: E402

if __name__ == "__main__":
    try:
        run_email_scraper()
    except Exception:
        import traceback

        print("\n========================================================")
        traceback.print_exc()
        print("========================================================")
        input("\n[FATAL ERROR] The script crashed! Press Enter to close this window...")
