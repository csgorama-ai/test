# SAP SuccessFactors apply tooling (started 2026-12-07)

Sibling of the Workday project (`ATS\`). Applicant details, answers, CV, Gmail app password and the shared ATS password are read from `ATS\`; this site is recorded in `ATS\data\ats_credentials.json`.

## Status

- Tested on SAP's classic SuccessFactors career site (`careers.sap.com` -> `career5.successfactors.eu/career?company=SAP`).
- **No captcha** anywhere: job page, sign-in, registration, application form.
- Automated: account registration (privacy statement "Acknowledge"), the emailed 6-digit one-time passcode (`system@successfactors.eu`, read over IMAP), sign-in, resume upload ("Upload from Device"), all SAP form questions.
- **Not submitted**: SAP has no program/project/delivery roles in India right now, so there was no relevant job for a live test. The dry run reaches the Apply button with every required field filled.
- Note: SAP's new careers site (`jobs.sap.com/en/jobs`) runs on SmartRecruiters (DataDome captcha), and SAP now sells SmartRecruiters as its recruiting product. Classic SuccessFactors sites may move there over time.

## Run

```
python 02_Apply_Jobs\apply_sf_job.py --job <careers.sap.com job url>          # dry run, stops before Apply
python 02_Apply_Jobs\apply_sf_job.py --job <careers.sap.com job url> --live   # clicks Apply
```

`--live` clicks Apply only when no required field is empty, every question was answered and the resume is attached.

## Answers used on the SAP form

Travel 0-50% (answers.json: 50%), highest education Masters / Graduated, studied APJ / India, school "*** School Not On List ***" (IIM Lucknow is not in SAP's school list; another IIM campus is never chosen), work authorization Yes, sponsorship No, currently employed by "None of the Above", previously SAP No, residence India, gender "Decline to Self Identify", SAP sanction-screening data consent ticked (required to apply), profile visible only to recruiters of jobs applied to, no marketing emails.

## Lessons

- Picklists: "No Selection" is listed first; never accept it as an answer (a loose `^no` match picks it).
- School search matches from the start of the name; the list contains many IIM campuses, check the campus.
- Resume: click the "Upload a Resume" tile, then "Upload from Device" and use the file chooser. Never click the page's Save/Apply buttons while uploading.
- The site is company specific: other companies' SuccessFactors sites will have their own questions; extend `fill_sap_form` per company.
