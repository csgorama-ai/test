# Govt education / skill X handles

Searches for X (Twitter) accounts of Indian government education and skill bodies/officers via `Jobs/multi_search.py`, then fetches public profile metadata.

## Entry

```bash
cd /Users/sandeepjain/Downloads/Claudes/GovtEduSkillHandles
./Run_Find_Govt_X_Handles.command
# or:
python find_govt_x_handles.py
python find_govt_x_handles.py --status
python find_govt_x_handles.py --export output/govt_x_handles.csv
```

## Config / DB

| Role | Path |
|------|------|
| Queries | `config/search_config.json` |
| Results | `data/govt_edu_handles.db` |

Resume-safe: each query and each profile fetched once. Do not run alongside another heavy `multi_search` job.
