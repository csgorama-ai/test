"""
Script 9 - Campus Hiring Drive, fully automatic (nobody needs to be at the PC).

Runs three steps one after another, each watched for hangs and crashes:
  1. search_unattended.py  - the campus Google searches; each results page is saved (SingleFile auto-save,
                             or by the script itself when auto-save is off)
  2. extract_resilient.py  - Script 08 unchanged: moves the saved pages into inbox\\, opens the LinkedIn posts
                             and profiles (self-repairing Edge), writes csv\\campus_contacts_HHMM.csv
  3. Script 04             - the HTML status report (not opened)

A step that prints nothing for its HANG_MINUTES, or ends with an error, is ended (with everything it
started, e.g. its Edge) and started again, up to MAX_RESTARTS times; it carries on from where it stopped.
If a step still fails, the next steps run anyway on whatever was saved.

Flags (passed to step 1): --only TEXT, --force, --no-record, --reset, --dry-run (plan only, nothing opened).
--no-scrape is passed to step 2 (import Google snippets only, no Edge).
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LOG_DIR = HERE / "logs"
MAX_RESTARTS = 3
RESTART_WAIT = 60
EXIT_STOPPED = 3

STEP1_FLAGS = ("--force", "--no-record", "--reset", "--dry-run")


class Step:
    def __init__(self, name: str, cmd: list[str], hang_minutes: float) -> None:
        self.name, self.cmd, self.hang = name, cmd, hang_minutes * 60


def keep_pc_awake() -> None:
    """Mac: caffeinate keeps the Mac from idle-sleeping while this process runs (was SetThreadExecutionState)."""
    try:
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:  # noqa: BLE001
        pass


class Runner:
    def __init__(self, log_path: Path) -> None:
        self.log_path = log_path
        self.last_output = time.time()

    def say(self, msg: str) -> None:
        line = f"{datetime.now():%H:%M:%S}  [Script 9] {msg}"
        print(line, flush=True)
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def _pump(self, proc: subprocess.Popen) -> None:
        with self.log_path.open("a", encoding="utf-8") as fh:
            for raw in iter(proc.stdout.readline, b""):
                self.last_output = time.time()
                line = raw.decode("utf-8", errors="replace")
                sys.stdout.write(line)
                sys.stdout.flush()
                fh.write(line)
                fh.flush()

    @staticmethod
    def kill_tree(pid: int) -> None:
        """Mac: end the step and everything it started, children first (was taskkill /T /F)."""
        try:
            kids = subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()
        except Exception:  # noqa: BLE001
            kids = []
        for k in kids:
            if k.isdigit():
                Runner.kill_tree(int(k))
        try:
            os.kill(pid, 15)
        except OSError:
            pass

    def run_step(self, step: Step) -> int:
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        restarts = 0
        while True:
            self.say(f"--- {step.name} ---")
            self.last_output = time.time()
            proc = subprocess.Popen(step.cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=ROOT)
            pump = threading.Thread(target=self._pump, args=(proc,), daemon=True)
            pump.start()
            while proc.poll() is None and time.time() - self.last_output < step.hang:
                time.sleep(2)
            code = proc.poll()
            if code is None:
                self.say(f"{step.name}: nothing printed for {step.hang / 60:.0f} min - it looks hung. "
                         "Ending it (and the Edge it opened).")
                self.kill_tree(proc.pid)
            else:
                pump.join(timeout=5)
                if code == 0:
                    return 0
                if code == EXIT_STOPPED:
                    self.say(f"{step.name} stopped on purpose (see above) - not restarting it.")
                    return code
                self.say(f"{step.name} ended with an error (exit code {code}).")
            restarts += 1
            if restarts > MAX_RESTARTS:
                self.say(f"{step.name}: restarted {MAX_RESTARTS} times already - moving on. What was done is kept.")
                return code if code else 4
            self.say(f"starting {step.name} again in {RESTART_WAIT}s ({restarts}/{MAX_RESTARTS}); "
                     "it carries on from where it stopped")
            time.sleep(RESTART_WAIT)


def public_ip() -> str:
    """The public IP this run used (user 2026-12-25): from the on-demand launcher (CAMPUS_PUBLIC_IP), else asked now."""
    import os, urllib.request
    ip = os.environ.get("CAMPUS_PUBLIC_IP", "").strip()
    if ip and ip != "?":
        return ip
    try:
        return urllib.request.urlopen("https://api.ipify.org", timeout=8).read().decode().strip() or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


CSV_EMAIL_TO = "placementhub.support@gmail.com"                     # user 2026-12-26
EMAIL_CONFIG = Path("/Volumes/Seagate/Claudes/ATS/email_config729.json")  # Gmail app password (jainsandeep729) - never printed


def email_csv(path, caption: str) -> bool:   # path = one file or a list of files (2027-01-01: colleges + corporates)
    """2026-12-26 (user): also email the clean CSV to placementhub.support@gmail.com, from jainsandeep729@gmail.com
    (its app password, until another Google app password is set up). Never raises."""
    try:
        import json as _j, smtplib
        from email.message import EmailMessage
        addr, pw = next(iter(_j.loads(EMAIL_CONFIG.read_text(encoding="utf-8"))["profiles"].items()))
        msg = EmailMessage()
        msg["From"], msg["To"] = addr, CSV_EMAIL_TO
        msg["Subject"] = f"Campus hiring drive contacts - {date.today():%d %b %Y}"
        msg.set_content(caption + "\n\nAttached: the colleges file and the corporates file (all runs merged, posts from "
                        "India only, with the date of each post).\nSent automatically by the Campus Script.")
        for f in (path if isinstance(path, (list, tuple)) else [path]):
            msg.add_attachment(Path(f).read_bytes(), maintype="text", subtype="csv", filename=Path(f).name)
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
            smtp.login(addr, pw)
            smtp.send_message(msg)
        return True
    except Exception as e:  # noqa: BLE001
        print(f"   (CSV email failed: {type(e).__name__}: {str(e)[:120]})")
        return False


def send_csv_on_telegram(r: "Runner", started: float, results: list) -> None:
    """Mac (README_MAC 3a/3b, user 2026-12-21): after extraction run the cleanup step (Script 10,
    10_Clean_Contacts_CSV/clean_contacts.py: all runs merged, Record Type, Email 1-2, Phone 1-3, Phone Status,
    overrides.csv) and send csv/campus_contacts_clean.csv on Telegram - also when queries were skipped.
    The Unclear rows go to csv/campus_contacts_unclear.csv (kept separately, not sent). No token in the code."""
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram, telegram_document
    except Exception as e:  # noqa: BLE001
        r.say(f"Telegram not available: {e}")
        return
    try:
        sys.path.insert(0, str(ROOT / "10_Clean_Contacts_CSV"))
        import clean_contacts as cc
        old = set()
        if cc.OUT.exists():
            import csv as _csv
            with cc.OUT.open(encoding="utf-8-sig", newline="") as fh:
                old = {x["Profile URL"] or x["Name"] for x in _csv.DictReader(fh)}
        main_rows, unclear, fields = cc.build(cc.raw_files())
        files = cc.write_all(main_rows, unclear, fields)   # 2027-01-01 user: colleges / corporates files, India only
    except Exception as e:  # noqa: BLE001
        r.say(f"cleanup step failed: {e}")
        _telegram("❗ IMPORTANT\nCampus hiring drive: FAILED", f"The cleanup step (Script 10) failed ({e}).\n"
                  "ACTION - see 09_Full_Automation/logs")
        return
    col = sum(x["Record Type"] == "College" for x in main_rows)
    new = sum((x["Profile URL"] or x["Name"]) not in old for x in main_rows) if old else len(main_rows)
    phones = sum(x["Phone Status"] != "not available" for x in main_rows)
    skipped = [name.split(":")[0] for name, code in results if code != 0]
    caption = (f"Campus hiring drive {date.today():%d %b}: {len(main_rows)} contacts ({new} new) - College {col}, "
               f"Corporate {len(main_rows) - col}; {phones} with a phone. {len(unclear)} Unclear kept separately."
               + (f" Problems: {', '.join(skipped)} (see the log)." if skipped else ""))
    caption += (f" Left out: {files['not_india'][1]} from posts outside India, "
                f"{files['not_hiring'][1]} from posts that are not about hiring.")
    caption += f" Public IP of this run: {public_ip()}."              # user 2026-12-25
    ok = True
    for key in ("colleges", "corporates"):                             # 2027-01-01 user: two files
        fpath, n = files[key]
        ok = telegram_document(str(fpath), f"❗ IMPORTANT\n{key.title()}: {n} contacts\n" + caption, "text/csv") and ok
    r.say(f"Telegram: {'sent' if ok else 'FAILED to send'} {files['colleges'][0].name} + {files['corporates'][0].name} "
          f"({len(main_rows)} contacts, {new} new)")
    sent = email_csv([files["colleges"][0], files["corporates"][0]], caption)                                  # 2026-12-26 user: CSV by email too
    r.say(f"Email: {'sent' if sent else 'FAILED'} colleges + corporates files to {CSV_EMAIL_TO}")
    if not sent:
        _telegram("Campus hiring drive: CSV email FAILED", f"The CSV could not be emailed to {CSV_EMAIL_TO} (it was sent on Telegram).\n"
                  "ACTION - check the Gmail app password (ATS/email_config729.json)")


SWITCH_WIFI = "/Volumes/Seagate/Launchers/Switch_WiFi.command"
HOME_SWITCHED_MARK = "/tmp/campus_home_switched"     # tells the launcher the Wi-Fi is already back on Misty_5G


def wifi_home_after_google(r: "Runner") -> None:
    """2026-12-31 (user): only the Google searches (Step 1) need the phone hotspot. As soon as they are done the Mac
    goes back to the home broadband (Misty_5G); the LinkedIn part (Step 2) and the report run on it.
    Only when the on-demand launcher asks for it (CAMPUS_HOME_AFTER_GOOGLE=1). A failed switch is not fatal: the run
    goes on over the hotspot and the launcher tries again at the end."""
    if os.environ.get("CAMPUS_HOME_AFTER_GOOGLE") != "1":
        return
    r.say("Google searches done - switching the Wi-Fi back to the home broadband (Misty_5G) for the LinkedIn part")
    try:
        p = subprocess.run(["/bin/zsh", SWITCH_WIFI, "home"], capture_output=True, text=True, timeout=180)
        ok, out = p.returncode == 0, (p.stdout + p.stderr).strip()
    except Exception as e:  # noqa: BLE001
        ok, out = False, f"{type(e).__name__}: {e}"
    for line in out.splitlines()[-4:]:
        r.say("   " + line)
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram
        if ok:
            Path(HOME_SWITCHED_MARK).write_text(str(time.time()))
            ip = next((l.split(":", 1)[1].strip() for l in out.splitlines() if l.startswith("Public IP:")), "?")
            _telegram("Internet switched: home broadband",
                      f"Campus Script: Google searches done, the Mac is back on the home broadband 'Misty_5G' "
                      f"(public IP {ip}). The LinkedIn part runs on it now.")
        else:
            _telegram("⚠️ Internet NOT switched back yet",
                      "Campus Script: Google searches done, but the switch to the home broadband 'Misty_5G' failed. "
                      "The LinkedIn part goes on over the hotspot; the launcher tries again at the end.")
    except Exception as e:  # noqa: BLE001
        r.say(f"Telegram not sent: {e}")


PROFILE_TARGETS = ROOT / "csv" / "profile_targets.txt"


def write_profile_targets(r: "Runner") -> None:
    """2027-01-01 (user): the company of a corporate poster should be their latest organisation, and the country should
    be known. LinkedIn shows logged-out visitors a sign-up page instead of most profiles (14 of 16 on 1 Jan), so the
    profiles are NOT opened; Step 1b reads Google's result for each profile instead (google_profile_lookup.py).
    Written: profile links of corporate posters without a company and of posters whose country is Unknown."""
    import csv as _csv
    try:
        urls = []
        f = ROOT / "csv" / "campus_contacts_corporates.csv"
        if f.exists():
            with f.open(encoding="utf-8-sig", newline="") as fh:
                urls += [x["Profile URL"] for x in _csv.DictReader(fh)
                         if not (x.get("Corporate Name") or "").strip() and "/in/" in (x.get("Profile URL") or "")]
        f = ROOT / "csv" / "campus_contacts_clean.csv"
        if f.exists():
            with f.open(encoding="utf-8-sig", newline="") as fh:
                urls += [x["Profile URL"] for x in _csv.DictReader(fh)
                         if (x.get("Post Country") or "Unknown") == "Unknown" and "post" in (x.get("Found in") or "").lower()
                         and "/in/" in (x.get("Profile URL") or "")]
        PROFILE_TARGETS.write_text("\n".join(dict.fromkeys(urls)) + "\n", encoding="utf-8")
        os.environ.pop("CAMPUS_OPEN_PROFILES", None)     # no LinkedIn profile pages (sign-up wall)
        r.say(f"profile targets: {len(set(urls))} poster(s) without a company / country - looked up on Google (Step 1b)")
    except Exception as e:  # noqa: BLE001
        r.say(f"profile targets not written: {e}")


def notify_failure(body: str) -> None:
    """Failure notification (user 2026-12-22): the run or one of its steps was aborted."""
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram
        _telegram("❗ IMPORTANT\nCampus hiring drive: FAILED", body + f"\nPublic IP of this run: {public_ip()}."
                  "\nACTION - see Campus_Hiring_Drive_LinkedIn/09_Full_Automation/logs")
    except Exception as e:  # noqa: BLE001
        print(f"Telegram not sent: {e}")


def main() -> int:
    try:
        return _main()
    except SystemExit:
        raise
    except BaseException as e:  # noqa: BLE001
        notify_failure(f"The run aborted with an error: {type(e).__name__}: {e}")
        return 1


def _main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    args = sys.argv[1:]
    day = date.today().isoformat()
    LOG_DIR.mkdir(exist_ok=True)
    r = Runner(LOG_DIR / f"full_auto_{day}.log")
    keep_pc_awake()

    step1 = [a for a in args if a in STEP1_FLAGS]
    if "--only" in args and args.index("--only") + 1 < len(args):
        step1 += ["--only", args[args.index("--only") + 1]]
    step2 = [a for a in args if a == "--no-scrape"]
    dry = "--dry-run" in args
    py = [sys.executable, "-u"]

    steps = [Step("Step 1: campus Google searches", [*py, str(HERE / "search_unattended.py"),
                                                    f"--today={day}", *step1], hang_minutes=15)]
    if not dry:
        steps += [
            Step("Step 2: move saved pages, open posts and profiles, extract contacts (Script 08)",
                 [*py, str(HERE / "extract_resilient.py"), *step2], hang_minutes=10),
            Step("Step 3: status report (Script 04)",
                 [*py, str(ROOT / "04_Generate_Status_Report" / "generate_status_report.py"), "--no-open"],
                 hang_minutes=5),
        ]
    run_started = time.time()
    if not dry:
        write_profile_targets(r)          # 2027-01-01 user: open corporate posters' profiles (logged out) for the company
    r.say(f"Campus full automation started ({len(steps)} step(s)). Log: {r.log_path}")
    results = []
    try:
        for i, step in enumerate(steps):
            results.append((step.name, r.run_step(step)))
            if i == 0 and not dry:
                # 2027-01-01 user: the posters' company / location from Google (still on the hotspot), then home Wi-Fi
                results.append(("Step 1b: poster profiles on Google",
                                r.run_step(Step("Step 1b: poster profiles on Google (company / location)",
                                                [*py, str(HERE / "google_profile_lookup.py")], hang_minutes=10))))
                wifi_home_after_google(r)                # 2026-12-31 user: hotspot only for the Google searches
    except KeyboardInterrupt:
        r.say("stopped by you (Ctrl+C).")
        notify_failure("The run was stopped (Ctrl+C) before it finished.")
        return 1
    if not dry:
        send_csv_on_telegram(r, run_started, results)
    r.say("=== summary ===")
    for name, code in results:
        r.say(f"  {'OK    ' if code == 0 else 'FAILED'}  {name}" + ("" if code == 0 else f" (exit code {code})"))
    failed = [(name, code) for name, code in results if code != 0]
    if failed:
        notify_failure("Aborted step(s): " + "; ".join(
            f"{name.split(':')[0]} (exit {code}{', stopped on purpose' if code == EXIT_STOPPED else ''})"
            for name, code in failed) + ". The CSV was still built from what was saved.")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
