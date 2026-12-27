# India college phone numbers

Crawls college websites for phone numbers. College list is read-only from `faculty_emails.db`.

## Entry

```bash
cd /Users/sandeepjain/Downloads/Claudes/CollegePhoneNumbers
./Run_Scrape_College_Phones.command
# or: python scrape_college_phones.py --status
```

## Source / DB

| Role | Path |
|------|------|
| College list (read) | `CRM/databases/colleges/india/faculty_emails.db` |
| Results | `data/college_phones.db` |

Reuses URL helpers from `CRM/Colleges/India/FacultyScraper/email_extract.py`.
