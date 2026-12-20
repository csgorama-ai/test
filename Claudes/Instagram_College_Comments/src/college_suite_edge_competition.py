# college_suite_edge_competition.py
# Internsafar (Edge) account running the PlacementHub competition campaign.
# Shares campaigns/placementhub_bcc_2026 (same campaign.json + comments DB) with
# college_suite.py / placementhub, so colleges already commented are skipped and
# this account continues from where PlacementHub left off.
# Does not change college_suite_edge.py / run_settings_edge.json (Internsafar default).
# Usage: python college_suite_edge_competition.py [--preview]
import os
import sys

os.environ["COLLEGE_BROWSER"] = "edge"   # must be set before college_config is imported
os.environ["COLLEGE_RUN_SETTINGS"] = "run_settings_edge_competition.json"

from college_suite import main

if __name__ == "__main__":
    sys.exit(main())
