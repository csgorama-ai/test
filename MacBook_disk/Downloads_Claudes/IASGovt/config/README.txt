Configuration files for the IASGovt project.

scrape_config.json
  Scraper batch size, API delay, database path.
  Copy from scrape_config.example.json

pipeline_config.json
  Email send limits: emails_per_run, daily_send_limit, email_send_delay.
  Copy from pipeline_config.example.json

mail_config.json
  Brevo API key, sender, SMTP, template paths.
  Copy from mail_config.example.json (or from Scrape_aishe/mail_config.json).
  Not committed to git.
