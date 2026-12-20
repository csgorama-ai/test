Purpose
-------
Twitter/X data tooling and migration scripts (migrate_*.py), logs, Archive, nse-related data, GitHub workflows, and CLAUDE.md for agent context.

How to use
----------
1. Read CLAUDE.md for project-specific conventions before editing or running migrations.
2. Run migration scripts with explicit dry-run flags if you add them, or against a dev database first: python migrate_data.py (example—check each file's __main__ block).
3. Use logs/ for run output; move successful exports to Archive/ with dates.
4. Respect Twitter API terms and privacy when handling user data; scrub PII before sharing datasets.
