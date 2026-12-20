"""Pull newly posted jobs from ALL Workday companies (existing + newly found). Applies to nothing.

    python Workday/00_Pull_New_Jobs/pull_new_jobs.py            # search for new companies in Brave, then refresh all
    python Workday/00_Pull_New_Jobs/pull_new_jobs.py --no-search   # refresh known companies only (no browser)

Step 1 (optional, opens Brave): 01_Generate_Workday_Searches/run_searches_in_brave.py finds Workday companies
        and saves the result pages. A captcha or missing Brave stops only this step.
Step 2 (no browser): 02_.../import_workday_sites.py --expand-all imports those pages and asks every known
        company (old and new) for its open jobs through Workday's public API. Jobs already in the database are
        not added twice, and their status (applied, needs_review, ...) is left alone.
Then prints how many new jobs the apply step can use (same title rules as the apply script).
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

WORKDAY = Path(__file__).resolve().parents[1]
ATS = WORKDAY.parent
sys.path.insert(0, str(ATS))
from shared import common as C  # noqa: E402

SEARCH = WORKDAY / "01_Generate_Workday_Searches" / "run_searches_in_brave.py"
IMPORT = WORKDAY / "02_Import_Workday_Sites_From_Google_HTML" / "import_workday_sites.py"


def counts() -> dict:
    t = C.load_json("search_terms.json")
    inc = [k.lower() for k in t["apply_title_keywords"]]
    exc = [k.lower() for k in t.get("apply_title_exclude", [])]
    con = C.db()
    rows = con.execute("""SELECT j.title FROM workday_jobs j JOIN workday_sites s ON s.api_url=j.api_url
        WHERE j.status='pending' AND s.apply_mode NOT IN ('captcha','blocked','parked','invalid')""").fetchall()
    usable = sum(1 for (title,) in rows if any(k in (title or "").lower() for k in inc)
                 and not any(k in (title or "").lower() for k in exc))
    return {"companies": con.execute("SELECT COUNT(*) FROM workday_sites").fetchone()[0],
            "jobs": con.execute("SELECT COUNT(*) FROM workday_jobs").fetchone()[0],
            "pending": con.execute("SELECT COUNT(*) FROM workday_jobs WHERE status='pending'").fetchone()[0],
            "usable": usable}


def run(script: Path, *args: str) -> int:
    print(f"\n--- {script.name} {' '.join(args)}", flush=True)
    return subprocess.call([sys.executable, str(script), *args], cwd=str(ATS))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-search", action="store_true", help="skip the Brave search for new companies")
    a = ap.parse_args()
    t0, before = time.time(), counts()
    print(f"Before: {before['companies']} companies, {before['jobs']} jobs, {before['pending']} pending, "
          f"{before['usable']} you can apply to")

    if a.no_search:
        print("\nStep 1 skipped: not searching for new companies (--no-search).")
    elif run(SEARCH):
        print("Step 1 did not finish (Brave missing, captcha or error). Continuing with step 2.")

    rc = run(IMPORT, "--expand-all")
    after = counts()
    mins = (time.time() - t0) / 60
    summary = (f"New companies: {after['companies'] - before['companies']} (now {after['companies']})\n"
               f"New jobs listed: {after['jobs'] - before['jobs']} (now {after['jobs']})\n"
               f"New jobs you can apply to: {after['usable'] - before['usable']} "
               f"(queue now {after['usable']}; run 00_Run_Full_Pipeline to apply)")
    print(f"\n=== Pull finished in {mins:.0f} min ===\n{summary}")
    C.notify("Workday job pull finished" + (" (import errors)" if rc else ""), summary, tags="inbox_tray")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
