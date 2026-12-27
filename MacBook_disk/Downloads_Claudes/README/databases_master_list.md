# Claudes — Master Database List

_Generated: 2026-09-20T23:21:37_  
_Root: `/Users/sandeepjain/Downloads/Claudes`_

This folder documents SQLite databases under Claudes. Companion machine-readable file: [`databases_master_list.json`](databases_master_list.json).

## Campaign products

| Product | Purpose | elasticmail folders |
|---|---|---|
| **GCC** | India GCC / delivery capability to employers | `employers_sponsors`, `employers_international` |
| **InternSafari** | Hire-interns + college outreach (`internsafar.com`) | `India/`, `Pakistan/`, `Bangladesh/`, `Indonesia/`, `Sri_Lanka/` |

## Quick status — have we emailed this source yet?

### GCC

| Source | Wired? | Evidence of sends |
|---|---|---|
| US H1B | yes | **26469** sent in source `email_sent` |
| UK Sponsors | yes | **29978** sent in source `email_sent` |
| International GovData (auto) | yes | **5496** sent in `international_sent.db` |

International sends by country (from tracking DB):

| Country | Sent |
|---|---:|
| Netherlands | 3034 |
| Norway | 2167 |
| Sweden | 108 |
| Germany | 59 |
| Switzerland | 31 |
| Spain | 30 |
| Poland | 18 |
| Canada | 13 |
| Singapore | 11 |
| Austria | 6 |
| Ireland | 5 |
| Finland | 5 |
| Romania | 2 |
| Italy | 2 |
| France | 2 |
| Czechia | 1 |
| Belgium | 1 |
| Australia | 1 |

GovData countries with **0 rows in local `email_sent`** may still appear above if tracked only in `international_sent.db`. Tiny seed DBs (often &lt;100 orgs) are populated but may have few/no emails yet.

### InternSafari

| Campaign | Wired sources | Tracking sends |
|---|---|---|
| India Hire Interns | Naukri + Companies + Nasscom | **21041** (`hire_interns_sent.db`) |
| ↳ India (Companies) | | 15463 |
| ↳ India (Naukri) | | 3842 |
| ↳ India (Startups) | | 1736 |
| India Colleges | faculty_emails.db | **5068** sent (+ invalids in same table) |
| Pakistan Hire Interns | companies + startups PK | **0** |
| Bangladesh Hire Interns | companies + startups BD | **0** |
| Indonesia Hire Interns | companies ID | **0** |
| Pakistan / BD / ID / SL Colleges | wired | **0** in source `email_sent` (not run yet) |
| Sri Lanka Employers | **no company DB** | N/A — see `elasticmail/Sri_Lanka/employers/PURPOSE.txt` |
| Nepal Colleges | DB exists, **no elasticmail folder** | 0 (`email_sent` flag all 0) |
| India Wellfound | **not wired** | — |
| Gulf companies | **not wired** | — |

### Never emailed yet (clearest next targets)

**InternSafari — wired, 0 sends:** Pakistan / Bangladesh / Indonesia hire-interns; PK / BD / ID / Sri Lanka colleges.

**InternSafari — not wired (or no DB):** Wellfound (`wellfound.db`), Gulf (`companies_gulf.db`), Nepal colleges, Sri Lanka employers (no company DB yet).

**GCC — wired but nothing to send:** New Zealand & Portugal GovData (0 `company_emails`; need enrichment first). Most other intl countries already have light/partial sends in `international_sent.db`.

**Not GCC/InternSafari** (old other tools): StaffingUSA, LinkedIn CVL send DBs, IASGovt contacts.

---

## 1. CRM company databases

| Path | Size | Companies | Emails | Campaign |
|---|---:|---:|---:|---|
| `CRM/Companies/India/companies_india.db`  
India Naukri-style list | 2.3 MB | 7813 | 12344 | InternSafari:India Hire Interns |
| `CRM/databases/companies/india/companies_india.db`  
India Google/Wiki deep scrape | 7.5 MB | 28988 | 46042 | InternSafari:India Hire Interns |
| `CRM/databases/companies/india/nasscom_companies.db`  
India Nasscom | 5.9 MB | 3337 | 2744 | InternSafari:India Hire Interns |
| `CRM/databases/companies/india/wellfound.db`  
India Wellfound | 24.0 KB | 60 | 20 | **(not wired)** |
| `CRM/Companies/Gulf/companies_gulf.db`  
Gulf (NaukriGulf) | 644.0 KB | 1836 | 2715 | **(not wired)** |
| `CRM/databases/companies/pakistan/companies_pakistan.db`  
Pakistan companies | 4.2 MB | 12965 | 22783 | InternSafari:Pakistan Hire Interns |
| `CRM/databases/companies/pakistan/startups_pakistan.db`  
Pakistan startups | 16.0 KB | 7 | — | InternSafari:Pakistan Hire Interns |
| `CRM/databases/companies/bangladesh/companies_bangladesh.db`  
Bangladesh companies | 4.4 MB | 14043 | 22160 | InternSafari:Bangladesh Hire Interns |
| `CRM/databases/companies/bangladesh/startups_bangladesh.db`  
Bangladesh startups | 16.0 KB | 6 | — | InternSafari:Bangladesh Hire Interns |
| `CRM/databases/companies/indonesia/companies_indonesia.db`  
Indonesia companies | 2.9 MB | 11557 | 15781 | InternSafari:Indonesia Hire Interns |
| `CRM/Companies/Indonesia/companies_indonesia.db`  
Indonesia companies (copy) | 5.6 MB | 19362 | 27918 | InternSafari:Indonesia Hire Interns |

## 2. CRM college databases

| Path | Size | Rows | Campaign | Local sent |
|---|---:|---:|---|---:|
| `CRM/databases/colleges/india/faculty_emails.db` | 129.0 MB | 93319 | India Colleges (faculty) | 5068 |
| `CRM/databases/colleges/india/colleges_instagram.db` | 46.1 MB | 31156 | **(not wired)** | — |
| `CRM/databases/colleges/pakistan/colleges_pakistan.db` | 1.3 MB | 3787 | Pakistan Colleges | 0 |
| `CRM/databases/colleges/bangladesh/colleges_bangladesh.db` | 616.0 KB | 1734 | Bangladesh Colleges | 0 |
| `CRM/databases/colleges/indonesia/colleges_indonesia.db` | 1.3 MB | 3252 | Indonesia Colleges | 0 |
| `CRM/databases/colleges/nepal/colleges_nepal.db` | 20.0 KB | 14 | **(not wired)** | — |
| `CRM/databases/colleges/sri_lanka/colleges_srilanka.db` | 24.0 KB | 13 | Sri Lanka Colleges | 0 |

## 3. GovData sponsor / employer databases (Jobs/)

Used by **GCC**. US + UK have dedicated senders; others are auto-included in **International** unless regional.

| Path | Orgs (approx) | company_emails | Local email_sent | Intl campaign |
|---|---:|---:|---:|---|
| `Jobs/GovData_Australia_Sponsors/data/australia_sponsored_employers.db` | 40 | 4 | 0 | included |
| `Jobs/GovData_Austria_Sponsors/data/austria_sponsored_employers.db` | 30 | 18 | 0 | included |
| `Jobs/GovData_Belgium_Sponsors/data/belgium_sponsored_employers.db` | 28 | 2 | 0 | included |
| `Jobs/GovData_Canada_LMIA/canada_lmia_employers.db` | — | — | — |  |
| `Jobs/GovData_Canada_LMIA/data/canada_lmia_employers.db` | 49 | 17 | — | included |
| `Jobs/GovData_Czechia_Sponsors/data/czechia_sponsored_employers.db` | 28 | 2 | 0 | included |
| `Jobs/GovData_Finland_Sponsors/data/finland_sponsored_employers.db` | 28 | 6 | 0 | included |
| `Jobs/GovData_France_Sponsors/data/france_sponsored_employers.db` | 50 | 5 | 0 | included |
| `Jobs/GovData_Germany_Sponsors/data/germany_sponsored_employers.db` | 194 | 78 | 0 | included |
| `Jobs/GovData_Ireland_DETE/data/ireland_dete_sponsors.db` | 42 | 5 | — | included |
| `Jobs/GovData_Italy_Sponsors/data/italy_sponsored_employers.db` | 39 | 3 | 0 | included |
| `Jobs/GovData_Netherlands_IND/data/netherlands_ind_sponsors.db` | 12927 | 5689 | 2727 | included |
| `Jobs/GovData_NewZealand_Sponsors/data/newzealand_sponsored_employers.db` | 26 | 0 | 0 | included |
| `Jobs/GovData_Norway_Sponsors/data/norway_sponsored_employers.db` | 9705 | 4498 | 0 | included |
| `Jobs/GovData_Poland_WorkPermits/data/poland_work_permit_employers.db` | 26 | 30 | 0 | included |
| `Jobs/GovData_Portugal_Sponsors/data/portugal_sponsored_employers.db` | 23 | 0 | 0 | included |
| `Jobs/GovData_Romania_Sponsors/data/romania_sponsored_employers.db` | 24 | 6 | 0 | included |
| `Jobs/GovData_Singapore_MOM/data/singapore_mom_sponsors.db` | 44 | 15 | — | included |
| `Jobs/GovData_Spain_Sponsors/data/spain_sponsored_employers.db` | 41 | 48 | 0 | included |
| `Jobs/GovData_Sweden_Sponsors/data/sweden_sponsored_employers.db` | 792 | 153 | 0 | included |
| `Jobs/GovData_Switzerland_Sponsors/data/switzerland_sponsored_employers.db` | 29 | 33 | 0 | included |
| `Jobs/GovData_UK_Sponsors/data/uk_sponsored_employers.db` | 125798 | 38063 | 29978 | excluded: has dedicated US/UK GCC campaign |
| `Jobs/GovData_US_H1B/data/us_h1b_employers.db` | 60045 | 31700 | 26469 | excluded: has dedicated US/UK GCC campaign |

## 4. elasticmail tracking databases

| Path | Purpose | Sent-ish rows |
|---|---|---:|
| `elasticmail/Bangladesh/employers/hire_interns_bangladesh_sent.db` | tracking | 0 |
| `elasticmail/employers_international/international_sent.db` | tracking | 5496 |
| `elasticmail/India/employers/hire_interns_sent.db` | tracking | 21041 |
| `elasticmail/Indonesia/employers/hire_interns_id_sent.db` | tracking | 0 |
| `elasticmail/Pakistan/employers/hire_interns_pk_sent.db` | tracking | 0 |
| `elasticmail/shared_do_not_email.db` | tracking | — |

## 5. Other contact / outreach DBs (not GCC / InternSafari elasticmail)

| Path | Category | Notes |
|---|---|---|
| `IASGovt/data/india_govt_contacts.db` | govt_contacts | size 404.0 KB, mtime 2026-08-25 |
| `InternComm/intern_emails.db` | outreach_other | size 84.0 KB, mtime 2026-08-25 |
| `Jobs/CVL-ScraperLinkedIn_SendMails/archive/linkedin_data.db` | jobs_other | size 7.8 MB, mtime 2026-08-25 |
| `Jobs/CVL-ScraperLinkedIn_SendMails/data/db/linkedin_data.db` | jobs_other | size 27.5 MB, mtime 2026-08-25 |
| `Jobs/StaffingUSA/data/db/immigration.db` | jobs_other | size 848.0 KB, mtime 2026-08-25 |
| `Jobs/StaffingUSA/data/db/staffing_usa.db` | jobs_other | size 3.1 MB, mtime 2026-08-25 |
| `Naukri_Automation/data/naukri_jobs.db` | naukri_jobs | size 44.0 KB, mtime 2026-08-31 |
| `TPO/tpo_results.db` | outreach_other | size 48.0 KB, mtime 2026-08-25 |
| `VITInternships/Students/vit_students_outreach.db` | outreach_other | size 112.0 KB, mtime 2026-08-31 |

## 6. Ops / social / app DBs (not email campaign sources)

LinkedIn/Instagram/WhatsApp trackers, Brevo usage, investment tooling, browser leftovers excluded from detail. See JSON for full list.

| Category | Count |
|---|---:|
| crm_colleges | 16 |
| crm_companies | 12 |
| elasticmail_tracking | 6 |
| govdata_sponsors | 23 |
| govt_contacts | 1 |
| jobs_other | 4 |
| naukri_jobs | 1 |
| other_apps | 7 |
| outreach_other | 3 |
| social_ops | 16 |

## Regenerating

Re-run inventory by asking the agent to refresh `README/databases_master_list.*`, or adapt the generator script used to create this file.
