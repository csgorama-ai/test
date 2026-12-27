# College Faculty Email Scraper (+ related finders)

Canonical India college list and faculty emails. Upstream inventory: `SmallNotFrequent/Scrape_aishe` (`aishe_colleges.db`).

## Layout

```
FacultyScraper/
  config/                 # scrape_config.json, instagram/facebook/degrees/student_body configs
  data/                   # local/legacy; prefer CRM databases path below
  logs/
  output/
  scrape_faculty_emails.py
  import_colleges.py
  email_extract.py
  find_college_instagram.py
  find_college_facebook.py
  find_college_degrees.py
  student_body_db.py      # schema/helpers; main find script may still be WIP
```

## Canonical DB

`CRM/databases/colleges/india/faculty_emails.db` (`project_paths.DEFAULT_DB`)

Read by: college mailer, CollegeFacebookPages, CollegePhoneNumbers, CollegeXHandles, etc.

## Faculty email crawl

```bash
cd /Users/sandeepjain/Downloads/Claudes/CRM/Colleges/India/FacultyScraper
python import_colleges.py                    # from AISHE
python scrape_faculty_emails.py
python scrape_faculty_emails.py --status
python scrape_faculty_emails.py --export output/faculty_emails.csv
```

Config: `config/scrape_config.json` (`batch`, `max_pages`, `delay_seconds`, `state`, `include_generic`).

Flow: import AISHE name+URL → crawl faculty/staff/contact pages → person-looking emails → resume via `scrape_queue`.

## Related finders (same project)

| Script | Config | Notes |
|--------|--------|-------|
| `find_college_instagram.py` | `config/instagram_config.json` | `Run_Find_College_Instagram.command` |
| `find_college_facebook.py` | `config/facebook_config.json` | Also see sibling `CollegeFacebookPages/` |
| `find_college_degrees.py` | `config/degrees_config.json` | Uses `Jobs/multi_search.py` |
| `find_student_body_emails.py` | `config/student_body_config.json` | Student Council / Union / SAC / E-Cell / Placement — `Run_Find_Student_Body_Emails.command` |

## Patterns reused

| Project | Reused |
|---------|--------|
| `Scrape_aishe` | College inventory |
| `IASGovt` | config/data/logs, batch status, `[at]`/`[dot]` deobfuscation |

## Notes

- Broken SSL on many college sites — insecure HTTPS allowed.
- Keep `delay_seconds` ≥ 1.
- Serialize with other `multi_search` jobs (degrees / FB / X / company scrapes).

Send: `elasticmail/India/colleges/`.
