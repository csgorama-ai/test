# college_suite_suneel.py (user 2026-12-26)
# @jain35 (Firefox, port 2831) running the Suneel Agarwal communication-skills campaign
# (campaigns/suneel_agarwal_2027: own campaign.json + own comments database). ONE comment per post.
# Does not change college_suite.py / run_settings.json (GPT Guru campaign).
# Usage: python college_suite_suneel.py [--max N] [--preview]
import os
import sys
os.environ["COLLEGE_BROWSER"] = "brave"   # on the Mac this key = Firefox / jain35 lane; set before college_config is imported
os.environ["COLLEGE_RUN_SETTINGS"] = "run_settings_suneel.json"
from college_suite import main
if __name__ == "__main__":
    sys.exit(main())
