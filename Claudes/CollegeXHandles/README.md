# India college X (Twitter) handles

Per-college web search for X/Twitter profiles. College list is read-only from `faculty_emails.db`.

## Entry

```bash
cd /Users/sandeepjain/Downloads/Claudes/CollegeXHandles
./Run_Find_College_X.command
# or: python find_college_x.py --status
```

## Source / DB

| Role | Path |
|------|------|
| College list (read) | `CRM/databases/colleges/india/faculty_emails.db` |
| Results | `data/college_x_handles.db` |

Uses `Jobs/multi_search.py`. Resume-safe queue.
