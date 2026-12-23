"""Offline test: LinkedIn post links are counted when direct or wrapped by Google; Google's own links are not."""
import sys
sys.argv = ["x"]
import search_unattended as su
from playwright.sync_api import sync_playwright

HTML = """<html><body>
<a href="https://www.linkedin.com/posts/abc_hiring-activity-1">direct</a>
<a href="https://www.google.com/url?q=https://www.linkedin.com/posts/def_campus-activity-2&sa=U">wrapped</a>
<a href="/url?url=https%3A%2F%2Fin.linkedin.com%2Fposts%2Fghi_tpo-activity-3">wrapped relative</a>
<a href="https://www.google.com/search?q=site:linkedin.com/posts/+hiring&tbm=isch">google images</a>
<a href="https://www.linkedin.com/in/someone">profile, not a post</a>
<div class="g"><a href="https://www.linkedin.com/posts/abc_hiring-activity-1"><h3>dup</h3></a></div>
</body></html>"""

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page()
    pg.goto("https://www.google.com/search?q=x") if False else pg.set_content(HTML)
    info = pg.evaluate("() => {" + su.c7.PAGE_JS + "}")
    print("posts counted:", info["posts"], "(expect 4: 3 links + 1 duplicate)")
    print("classify:", su.c7.classify(info))
    res = pg.evaluate("() => {" + su.RESULTS_JS + "}")
    print("results saved:", [r["href"] for r in res], "(expect 3 unique)")
    b.close()
