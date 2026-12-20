# college_suite_karwaan.py
# One-day special campaign (user, 2026-12-12): Karwaan, Jaipur evening, sponsored by PlacementHub.
# PlacementHub account (jain35, Firefox lane "brave"), Jaipur-district colleges only, 30 comments, fixed text.
# Own campaign folder campaigns/karwaan_jaipur_20261212 (campaign.json + its own comments DB + logs), so the
# regular placementhub_bcc_2026 campaign and college_suite.py / run_settings.json are not changed.
# Usage: python college_suite_karwaan.py [--preview]
import os
import sys
os.environ["COLLEGE_BROWSER"] = "brave"   # PlacementHub lane = jain35 Firefox on the Mac; set before college_config is imported
os.environ["COLLEGE_RUN_SETTINGS"] = "run_settings_karwaan.json"
from college_suite import main
if __name__ == "__main__":
    sys.exit(main())
