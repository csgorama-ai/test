"""Daily failure report for the SCHEDULED jobs only (launchd 09:00) -> ntfy (topic sandeep-macbook-claudes).
User 2026-12-11: report every failure of the last 24 hours in full; never report successes; ignore runs that were
started by hand while developing / testing scripts.

How a run is recognised as scheduled: each launchd job (~/Library/LaunchAgents/com.sandeep.*.plist, loaded) has
calendar times. A run counts as scheduled when its log header ("================ <date time> ...") is written
within START_WINDOW minutes after one of those times; any other run in the same log (manual / test) is ignored.
A scheduled time with no run at all is reported as "did not start".
LinkedIn writes its own dated log (double_prove_cycles_<date>_<time>.log): the run that starts within
LINKEDIN_WINDOW minutes after 07:00 is the scheduled one (it waits for Instagram first).
Failure lines: FAIL_RE below (errors, tracebacks, failed / skipped items, blocks, hard stops, non-zero exits).
Identical lines (numbers and times ignored) are grouped with a count.
Report file: Launchers/logs/failure_reports/failures_<date>.txt (everything); ntfy: one message per job that failed.
Usage: python3 daily_failure_report.py [--hours 24] [--dry-run]   (--dry-run: print only, no ntfy)
"""
from __future__ import annotations
import argparse
import datetime as dt
import plistlib
import re
import subprocess
import sys
from pathlib import Path

LAUNCHERS = Path("/Volumes/Seagate/Launchers")
LOGS = LAUNCHERS / "logs"
AGENTS = Path.home() / "Library" / "LaunchAgents"
ATS = Path("/Volumes/Seagate/Claudes/ATS")
LINKEDIN_LOGS = Path.home() / "Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79/logs"
START_WINDOW = 20        # minutes after the scheduled time in which the run header must appear
LINKEDIN_WINDOW = 150    # LinkedIn waits for Instagram (up to 90 min) before it starts
NTFY_MAX = 3700          # characters per ntfy message

FAIL_RE = re.compile(
    r"\bERROR\b|❌|Traceback|Exception\b|\bFAILED\b|\bFAIL=\d|--> failed|failed[:—\-]\s|\bfailed \d|"
    r"SKIPPED|--> skipped|--> stopped|hard stop reached|not enough time|BLOCKED|Instagram block|🚫|"
    r"\bexit (code )?[1-9]\d*\b|exit codes?:.*\b[1-9]\b|not found \(Seagate|session lost|could not|"
    r"not confirmed|did not open|not found for|aborted|timed? ?out\b", re.I)
NOT_FAIL_RE = re.compile(r"\bfailed[: ]+0\b|\bFAIL=0\b|0 failed|exit 0\b(?!.*[1-9])|errors?: 0\b|no errors|"
                         r"^(Python )?exit code:? 0\b|exit codes?:(?!.*\b[1-9]\b)", re.I)
# not failures: steps the script recovered from by itself, the cumulative "parked" history printed every run,
# postings that were simply closed, and repeats of a failure already listed
NOISE_RE = re.compile(r"^-?\s*note:|re-filling once|^-?\s*PARKED\b|^\S+/\S+: \dx, last at step|posting closed|"
                      r"^-?\s*\[skipped\]|^-?\s*why:|registration outcome|"
                      r"^\[\d+:\d+:\d+/\d+\.\d+:ERROR:|"            # Chrome / Brave internal console noise
                      r"\[skipped — |Skipped: |Colleges Skipped|"         # colleges skipped by rule (private, no posts ...)
                      r"^-?\s*DB totals|Skipping \d+ ", re.I)
# transient: retried / recovered by the script, page refreshes, network blips, single fields (user 2026-12-11: skip)
TRANSIENT_RE = re.compile(r"stale ?element|StaleElementReference|Retrying \(Retry|connection broken|NewConnectionError|"
                          r"Timeout \d+ms exceeded|TimeoutError|could not (fill|answer)|not confirmed|"
                          r"DeepSeek failed|NVIDIA failed|LLM error|AI (screening|classification) failed|"
                          r"invalid session id|not connected to DevTools|reconnect|HardStop\]|hard stop|"
                          r"Errors Found|stuck on '|needs_review|technical failure|HTTP Error 4(04|22)|"
                          r"no next / submit button|no confirmation after|Message button not found|"
                          r"text box not found|no chat box|\(Session info|Stacktrace|WebDriverError|RemoteError|"
                          r"^\d+\.\s.*\[(failed|skipped)\b|Messages Failed\s*:|"   # per-item lists: summary line kept
                          r"\bWARNING\b|⚠|❌ EXCLUDED|Definite Exclusion|key failed|bypass|"   # warnings / rule exclusions
                          r"Could not find any job links|site frozen|"
                          r"Skipped \(|SKIPPED JOBS SUMMARY|• skipped|• Skipped Jobs|Failed Applications \(|"   # LinkedIn tallies
                          r"JOB_DECISION|VERBAL AUDIO|FAILED APPLICATION ATTEMPTS|→\s+(Click|Form) failed|"
                          r"form root disappeared|"
                          r"GPU Helper|RemoteAgent|JavaScript error|sysctlbyname|Connection Invalid|"   # browser console
                          r"COMPANY-SITE ONLY|EXTERNAL: 3rd-party|NO APPLY BUTTON|Skipped / Filtered|Duplicates Blocked|"
                          r"Status: failed-easy|Cycle \d+ cumulative", re.I)
LEGEND_RE = re.compile(r"\((0 ok|0 =)[^)]*\)")                          # exit-code legends like "(0 ok, 1 error, ...)"
# 2026-12-15 user: two consolidated messages. MAJOR = the whole process / run failed (did not start, crashed, could not
# launch, browser died so every later item failed, blocked by the site, non-zero exit, a portal with 0 applied and only
# failures). MINOR = everything else: a single item failed (one job application, one college, one field).
MAJOR_RE = re.compile(
    r"did not start|\bFatal\b|could not launch|not found \(Seagate|^SKIPPED:|still running after|"
    r"\bexit (code:? )?[1-9]\d*\b|exit codes?:.*\b[1-9]\b|"
    r"browser has been closed|context or browser|session lost|invalid session|"
    r"\bBLOCKED\b|Instagram block|STOP: blocked|🚫|\b0 applied\b.*\bfailed [1-9]", re.I)
# rule-based skips the scripts decide on purpose (not a failure): "skipped  location_or_permit_restricted | job"
RULE_SKIP_RE = re.compile(r"\bskipped\s+[a-z_]+\s+\||skipped older: \d|skipped Naukri job\(s\) .* to check|"
                          r"^Exiting due to channel error|"
                          # 2026-12-17: jobs a script skips ON PURPOSE (Naukri rules / AI said unsuitable) are not failures
                          r"SKIPPED \[Page \d+|Company Apply Limit Reached|AI Decision \((UN)?SUITABLE\)|"
                          # Firefox's own console noise, not the job
                          r"console\.error: RSLoader|Remote Settings|nimbus-desktop-experiments|"
                          # an off day of an alternate-day job / a schedule's start date (user 2026-12-17)
                          r"not run: today is \w+'s day|not run: this schedule starts|not run: schedule starts", re.I)
HEADER_RE = re.compile(r"^=+ (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (.*)$")
# 2026-12-15 user: plain names (no short forms like IG / ATS / RCS) and the account used, instead of launchd labels.
FRIENDLY = {
    "naukri.external.daily0015": "Naukri jobs on company sites (00:15)",
    "ats.guest.pull.daily0100": "Company career sites job pull: Teamtailor, Zoho, Manatal, Phenom (01:00)",
    "ats.adp.pull.daily0200": "ADP job pull (02:00)",
    "ats.breezy.pull.daily0300": "Breezy job pull (03:00)",
    "ats.pull.daily0430": "Workday job pull (04:30)",
    "instagram.college.daily0520": "Instagram college comments, @jain35 + @internsafar2026 (05:20)",
    "instagram.college.daily2230": "Instagram college comments, evening, @jain35 + @internsafar2026 (22:30)",
    "twitter.internsafar.daily0600": "Twitter/X InternSafar campaign (06:00)",
    "twitter.internsafar.daily1230": "Twitter/X InternSafar campaign (12:30)",
    "twitter.msedcl.daily2215": "Twitter/X MSEDCL complaint, @AppKiAawaz (22:15)",
    "rcs.cleanup.daily0630": "RCS text-message cleanup (06:30)",
    "rcs.bizathon.4xdaily": "RCS text messages to colleges, Bizathon, phone 7249072620 (08:00 / 13:00 / 18:00)",
    "rcs.gptguru.phone2.3xdaily": "RCS GPT GURU image to colleges, phone 8275472153 (08:15 / 13:15 / 18:15)",
    "linkedin.easyapply.daily0700": "LinkedIn Easy Apply, Sandeep (07:00)",
    "email.actions.twicedaily": "Email check + questions for Sandeep (08:00 / 20:30)",
    "naukri.jain35.daily0830": "Naukri apply, Sandeep - jain35 (08:30)",
    "naukri.gomathy.daily1030": "Naukri apply, Gomathy (15:30, alternate days)",
    "naukri.milind.daily1530": "Naukri apply, Milind (15:30, alternate days)",
    "jobportals.daily1230": "Job portals: NaukriGulf, Bayt, Hiredly (12:30)",
    "ats.workday.daily1330": "Workday job applications (13:30)",
    "ats.adp.apply.daily1735": "ADP follow-up + applications (17:35)",
    "ats.breezy.apply.daily1800": "Breezy job applications (18:00)",
    "ats.guest.apply.daily1945": "Company career sites applications: Phenom, Teamtailor, Manatal, Zoho (19:45)",
    "responses.emailreply.daily2105": "Email reply needed check (21:05)",
    "inbox.hiring.daily1630": "LinkedIn Inbox Hiring Emailer (21:15)",
    "telegram.cleanup.daily2200": "Telegram joined-chat cleanup (22:00)",
    "whatsapp.alerts.hourly": "WhatsApp new-message check (every 2 hours)",
    "responses.every2h": "Job-application responses (every 2 hours)",
}


def schedules() -> list[dict]:
    """Loaded launchd jobs with calendar times -> [{label, times: [(hour|None, minute)], log, title}]"""
    loaded = subprocess.run(["launchctl", "list"], capture_output=True, text=True).stdout
    out = []
    for p in sorted(AGENTS.glob("com.sandeep.*.plist")):
        try:
            d = plistlib.loads(p.read_bytes())
        except Exception:
            continue
        label = d.get("Label", p.stem)
        if not re.search(rf"\s{re.escape(label)}$", loaded, re.M):
            continue                                   # unloaded = not scheduled
        sci = d.get("StartCalendarInterval")
        if not sci:
            continue                                   # keep-awake etc.
        times = [(x.get("Hour"), x.get("Minute", 0)) for x in (sci if isinstance(sci, list) else [sci])]
        args = d.get("ProgramArguments", [])
        command = next((a for a in args if a.endswith((".command", ".sh", ".py"))), "")
        log, title = None, label.replace("com.sandeep.", "")
        title = FRIENDLY.get(title, title)
        try:
            txt = Path(command).read_text(encoding="utf-8", errors="ignore")
            if "run_double_prove_cycles" in txt:
                log = "LINKEDIN"
            sh = re.search(r"/Volumes/Seagate/Launchers/([A-Za-z_]+\.sh)", txt)
            if sh and log is None:
                stxt = (LAUNCHERS / sh.group(1)).read_text(encoding="utf-8", errors="ignore")
                lg = re.search(r'exec >> "\$LOG_DIR/([^"]+\.log)"', stxt) or re.search(r'LOG_FILE="[^"]*/([^"/]+\.log)"', stxt)
                if lg:
                    name = lg.group(1)
                    if "$" in name:   # e.g. scheduled_${WHO}.log: WHO = first argument after the .sh in the .command
                        arg = re.search(re.escape(sh.group(1)) + r"\s+([\w.-]+)", txt)
                        name = re.sub(r"\$\{?\w+\}?", arg.group(1) if arg else "", name)
                    log = LOGS / name
                elif "scheduled_naukri" in sh.group(1):
                    who = re.search(r"scheduled_naukri\.sh\s+(\w+)", txt)
                    log = LOGS / f"scheduled_{who.group(1) if who else 'sandeep'}.log"
            if log is None and "whatsapp" in command:
                log = LOGS / "scheduled_whatsapp_alerts.log"
        except Exception:
            pass
        # 2026-12-17: a schedule created / changed after a run time is not "did not start" for that time
        out.append({"label": label, "times": times, "log": log, "title": title, "since": p.stat().st_mtime})
    return out


def expected_runs(times, start: dt.datetime, end: dt.datetime) -> list[dt.datetime]:
    out, day = [], start.replace(hour=0, minute=0, second=0, microsecond=0)
    while day <= end:
        for h, m in times:
            hours = range(24) if h is None else [h]
            for hh in hours:
                t = day.replace(hour=hh, minute=m)
                if start <= t <= end:
                    out.append(t)
        day += dt.timedelta(days=1)
    return sorted(out)


def sections(log: Path) -> list[tuple[dt.datetime, str, list[str]]]:
    """[(start time, header text, lines)] for every run in a scheduled_*.log"""
    secs, cur = [], None
    try:
        lines = log.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return []
    for line in lines:
        m = HEADER_RE.match(line)
        if m:
            cur = (dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"), m.group(2), [])
            secs.append(cur)
        elif cur:
            cur[2].append(line)
    return secs


def redact(s: str) -> str:
    """2026-12-16 user: no recipients in the report - drop @handles, college / contact names and job titles, so one
    cause shows once with a count ("Failed to send: <error> (x35)")."""
    s = re.sub(r"(?i)\b(failed to send|sending sms|sending|send) to\s+[^:]{1,160}?:", r"\1:", s)
    s = re.sub(r"(?i)\[(skip|error)\]\s+[^:]{1,160}?:", r"[\1]:", s)
    s = re.sub(r"(\s*(\+\s*)?(CM\s+)?@[A-Za-z0-9_.]+)+", "", s)        # @handles (X, Instagram)
    s = re.sub(r"(?i)\bfor '[^']{0,240}'", "for a job", s)                # LinkedIn job titles
    s = re.sub(r"(?i)\b(on|for|to) (?=:)", "", s)
    s = re.sub(r"\s{2,}", " ", s).replace(" :", ":").strip()
    return s


def failure_lines(lines: list[str]) -> list[tuple[str, int]]:
    """Grouped failure lines: [(example line, count)] in first-seen order."""
    groups: dict[str, list] = {}
    for line in lines:
        s = redact(line.strip())
        if not s:
            continue
        t = LEGEND_RE.sub("", s)
        if not FAIL_RE.search(t) or NOT_FAIL_RE.search(t) or NOISE_RE.search(t) or TRANSIENT_RE.search(t) \
                or RULE_SKIP_RE.search(t):
            continue
        if re.match(r"^\d+\s+\S+\s+0x[0-9a-f]+", s) or s.startswith(("File \"", "^^^", "~~~")):
            continue                                   # stack frames: the Traceback / error line is enough
        core = re.sub(r"^.*?(\[(INFO|WARNING|ERROR)\] [\w.]+:|- (INFO|WARNING|ERROR) -)\s*", "", s)   # same line, 2 log formats
        core = re.sub(r"(?i)(failed to send to|failed for)\s[^:]*:", r"\1 X:", core)   # same error, other item
        key = re.sub(r"\d+", "#", re.sub(r"^[\d\-:\s\[\]+.,]*", "", core))[:160]
        if key not in groups:
            groups[key] = [s[:300], 0]
        groups[key][1] += 1
    return [(v[0], v[1]) for v in groups.values()]


def linkedin_runs(start, end) -> list[tuple[dt.datetime, list[str]]]:
    out = []
    for f in sorted(LINKEDIN_LOGS.glob("double_prove_cycles_*.log")):
        m = re.search(r"(\d{8}_\d{6})", f.name)
        if not m:
            continue
        t = dt.datetime.strptime(m.group(1), "%Y%m%d_%H%M%S")
        if start <= t <= end:
            out.append((t, f.read_text(encoding="utf-8", errors="ignore").splitlines()))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    now = dt.datetime.now()
    start = now - dt.timedelta(hours=a.hours)
    reports = []                                       # (title, "major" | "minor", text)

    def add(title, t_label, fl, last=""):
        """Split one run's failure lines into a major and a minor report."""
        for kind in ("major", "minor"):
            part = [(x, n) for x, n in fl if bool(MAJOR_RE.search(LEGEND_RE.sub("", x))) == (kind == "major")]
            if not part:
                continue
            txt = f"{t_label}:\n" + "\n".join(f"- {x}" + (f"  (x{n})" if n > 1 else "") for x, n in part)
            if kind == "major" and last and last[:200] not in txt:
                txt += f"\nLast line: {last[:200]}"
            reports.append((title, kind, txt))

    for job in schedules():
        exp = [x for x in expected_runs(job["times"], start, now - dt.timedelta(minutes=START_WINDOW))
               if x.timestamp() >= job.get("since", 0)]
        if not exp or job["log"] is None:
            continue
        if job["log"] == "LINKEDIN":
            runs = linkedin_runs(start, now)
            for t in exp:
                match = [r for r in runs if t <= r[0] <= t + dt.timedelta(minutes=LINKEDIN_WINDOW)]
                if not match:
                    reports.append((job["title"], "major", f"{t:%d %b %H:%M} scheduled run did not start (no log)."))
                    continue
                fl = failure_lines(match[0][1])
                if fl:
                    add(job["title"], f"{t:%d %b %H:%M} run (started {match[0][0]:%H:%M})", fl)
            continue
        secs = sections(job["log"])
        for t in exp:
            match = [s for s in secs if t - dt.timedelta(minutes=2) <= s[0] <= t + dt.timedelta(minutes=START_WINDOW)]
            if not match:
                reports.append((job["title"], "major", f"{t:%d %b %H:%M} scheduled run did not start "
                                f"(nothing in {job['log'].name} - Mac asleep, Seagate not connected, or schedule off)."))
                continue
            s_time, head, lines = match[0]
            fl = failure_lines(lines)
            if fl:
                last = next((l.strip() for l in reversed(lines) if l.strip()), "")
                add(job["title"], f"{t:%d %b %H:%M} run - {head[:80]}", fl, last)
    out_dir = LOGS / "failure_reports"
    out_dir.mkdir(exist_ok=True)
    rp = out_dir / f"failures_{now:%Y%m%d_%H%M}.txt"
    head = f"Scheduled-job failures, last {a.hours:g} h ({start:%d %b %H:%M} - {now:%d %b %H:%M})"
    names = {"major": "MAJOR failures (whole run failed)", "minor": "Minor failures (single items)"}
    body = "\n\n".join(f"## {names[k]}\n\n" + ("\n\n".join(f"### {t}\n{txt}" for t, kk, txt in reports if kk == k)
                                                or "none") for k in ("major", "minor"))
    rp.write_text(head + "\n\n" + body + "\n", encoding="utf-8")
    print(head + "\n\n" + body + f"\n\nReport: {rp}")
    sys.path.insert(0, str(ATS))
    if a.dry_run:
        class C:                                       # dry run: print the Telegram text instead of sending it
            @staticmethod
            def notify(title, text, **k):
                print(f"\n--- TELEGRAM: {title}\n{text}")
    else:
        from shared import common as C
    # user 2026-12-15: TWO consolidated Telegrams a day - one for major, one for minor failures (each only when it has
    # something); one "none" message when there is nothing at all. Transient failures are left out above.
    if not reports:
        C.notify("Failures (24 h): none", f"{head}: no serious failures in scheduled jobs.", tags="white_check_mark")
        return 0
    # 2026-12-17 user: "still getting a very detailed note" -> Telegram = ONE STATUS LINE PER JOB, no log lines;
    # every detail stays in the report file.
    def explain(job, texts):
        """2026-12-17 user: for a whole-run failure, explain WHAT happened in plain full sentences (no abbreviations):
        which run, what went wrong, what it affected, and whether Sandeep has to do anything."""
        out = []
        for txt in texts:
            when = (re.match(r"(\d{1,2} \w{3} \d\d:\d\d)", txt) or [None, "a scheduled time"])[1]
            low = txt.lower()
            result = re.search(r"(sent this run \d+[^\n]*|posted \d+/\d+[^\n|]*|applied this run: \d+[^\n]*|"
                               r"\d+ applied in \d+ min[^\n]*)", txt)
            result = f" Result of the run: {result.group(1).strip()}." if result else ""
            if "did not start" in low:
                out.append(f"The run planned for {when} did not start at all: nothing was written to its log. This "
                           f"usually means the Mac was asleep or switched off, or the Seagate disk was not connected at "
                           f"that time. What to do: nothing if the Mac was off on purpose; otherwise make sure it stays "
                           f"awake on the charger.")
            elif "stopped by the agent" in low or "stuck since" in low:
                out.append(f"The run of {when} started but got stuck soon after the start and sent nothing, so it was "
                           f"stopped by hand.{result} Nothing was lost: whatever it did not do is done in the next run. "
                           f"What to do: nothing.")
            elif re.search(r"hard stop", low):
                out.append(f"The run of {when} reached its time limit and was stopped before it finished.{result} The "
                           f"rest is done in the next run. What to do: nothing.")
            elif re.search(r"blocked|\b429\b", low):
                site = (re.search(r"blocked by ([\w.-]+)", txt) or [None, "the website"])[1]
                out.append(f"The run of {when} was blocked by {site} (too many requests). The script stopped using that "
                           f"site for at least 45 minutes, as the rules require.{result} What to do: nothing; it tries "
                           f"again in the next run. If this repeats every day, the pace for that site should be lowered.")
            elif re.search(r"could not launch|could not connect|browser has been closed|context or browser", low):
                out.append(f"The run of {when} lost its browser: the browser window closed, crashed or did not open, so "
                           f"the job could not continue.{result} What to do: nothing for now; it tries again in the next "
                           f"run. If it happens again, the browser profile will be checked.")
            elif re.search(r"0 applied\b.*\bfailed [1-9]|posted 0/|\b0 sent\b", low):
                out.append(f"The run of {when} worked but nothing went through: every attempt failed.{result} This "
                           f"usually means the website changed or the login expired. It will be looked into.")
            elif re.search(r"\bexit (code:? )?143\b", low):
                out.append(f"The run of {when} was stopped from outside before it finished (for example by a time limit "
                           f"or by hand).{result} What to do: nothing; it continues in the next run.")
            else:
                err = next((l[2:].strip() for l in txt.splitlines() if l.startswith("- ")), "")
                out.append(f"The run of {when} ended with an error: {err}.{result} It will be looked into.")
        return f"{job}\n" + "\n".join(out)

    def short(kind, texts):
        n = sum(len(re.findall(r"^- ", x, re.M)) for x in texts)
        return f"{n} item(s) failed; the run itself finished."

    for kind, title, tag in (("major", "Jobs that failed (last 24 h)", "rotating_light"),
                             ("minor", "Single items that failed (last 24 h)", "warning")):
        by_job: dict[str, list[str]] = {}
        for t_, kk, txt in reports:
            if kk == kind:
                by_job.setdefault(t_, []).append(txt)
        if not by_job:
            continue
        if kind == "major":
            text = "\n\n".join(explain(j, v) for j, v in by_job.items())
        else:
            text = "\n".join(f"- {j}: {short(kind, v)}" for j, v in by_job.items())
        C.notify(f"{title}: {len(by_job)} job(s)", text, tags=tag)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
