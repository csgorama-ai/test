# VITInternships: emails to VIT students about the PlacementHub internship (Aug 2026)

Three one-off Brevo email batches to a list of 100 VIT students for the PlacementHub Internship + PPO programme
(2027 batch). Each step has its own Python sender, a Windows `.bat` launcher and a dry-run `.bat`.

Status: **done / archived** (Windows-era project, last data written 31 Aug 2026; not scheduled, no Mac launcher).
All three batches reached the 100 students (100 rows in each delivery table).

| Path | What |
|---|---|
| `01_Selection_Form_Outreach/send_vit_internship_emails.py` | step 1: invitation with the student registration / selection form (`01_Send_..._Brevo.bat`, `02_Dry_Run_....bat`) |
| `02_SaaS_Testing_Notice/send_vit_saas_notice_emails.py` | step 2: notice about the SaaS testing work (`03_Send_...`, `04_Dry_Run_...`) |
| `03_Internship_Info_Notice/send_vit_info_notice_emails.py` | step 3: internship information notice (`05_Send_...`, `06_Dry_Run_...`) |
| `Students/Students1.xlsx` | the 100 students (input) |
| `Students/vit_students_outreach.db` | SQLite: `students` (100), `email_deliveries`, `saas_notice_deliveries`, `info_notice_deliveries` (100 each) - who got which mail |
| `PlacementHub_Internship_Program_Jan-May_2027.docx` | the programme document |
| `PlacementHub_Internship_+_PPO_for_2027_batch_Student_Registration.xlsx` | the registration sheet |

Sending: Brevo transactional API (`sib_api_v3_sdk`); the sender account / API key come from a Brevo `mail_config.json`
(key not shown here). Each script records every delivery, so a rerun skips students already mailed.

How to run (Windows): double-click the step's dry-run `.bat` first, then the send `.bat`. On the Mac the scripts would
need the Brevo config path and Python packages checked first (not tested on the Mac).
