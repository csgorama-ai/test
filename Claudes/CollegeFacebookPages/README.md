# India college Facebook pages

Per-college web search for Facebook pages. College list is read-only from AISHE/`faculty_emails.db`.

## Entry

```bash
cd /Users/sandeepjain/Downloads/Claudes/CollegeFacebookPages
./Run_Find_College_Facebook.command
# or: python find_college_facebook.py --status
```

## Source / DB

| Role | Path |
|------|------|
| College list (read) | `CRM/databases/colleges/india/faculty_emails.db` |
| Results | `data/college_facebook_pages.db` |

Uses `Jobs/multi_search.py`. Resume queue in the results DB. Do not run alongside another heavy multi_search job.
