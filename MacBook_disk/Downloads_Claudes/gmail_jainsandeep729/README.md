# gmail_jainsandeep729 — LinkedIn hiring → CV applications

Own-Gmail pipeline for **jainsandeep729**: find LinkedIn hiring posts, enrich guest HTML for emails, send tailored applications with CV (cap ≤10/run). Uses App Password IMAP/SMTP and headed Chrome (Playwright) against search engines directly — no SERP/ddgs APIs.

Python: `/Users/sandeepjain/Downloads/Claudes/.venv/bin/python`

## Layout

| Path | Role |
|------|------|
| `profiles/` | Top posters from IMAP LinkedIn links → scrape → enrich → send |
| `roles/` | Cycle-based keyword hiring search (`role_search_queries.json`) |
| `shared/` | Summary table + per-run log tee |
| `email_config729.json` | Gmail address + App Password (gitignored) |
| `Profile*.docx` | CV attachment |

Data dirs (`profiles/data/`, `roles/data/`) are gitignored. Each run also writes under `*/data/logs/`.

## Captcha (headed Chrome)

Default engines are **Brave → Yahoo**. Google/DDG/Yandex often show hard or blank captchas under automation; Bing often ignores `site:linkedin.com`. Baidu is not used — it barely indexes LinkedIn. Opt in with `--include-hard-engines` or `--engine google`.

Always pass `--headed` if a checkbox captcha may appear.

1. Chrome stays open if a captcha is detected.
2. **Checkbox**: click it, wait for results, press **Enter**.
3. **Hard/puzzle**: type **`s`** (or just Enter on Google/Bing/DDG) to skip — do not grind the puzzle.

## Roles cycle (recommended)

```bash
cd /Users/sandeepjain/Downloads/Claudes/gmail_jainsandeep729
PY=/Users/sandeepjain/Downloads/Claudes/.venv/bin/python

$PY -u roles/scrape_hiring_by_role.py --dry-run
$PY -u roles/scrape_hiring_by_role.py --all-cycles --headed
# One-shot toward ~4–5 email apps (all cycles → enrich → send):
$PY -u roles/run_scrape_enrich_send.py --headed
```

### Google CV/@ variant (separate script)

Emails in the Google SERP snippet (no LinkedIn open). Own data files; does not change the Brave/Yahoo role scrape.

```bash
# After switching Wi‑Fi to mobile hotspot:
$PY -u roles/scrape_hiring_google_cv.py --headed
# first cycle = Program Manager; --all-cycles for every role
$PY -u profiles/send_job_applications.py --posts roles/data/google_cv_scraped_posts.json
```

## Profiles pipeline

```bash
$PY -u profiles/extract_linkedin_links.py   # IMAP → top posters
$PY -u profiles/scrape_hiring_posts.py --headed
$PY -u profiles/run_scrape_and_send.py      # scrape → enrich → send
```

## Notes

- Cool-offs between queries/engines/sends are intentional (low volume).
- ntfy start/done alerts fire when Claudes/ntfy is available (skipped if `NTFY_OUTER_WRAP` is set).
- Logs: `roles/data/logs/role_scrape_*.log`, `profiles/data/logs/send_*.log`, etc.
