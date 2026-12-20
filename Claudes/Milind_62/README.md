# Naukri Automation — Milind (Firefox)

Cloned from the Gomathy / Amatullah Naukri pattern. Uses a dedicated **Firefox / Marionette** profile with Milind-specific credentials, keywords, CV, and blacklist.

## Run

1. Confirm `config/naukri_config.json` (credentials + CTC fields).
2. Double-click `launchers\Naukri_AutoApplyJobs_Firefox_Milind_62.bat`
   — or root shortcut `E:\Claudes\Run_Milind_Naukri_63.bat`.
3. First run: log in to Naukri in the Firefox window that opens (session stays in `firefox_profile`).

## Notifications

- **ntfy** — start / done / error via `E:\Claudes\ntfy_notifier.py`
- **Email report** — end-of-cycle summary from `report_email` in `config/naukri_config.json`

## Keywords (from Inclusion Exclusion Search Words Document)

| Type | Values |
|------|--------|
| Search / designations | `HR Director`, `AVP HR`, `VP HR`, `Head HR`, `Head People and Culture`, … |
| Inclusion | Strategic HR, Talent Management, Workforce Planning, OD, Culture Building, … |
| Exclusion roles | Software Engineer, Sales Executive, Intern, Trainee, … |
| Blacklisted co. | Innoplexus, Partex, Construction |
| Preferred loc. | Pune, Mumbai, Hyderabad, Bengaluru, Chennai, Ahmedabad |
| Not preferred | Delhi, Gurgaon/NCR, North, Kolkata, West Bengal |

Keyword files: `config/search_keywords.json`, `config/exclusion_keywords.json` (also mirrored under `automation_settings` in the config).

## Credentials (from doc)

- Naukri display: Milind B
- Login email (config): `milindprofession@gmail.com`
- Password: in `config/naukri_config.json`
- Mobile: `+91 9881717454`
- LinkedIn: https://www.linkedin.com/in/milind-bhore-86612611

## CV

- Text extract used by AI: `CV/Milind_CV.txt`
- Source Word doc kept in project root: `HR Lead CV Milind (1).docx`

## Notes

- Does **not** reuse Sandeep’s LinkedIn/Naukri keyword lists or Chrome profile.
- `config/naukri_config.json` is gitignored — keep secrets only there; `naukri_config.example.json` is the safe template.
- Edit `profile.current_ctc` / `expected_ctc` before relying on salary answers.
