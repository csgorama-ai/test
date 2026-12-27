# InternComm: PlacementHub internship-candidate status emails (Brevo), batch sender
`send_emails.py` reads the candidates CSV (`Internship - PlacementHub - EdTech SaaS.csv`, ~436 rows) and emails each one
"Update on your Internship Application - PlacementHub" through the Brevo transactional API (SMTP fallback). Sent
addresses are tracked in SQLite so nobody is mailed twice; a daily limit applies (the `.bat` says 200 a day).
The last logged run (2026-07-11) skipped 434 already sent and failed 1; `intern_emails.db` holds 431 rows in
`sent_emails`. Last edit of the script 2026-09-02.
Status: **by hand, finished / parked**. Nothing in launchd, `Launchers` or `helper_scripts` references it. The central
README lists it with `VITInternships` as "InternSafari / PlacementHub internship mailings and student registration".
| File | What |
|---|---|
| `send_emails.py` | The sender (`--dry-run`, `--test-email ... --test-name ...`); default paths point to this folder on the Mac |
| `Internship - PlacementHub - EdTech SaaS.csv` (+ `.csv (1).zip`) | Candidate list (name, email, mobile, timestamp) |
| `intern_emails.db` | SQLite `sent_emails` (email, status, sent_at, message_id, error_message) |
| `email_sender.log` | Run log (337 KB) |
| `mail_config.json` | Keys `brevo` and `smtp`: SECRET, values not shown here |
| `run_production.bat`, `dry_run.bat`, `test_send.bat` | Windows launchers: real send, dry run, one test email |
| `Cleanup_Cache_Temp.command` | Double-click: deletes caches / temp files in this folder only |
How to run (Mac): `python3 send_emails.py --dry-run` first, then `python3 send_emails.py`. Windows: double-click
`dry_run.bat` / `run_production.bat`. Not run while writing this README. Unclear: whether a new batch is planned; the
email body is inside the script, so check it before any new send.
