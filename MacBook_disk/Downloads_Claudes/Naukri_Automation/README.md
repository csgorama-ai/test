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
2. To run test scripts, double-click `launchers\Run_Tests.bat`.
