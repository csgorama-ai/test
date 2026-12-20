"""Open the job's apply flow and report whether Oracle says we already applied. Never submits."""
import re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02_Apply_Jobs"))
import apply_oracle_job as J
from playwright.sync_api import sync_playwright

JOB = "https://eeho.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_45001/job/348190"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    pg.set_default_timeout(15000)
    try:
        J.authenticate(pg, JOB)
    except Exception as e:
        J.log("auth step ended:", str(e).splitlines()[0][:200])
    pg.wait_for_timeout(5000)
    J.log("url:", pg.url)
    txt = pg.inner_text("body")
    for pat in (r"already applied", r"you applied", r"application (was|has been) submitted", r"my applications", r"applied on", r"under consideration|in review|submitted"):
        mm = re.search(rf".{{0,80}}{pat}.{{0,80}}", txt, re.I | re.S)
        if mm:
            J.log("MATCH:", mm.group(0).replace("\n", " / "))
    J.log("text:", txt[:700].replace("\n", " / "))
    J.shot(pg, "check_applied")
    b.close()
