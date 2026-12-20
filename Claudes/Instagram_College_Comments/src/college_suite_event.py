# college_suite_event.py
# Event campaign runner lane (user, 2026-12-12): the PlacementHub account (jain35, Firefox lane "brave") posts one
# comment per college of one city: an AI opening about the college's latest post + the fixed event block.
# Started by run_event_campaign.py, which prepares campaigns/<event id>/ and config/run_settings_event.json.
# The regular campaign (college_suite.py / run_settings.json / placementhub_bcc_2026) is not changed.
import os
import sys
os.environ["COLLEGE_BROWSER"] = "brave"   # set before college_config is imported
os.environ["COLLEGE_RUN_SETTINGS"] = "run_settings_event.json"
from college_suite import main
if __name__ == "__main__":
    sys.exit(main())
