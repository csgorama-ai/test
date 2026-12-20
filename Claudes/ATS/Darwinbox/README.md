# Darwinbox (probed 2026-12-07)

Result: **captcha wall, not automated.**

- Careers sites: `<tenant>.darwinbox.in/ms/candidatev2/main/careers/home` (job list is public, no captcha).
- Clicking "View and Apply" goes to the candidate Sign In / Sign Up page, which shows a visible **Cloudflare Turnstile "Verify you are human"** checkbox (tested on BigBasket, a Tata Enterprise). The Turnstile script is loaded by the Darwinbox candidate portal itself, so this applies to every tenant.
- Policy: captchas are never solved or bypassed, so Darwinbox applications stay manual.

`_probe\probe_db.py <careers url>` lists jobs, clicks Apply and reports captcha frames/scripts. It never submits anything.
