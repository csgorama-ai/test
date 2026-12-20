# Naukri Job Application Automation

Automated job application bot for Naukri.com utilizing Chrome Remote Debugging and Selenium.

## Folder Structure

```
Naukri_Automation/
├── launchers/                  # Launcher scripts
│   ├── Run_Naukri.bat          # Main batch launcher for job application automation
│   └── Run_Tests.bat           # Helper batch launcher for running test scripts
├── src/                        # Core application source code
│   ├── naukri_apply_jobs.py    # Primary application automation script
│   ├── naukri_ai_gatekeeper.py # Job suitability gatekeeper + AI form/chatbot answers
│   └── naukri_db.py            # SQLite database helper module
├── tests/                      # Suite of UI and interaction test scripts
├── config/                     # Configuration files & templates
│   └── naukri_config.example.json
├── data/                       # Local SQLite database (naukri_jobs.db)
├── artifacts/                  # Screenshots and text dumps from runs
│   ├── screenshots/
│   └── dumps/
├── logs_and_reports/           # Auto-generated execution logs
└── README.md                   # Project documentation
```

## How to Run

1. Open the `launchers` folder and double-click `Run_Naukri.bat` (or execute `launchers\Run_Naukri.bat` from command line).
   - After a successful run the console window closes automatically after 10 seconds (press any key to close it sooner).
   - If the Python script exits with an error, the window stays open (`pause`) so the traceback can be read.
2. To run test scripts, double-click `launchers\Run_Tests.bat`.

## Job Filtering (Gatekeeper)

Every job title is checked by `is_job_suitable()` in `src/naukri_ai_gatekeeper.py`, both on the search results card and again on the job page (with the company name):

1. **Company checks**: excluded companies and the per-company apply limit (from `E:\Claudes\CRM\Configs\common_exclusions.db`).
2. **Definite Exclusion**: keyword match rejects instantly. Keywords come from `LinkedIn_JobsAutomation\config\exclusion_keywords.json` plus the built-in defaults (includes manufacturing terms such as `manufacturing`, `plant head`, `forging`, `machining`, `casting`, `factory`).
3. **Definite Inclusion**: keyword match approves instantly, without AI. The list is `included_keywords` in `LinkedIn_JobsAutomation\config\common_keywords.json`, shared with LinkedIn and Foundit (the hardcoded list in `_get_gatekeeper_keywords()` is only a fallback). Keep this list to domain-specific titles (e.g. `delivery director`, `program director`). Generic C-level titles such as `chief operating officer` / `coo` are intentionally NOT here, because they are domain-agnostic and must go through the AI check.
4. **AI check**: everything else is evaluated against the CV by DeepSeek (`deepseek-chat`) first. NVIDIA NIM is used only when DeepSeek is not configured or that call fails.

The job-page company name is read from the job header (`jd-header-comp-name`), falling back to the generic company selector. It is used for company exclusions, apply limits and in-run title+company de-duplication.
