Daily send/validate limits for send_college_emails.py.

  emails_per_run       Max emails to send per run (sends fewer if backlog is smaller)
  validation_per_run   Max new emails to validate via Apify per run
  email_send_delay     Seconds between successful sends (default 10)
  daily_send_limit     Max sends per calendar day (0 = no limit)
  daily_limit_timezone local or IANA zone name
  validation_batch_size  Apify batch size (internal, default 200)
  validation_batch_sleep_seconds  Pause between Apify batches (default 75, was 60+15)
  validation_bulk_per_cycle   Emails per cycle in validate_all_emails.py (default 1000)
  validation_bulk_max_total   Session cap, 0 = unlimited (default 0)
  validation_bulk_sleep_seconds  Pause between cycles (default 5)

Bulk validation before plan expires:
  python validate_all_emails.py --status
  python validate_all_emails.py --loop
  scripts\run_validate_all.bat
  Each Apify batch (validation_batch_size, default 200) is committed to the DB
  before the next batch starts — safe to stop after "Batch N/M stored".

Referenced from mail_config.json as pipeline_config_file.
