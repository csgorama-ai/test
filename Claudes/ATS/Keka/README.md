# Keka Hire (probed 2026-12-07)

Result: **captcha wall, not automated.**

- Careers sites: `<company>.keka.com/careers/jobdetails/<id>`; job pages are public, no login.
- "Apply for this job" opens a **guest form** (`/careers/applyjob/<id>`, no account): resume upload, name, phone, email, gender, nationality, experience, location, skills, work eligibility, sponsorship, notice days, salary, consent.
- The form ends with a **required "Captcha" text field** (an image code to type) before "Apply Now". Tested on EC-Council, job 94592 Global Delivery Manager (Mumbai).
- Policy: captchas are never solved or bypassed, so Keka applications stay manual. Nothing was submitted.

`_probe\probe_keka.py <job url>` opens the job, clicks Apply and lists the form fields + captcha. It never submits.
