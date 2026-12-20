# iCIMS (probed 2026-12-07)

Result: **captcha wall, not automated.**

- Tested on iCIMS's own careers site: job 6615 Technical Project Manager, Analytics (Hyderabad) -> `globalcareers-customer0.icims.com/jobs/6615/login`.
- The first apply screen (email + privacy consent) is "Protected by hCaptcha". After entering the email and clicking Next, hCaptcha shows a **visible puzzle** ("Please find ALL objects matching the provided number").
- Policy: captchas are never solved or bypassed, so iCIMS applications stay manual. Nothing was submitted.

`_probe\probe_icims.py <job url> [--email]` opens the job, clicks Apply and reports captcha frames; `--email` also enters the email and clicks Next. It never submits an application.
