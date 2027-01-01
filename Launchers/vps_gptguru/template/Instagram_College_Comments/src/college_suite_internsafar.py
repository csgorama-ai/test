# college_suite_internsafar.py - VPS: the internsafar2026 lane ("edge") on the GPT Guru campaign.
# Same as the Mac's college_suite_edge_competition.py: shares campaigns/gpt_guru_2027 with the PlacementHub lane,
# so a college commented by one account is skipped by the other.
import os
import sys
os.environ["COLLEGE_BROWSER"] = "edge"   # must be set before college_config is imported
os.environ["COLLEGE_RUN_SETTINGS"] = "run_settings_edge_competition.json"
from college_suite import main
if __name__ == "__main__":
    sys.exit(main())
