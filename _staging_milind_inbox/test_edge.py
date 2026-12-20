# One-off: open one LinkedIn post in Edge InPrivate on the Mac and scrape it (no send, no DB write).
import sys
sys.argv = ["Zinbox_hiring_suite.py", "--self-test"]
sys.path.insert(0, "/Volumes/Seagate/Claudes/LinkedIn_Inbox_Hiring_Emailer_PublicLI_68/src")
import Zinbox_hiring_suite as s  # noqa: E402  (sets up paths and logging)
from public_linkedin_browser import get_public_linkedin_browser, close_public_linkedin_browser, scrape_linkedin_post_public

d = get_public_linkedin_browser("about:blank", force_relaunch=True)
print("driver:", bool(d))
try:
    (text, links), resolved = scrape_linkedin_post_public(d, "https://lnkd.in/p/dS7vT6F5")
    print("resolved:", resolved)
    print("chars:", len(text or ""), "links:", len(links or []))
    print((text or "")[:300])
finally:
    close_public_linkedin_browser(d)
