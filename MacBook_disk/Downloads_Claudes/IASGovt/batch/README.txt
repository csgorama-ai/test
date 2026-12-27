Batch launchers — 3 main operations

Menu (start here)
  00_launch_india_govt_project_menu.bat
    Pick 1, 2, or 3 from an interactive menu

1 — Scrape
  scrape_india_govt_ministry_officer_contacts.bat
    Run one scrape batch (resumes from last checkpoint)
  scrape_india_govt_ministry_officer_contacts.bat loop
  scrape_india_govt_ministry_officer_contacts.bat status
  scrape_india_govt_ministry_officer_contacts.bat reset
  scrape_india_govt_ministry_officer_contacts.bat export

2 — Email send (Brevo)
  send_govt_officer_outreach_emails_brevo.bat
    Send next batch from officer queue
  send_govt_officer_outreach_emails_brevo.bat list
  send_govt_officer_outreach_emails_brevo.bat dry
  send_govt_officer_outreach_emails_brevo.bat loop
  send_govt_officer_outreach_emails_brevo.bat test your@email.com
  send_govt_officer_outreach_emails_brevo.bat audit

3 — Test send (single email to Sandeep)
  send_test_outreach_email_to_sandeepjain200019.bat

Examples (from project root):

  batch\scrape_india_govt_ministry_officer_contacts.bat status
  batch\send_govt_officer_outreach_emails_brevo.bat list
  batch\send_test_outreach_email_to_sandeepjain200019.bat
