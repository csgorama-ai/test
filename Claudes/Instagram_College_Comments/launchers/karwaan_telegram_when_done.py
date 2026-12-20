"""One-off (user, 2026-12-12): wait until the Karwaan Instagram campaign has finished, then send one Telegram
message (@SandeepMacbot) with the result. Sent directly, not through the 30-min ntfy gate, because the user asked
for this message. Checks once a minute (local process check only, no network until the single send)."""
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
from ntfy_gate import _telegram  # noqa: E402

DB = "/Volumes/Seagate/Claudes/Instagram_College_Comments/campaigns/karwaan_jaipur_20261212/data/college_comments.db"


def running() -> bool:
    return subprocess.run(["pgrep", "-f", "Run_Karwaan_Jaipur_Campaign.command|college_suite_karwaan.py"],
                          capture_output=True).returncode == 0


while running():
    time.sleep(60)
con = sqlite3.connect(DB)
rows = con.execute("select handle, college_name from college_comments order by commented_at").fetchall()
skips = con.execute("select count(*) from college_skips").fetchone()[0]
lines = "\n".join(f"{i}. {n or h} (@{h})" for i, (h, n) in enumerate(rows, 1))
msg = (f"Finished at {time.strftime('%H:%M')}: {len(rows)} comments posted on Jaipur college posts "
       f"(target 30), {skips} colleges skipped (private / no posts).\n\n{lines}\n\n"
       "Jobs scheduled during the campaign were not run today; all schedules continue normally from tomorrow.")
print("telegram sent:", _telegram("Karwaan Instagram campaign done", msg))
