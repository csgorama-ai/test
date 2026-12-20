# college_test_edge.py
# Test run for the Edge account: open Edge, verify the Instagram login and open our own handle. Never likes or comments.
# Usage: python college_test_edge.py [--close]   (default leaves Edge running)
import os
import sys

os.environ["COLLEGE_BROWSER"] = "edge"   # must be set before college_config is imported

from college_test_brave import main

if __name__ == "__main__":
    sys.exit(main())
