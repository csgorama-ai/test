"""Read-only: Naukri jobs skipped because they apply on the company's own site ("Apply on company site").
Opens each job page (no sign-in needed), clicks that button, records where it lands and which ATS runs it.
Nothing is applied here. Output: JobPortals/data/naukri_external.jsonl (one line per job), so the ATS
scripts (Workday, Breezy, ADP, ...) can take the links. Human speed: 6-15 s between pages.
Usage: python3 naukri_external_links.py [--max 10] [--days 30]
"""
from __future__ import annotations
import argparse, json, random, re, sqlite3, time
from pathlib import Path
import portal_common as P

NAUKRI_DB = P.CLAUDES / "Naukri_Automation_37" / "data" / "naukri_jobs.db"
OUT = P.ROOT / "data" / "naukri_external.jsonl"
ATS_HOSTS = [  # (regex on the landing URL, ATS name) - which ATS project can take the job
    (r"myworkdayjobs\.com|\.wd\d+\.myworkday", "workday"), (r"breezy\.hr", "breezy"),
    (r"workforcenow\.adp\.com|myjobs\.adp\.com|recruiting\.adp\.com", "adp"), (r"ultipro\.com|ukg\.", "ukg"),
    (r"greenhouse\.io", "greenhouse"), (r"lever\.co", "lever"), (r"smartrecruiters\.com", "smartrecruiters"),
    (r"oraclecloud\.com|taleo\.net", "oracle"), (r"successfactors|jobs\.sap\.com|career\d*\.successfactors", "successfactors"),
    (r"icims\.com", "icims"), (r"zohorecruit|recruit\.zoho", "zoho"), (r"teamtailor", "teamtailor"),
    (r"manatal|careers-page\.com", "manatal"), (r"workable\.com", "workable"), (r"darwinbox", "darwinbox"),
    (r"keka\.com", "keka"), (r"eightfold\.ai", "eightfold"), (r"ashbyhq", "ashby"), (r"freshteam", "freshteam"),
    (r"naukri\.com", "naukri (stayed on naukri)"),
]


def ats_of(url: str) -> str:
    return next((n for rx, n in ATS_HOSTS if re.search(rx, url or "", re.I)), "other")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=10)
    ap.add_argument("--days", type=int, default=30)
    a = ap.parse_args()
    done = set()
    if OUT.exists():
        done = {json.loads(l)["naukri_url"] for l in OUT.read_text(encoding="utf-8").splitlines() if l.strip()}
    con = sqlite3.connect(str(NAUKRI_DB))
    rows = con.execute(
        "SELECT job_url, job_title, company_name, status, applied_at FROM applied_jobs "
        "WHERE status IN ('skipped-no-button','skipped-company-site','skipped-external') "
        "AND applied_at >= datetime('now', ?) ORDER BY applied_at DESC", (f"-{a.days} days",)).fetchall()
    con.close()
    rows = [r for r in rows if r[0] and r[0] not in done][: a.max]
    run = P.Run("naukri_ext")
    run.log(f"{len(rows)} skipped Naukri job(s) from the last {a.days} days to check")
    counts = {}
    # the signed-in Naukri session (jain35 Firefox profile, Marionette 2828) - only when no Naukri run is active
    import socket, subprocess
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.firefox.options import Options
    from selenium.webdriver.firefox.service import Service
    if subprocess.run(["pgrep", "-f", "src/naukri_apply_jobs.py"], capture_output=True).returncode == 0:
        run.log("a Naukri run is active - not opening its browser now"); return 3
    prof = str(P.CLAUDES / "Naukri_Automation_37" / "firefox_profile"); port = 2828
    def port_open():
        try:
            socket.create_connection(("127.0.0.1", port), timeout=2).close(); return True
        except Exception:
            return False
    started = False
    if not port_open():
        subprocess.Popen(["/Applications/Firefox.app/Contents/MacOS/firefox", "-marionette", "-no-remote", "-profile", prof,
                          "https://www.naukri.com/"]); started = True
        for _ in range(30):
            time.sleep(2)
            if port_open():
                break
    from webdriver_manager.firefox import GeckoDriverManager
    for _try in range(2):        # 2026-12-14: geckodriver killed at start (status -9) on 13 Dec 00:15: one retry
        try:
            d = webdriver.Firefox(service=Service(GeckoDriverManager().install(),
                                                  service_args=["--marionette-port", str(port), "--connect-existing"]),
                                  options=Options())
            break
        except Exception as e:
            if _try or "unexpectedly exited" not in str(e):
                raise
            print("geckodriver exited at start - retrying once in 10 s", flush=True)
            time.sleep(10)
    d.set_page_load_timeout(90)
    try:
        for url, title, company, status, at in rows:
            rec = {"naukri_url": url, "title": title, "company": company, "naukri_status": status, "seen": at}
            P.pause("between_pages", run.log)
            main_h = d.current_window_handle
            try:
                d.get(url); time.sleep(5)
                body = d.find_element(By.TAG_NAME, "body").text[:5000]
                if re.search(r"verify you are human|captcha|access denied", body, re.I):
                    rec["result"] = "bot check"; run.log("STOP: bot check"); break
                if re.search(r"no longer (accepting|available)|job (has )?expired|this job is closed", body, re.I):
                    rec["result"] = "expired"
                else:
                    btns = [b for b in d.find_elements(By.XPATH, "//button | //a")
                            if b.is_displayed() and re.search(r"apply on company site", b.text or "", re.I)]
                    if not btns:
                        rec["result"] = "no company-site button" + (" (signed out?)" if re.search(r"\bLogin\b", body[:600]) else "")
                    else:
                        before = set(d.window_handles)
                        P.think(); d.execute_script("arguments[0].click();", btns[0]); time.sleep(7)
                        new = [h for h in d.window_handles if h not in before]
                        if new:
                            d.switch_to.window(new[0])
                        time.sleep(3)
                        rec.update(result="ok", external_url=d.current_url[:400], ats=ats_of(d.current_url))
                        if new:
                            d.close(); d.switch_to.window(main_h)
            except Exception as e:
                rec.setdefault("result", "error: " + str(e).splitlines()[0][:80])
                try:
                    d.switch_to.window(main_h)
                except Exception:
                    pass
            k = rec.get("ats", rec["result"])
            counts[k] = counts.get(k, 0) + 1
            run.log(f"  {k:14s} {(title or '')[:45]} | {rec.get('external_url', '')[:80]}")
            with open(OUT, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    finally:
        try:
            d.quit() if started else None
        except Exception:
            pass
    run.log("SUMMARY:", counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
