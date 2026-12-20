# Zoho Recruit (probed 2026-12-07)

Result: **guest apply form, captcha is a per-company setting. Promising; apply script not built yet.**

## 13-job test (open job -> Apply Now -> "Fill Manually"; nothing filled or submitted)

| Company (careers site) | Jobs tested | Captcha on form | Form |
| --- | --- | --- | --- |
| ommincorp.zohorecruit.com (Omm IT Solutions, US) | 4 | **yes: required captcha field** | 10 fields + resume |
| basecampdata.zohorecruit.com (Oxiliry) | 4 | none | 11 fields + resume |
| forcierconsulting.zohorecruit.com | 1 | none | 18 fields + resume |
| increff.zohorecruit.com (Increff, Bengaluru) | 4 (1 had no Apply button) | none | 19 fields + resume |

So 8 of 12 forms (3 of 4 companies) had no captcha. Submit was never clicked, so a check at submit time (invisible captcha, email OTP) is **not verified**.

## Flow

- Job page `.../jobs/Careers/<id>/<title>` or `.../recruit/PortalDetail.na?...jobid=<id>`.
- "Apply Now" opens a popup: **Fill Manually** / Apply with LinkedIn / Apply with Indeed. Use Fill Manually only.
- Guest form (no account): name, email, phone, city, state, skills, education/experience rows, Resume (required), cover letter, Submit.

## Applications submitted (2026-12-07 06:29)

| Company | Job | Result |
| --- | --- | --- |
| Basecamp / Oxiliry | Offshore Delivery Manager (remote) | **Applied**: "Thank you. We will get back to you soon..." |
| Basecamp / Oxiliry | Software Project Manager (Pakistan) | **Applied**: same confirmation |

No captcha and no email verification at Submit. Fields sent: name, email, +91 phone, Pune, Maharashtra, Sandeep_CV.docx. No cover letter, skills or education/experience rows (optional).

Skipped on purpose (title matched only on "Director", off profile): Director People & Culture, Director Business Development, Director Marketing (Oxiliry). Increff and Forcier: no job matches the title rules.

## Apply script

```
python 02_Apply_Jobs\apply_zoho_job.py --job URL [--job URL ...]          # dry run, stops before Submit
python 02_Apply_Jobs\apply_zoho_job.py --job URL [--job URL ...] --live   # submits
```

Skips a form with a captcha field; refuses to submit while a required (*) field is empty. Results in `data\apply_results.jsonl`.

`_probe\probe_many.py [careers urls...]` repeats the 10-job test; results go to `_probe\zoho_results*.json`.
