#!/usr/bin/env python3
"""Wait for a running script (by PID) to finish, then email a short summary from its log.

Usage:
  python3 email_when_run_finishes.py --pid 589 --log <run.log> [--launcher-log <launcher.log>]
         --label "Naukri Sandeep (jain35)" --to sandeepjain200019@gmail.com

Sender: jain1001sandeep@gmail.com via Gmail SMTP, app password from Claudes/email1001.json
({"profiles": {"email@gmail.com": "app-password"}}) - same file the Gomathy report uses.
"""
import argparse
import json
import os
import re
import smtplib
import time
from datetime import datetime
from email.mime.text import MIMEText

CLAUDES = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SENDER = "jain1001sandeep@gmail.com"
APP_PASSWORD_FILE = os.path.join(CLAUDES, "email1001.json")


def pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def read(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def summarize(log_text, launcher_text):
    lines = [l for l in log_text.splitlines() if l.strip()]
    applied = re.findall(r"number of applications made in the cycle is (\d+)", log_text + launcher_text)
    if not applied and "Submission successful" in log_text:
        applied = [str(log_text.count("Submission successful"))]
    stop = re.findall(r" - INFO - (Reached .*?(?:limit|Stopping)[^\n]*)", log_text)
    exit_code = re.findall(r"Python exit code: (\-?\d+)", launcher_text)
    jobs = list(dict.fromkeys(re.findall(r"\[CHATBOT Q&A\] Job: (.+)", log_text)))
    errors = [l for l in lines if " - ERROR - " in l]
    out = [
        f"Applications this cycle: {applied[-1] if applied else 'not reported (run may have stopped early)'}",
        f"Exit code: {exit_code[-1] if exit_code else 'unknown'}",
        f"Stopped because: {stop[-1].strip() if stop else 'finished all searches / not reported'}",
        f"Jobs with chatbot Q&A: {len(jobs)}",
        f"Error lines in log: {len(errors)}",
    ]
    if jobs:
        out += ["", "Chatbot jobs:"] + [f"  - {j.strip()}" for j in jobs[:40]]
    if errors:
        out += ["", "Last errors:"] + [f"  {e[:220]}" for e in errors[-5:]]
    out += ["", "Last 25 log lines:"] + [f"  {l[:220]}" for l in lines[-25:]]
    return "\n".join(out)


def send(to, subject, body):
    with open(APP_PASSWORD_FILE, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    password = (data.get("profiles", data) or {}).get(SENDER, "")
    if not password:
        raise SystemExit(f"No app password for {SENDER} in {APP_PASSWORD_FILE}")
    msg = MIMEText(body, "plain", "utf-8")
    msg["From"], msg["To"], msg["Subject"] = SENDER, to, subject
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=60) as s:
        s.starttls()
        s.login(SENDER, password.replace(" ", ""))
        s.sendmail(SENDER, [to], msg.as_string())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--launcher-log", default="")
    ap.add_argument("--label", required=True)
    ap.add_argument("--to", required=True)
    a = ap.parse_args()

    if a.pid > 0:
        print(f"[{datetime.now():%H:%M:%S}] Waiting for PID {a.pid} ({a.label}) to finish...", flush=True)
        while pid_alive(a.pid):
            time.sleep(30)
        time.sleep(20)  # let the launcher write its final lines
    # --pid 0: the run has already finished (called by the scheduler); send straight away
    body = summarize(read(a.log), read(a.launcher_log) if a.launcher_log else "")
    first = body.splitlines()[0].split(": ", 1)[1]
    subject = f"{a.label} run finished {datetime.now():%d %b %H:%M} - applied: {first.split(' ')[0]}"
    send(a.to, subject, f"{a.label} finished at {datetime.now():%Y-%m-%d %H:%M}.\n\n{body}\n\nLog: {a.log}\n")
    print(f"[{datetime.now():%H:%M:%S}] Email sent to {a.to}: {subject}", flush=True)


if __name__ == "__main__":
    main()
