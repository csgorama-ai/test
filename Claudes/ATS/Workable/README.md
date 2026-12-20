# Workable (tested 2026-12-07)

Result: **captcha at Submit (Cloudflare Turnstile), not automatable.**

- Job volume is good: `jobs.workable.com/search?location=India&query=<title>` gave 89 India program/project/delivery/operations jobs (`_probe\workable_search.json`); 49 match the title rules.
- The guest form opens without a captcha (10/10 jobs, 10 companies), so the survey looked clean.
- **But clicking "Submit application" shows a Cloudflare "Verify you are human" widget** and the button stays on "Submitting...". Tested live on Aura Technologies, Delivery Head (Chennai), 09:45. Not solved (policy); **no application was sent** (no confirmation, no email).
- Lesson: an ATS is only "working" after a real submit; a clean form is not enough.

## Script (kept for reference)

`02_Apply_Jobs\apply_workable_job.py --job URL [--live]` / `--from-search`. Fills name, email, +91 phone, Address (city/postcode/country are sub-parts of Address; never filled separately), uploads the CV to the Resume field (not "Import resume from"), answers screening questions from `ATS\config\answers.json` with guards:
- total-experience rule is never used for skill-specific "years of experience with/in X" questions;
- money in the unit asked (lakhs / monthly);
- combined "current CTC, expected CTC, notice period" questions get one combined answer;
- any required question without a rule (essays, references, cover letter) -> needs_review.

Dry run on 11 fitting jobs: 2 complete (Aura Delivery Head, Weekday AI Senior Program Manager), 9 needs_review (essay questions, required cover letter/headline/summary, references, Yes/No questions without a rule).
