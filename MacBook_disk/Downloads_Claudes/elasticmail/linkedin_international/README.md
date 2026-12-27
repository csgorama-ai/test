# LinkedIn International Employers (name-based)

Named people from `linkedin_data.db` → guess work emails → **Elastic Email verify** → send only if **Valid**.

Unlike other GCC campaigns (anonymous `info@` / scraped inboxes), each row is a specific person.

## Four email formats

| Format | Example |
|--------|---------|
| `firstname.lastname` | `sandeep.jain@company.com` |
| `firstname` | `sandeep@company.com` |
| `firstinitial.lastname` | `s.jain@company.com` |
| `firstnamelastname` | `sandeepjain@company.com` (no dot) |

The script verifies each format in order and sends to the **first Valid** address.

## Setup

- DB copied to: `linkedin_international/linkedin_data.db`
- Config: `mail_config.json` (see `mail_config.example.json`)
- GCC resume: `employees.gcc_email_sent` (address when sent; NULL = pending).
  Old `email_attempts` / ZeroBounce pool “sent” flags are **ignored**.
- Detail log: `linkedin_sent.db` (created on first run)

## Commands

```bash
cd /Users/sandeepjain/Downloads/Claudes/elasticmail/linkedin_international

# Pool size / sent counts
/Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u send_emails.py --status

# One test email (uses first pending person for placeholders)
/Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u send_emails.py --test-to csgorama@gmail.com

# Dry-run: show which format would win (still calls verify unless --skip-verify)
/Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u send_emails.py --dry-run --limit 20

# Live send
caffeinate -dims /Users/sandeepjain/Downloads/Claudes/.venv/bin/python -u send_emails.py --no-prompt --limit 50
```

Or: `./Run_LinkedIn_International_Send.command`

## Quota / plan limits

After each person, the script checks Elastic verify/send errors:

- Hard quota (HTTP 402/412 or plan-limit wording) → **stop immediately**
- Soft verify/send failures → streak counter; stop after **10** in a row  
  (`campaign.stop_after_quota_errors` in `mail_config.json`)

Stopped people are **not** marked `gcc_email_sent` / exhausted, so a re-run after quota resets continues cleanly.

## Template

`templates/email_draft.html` — `Dear {{first_name}}`, plus `{{company_name}}`.
