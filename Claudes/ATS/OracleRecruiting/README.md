# Oracle Recruiting Cloud (ORC) apply tooling (started 2026-12-07)

Sibling of the Workday project (`ATS\`). Applicant details, answers, CV and the Gmail app password are read from `ATS\`, so nothing personal is stored here.

## Status

- **Proven end to end on 2026-12-07 03:08**: Oracle (`eeho.fa.us2.oraclecloud.com`, site `CX_45001`), job 348190 Principal Technical Program Manager, India. Oracle's profile page afterwards: "Active job applications ... Status New ... Applied on 07/12/2026".
- **JPMorgan Chase** (`jpmc.fa.oraclecloud.com`, `CX_1001`): visible **hCaptcha** at the email step. Skipped (captchas are never solved). Captcha is a per-company setting on ORC.

## How an ORC application works

1. `.../job/<id>/apply/email`: email + terms checkbox (visually hidden input, DOM-clicked). Honey-pot field is left empty.
2. "Confirm Your Identity": 6-digit code emailed by `noreply@oracle.com`; read over Gmail IMAP (`shared/otp.py`).
3. Step 1 contact + address (phone country code must be clicked explicitly; Pin Code fills City/State).
4. Step 2 Education / Experience / Skills (per company profile, may be required) + **Upload Resume**.
5. Step 3 questions (Yes/No pills from `ATS\config\answers.json`), start date, e-signature, Submit.

## Scripts

| Script | Purpose |
| --- | --- |
| `02_Apply_Jobs\apply_oracle_job.py --job URL [--live]` | Dry run by default (stops before Submit). `--live` submits only if no required field is empty, no entry is "Fields to fix" and no visible captcha. Logs + screenshots in `logs\<time>\`, results in `data\apply_results.jsonl`. |
| `02_Apply_Jobs\fix_education.py` | Sets a missing Degree on Education entries, deletes a PMP entry from Education. |
| `02_Apply_Jobs\cleanup_profile.py` | Deletes Experience entries titled "Unnamed Job Title". |

## Lessons

- Never use the "Import your profile from resume" file input (top of every step). It parses the CV into Education/Experience/Skills, with garbage entries. The script only uses the "Upload Resume" field.
- Wait for the "You're all set ... Saving job application info" overlay to finish before closing the browser; closing early loses the application.
- Profile entry Edit/Delete buttons are hover-only and unlabelled; they are matched by their tile text and clicked through the DOM.
