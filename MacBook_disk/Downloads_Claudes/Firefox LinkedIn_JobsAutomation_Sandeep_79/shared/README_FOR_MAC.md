# shared/ — copied into this project for Mac transfer

These were previously outside this folder. Scripts still have old E:\Claudes\... paths;
retarget them on Mac to these local copies.

## Contents

- LinkedIn_JobsAutomation/
  - src/Zlinkedin_jobs_apply.py (+ __init__.py)
  - suite_scripts/src/  (Zlinkedin_*.py, nvidia_llm.py)
  - config/  (common_keywords.json, exclusion_keywords.json, category_limits.json, and other JSONs)
  - data/linkedin_jobs.db, data/job_faq.db
  - CV/ and src/CV/  (resume PDF + profile text)
- CRM/Configs/common_exclusions.db
- Job_Application_FAQs/Profile Sandeep Sep26.docx
- ntfy_notifier.py
- keysai/  (API key JSONs — gitignored; include when zipping for Mac)
- nvidia_keys/  (NVIDIA NIM key JSONs — gitignored; include when zipping for Mac)

Also zip firefox_user_data/ if you want the existing LinkedIn login session
(that folder is gitignored).
