# college_suite_edge.py
# Second Instagram account: same college comments run as college_suite.py, in Microsoft Edge
# (own profile edge_profile, port 9227, config/run_settings_edge.json). Shares data/college_comments.db with Brave.
# Usage: python college_suite_edge.py [--preview]
import os
import sys

os.environ["COLLEGE_BROWSER"] = "edge"   # must be set before college_config is imported

from college_suite import main

if __name__ == "__main__":
    sys.exit(main())
