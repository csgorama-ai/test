# SmartRecruiters jobs tooling (started 2026-12-06)

Sibling of the Workday project (`ATS\`). Applicant details and the CV are read from `ATS\config\applicant.json` and `ATS\CV\`, so nothing personal is stored here.

## Status

| Part | State |
| --- | --- |
| `01_Discover_Jobs` | Working. Lists open jobs per company from SmartRecruiters' public Posting API (no login, no browser, no captcha). Stores them in `data\ats_smartrecruiters.db`. |
| `02_Apply_Jobs` | **Not built.** See the captcha finding below. |

## Captcha finding (why apply is not built)

- The public job page and the Posting API have no captcha.
- The apply form (`jobs.smartrecruiters.com/oneclick-ui/...`) is protected by **DataDome** (`geo.captcha-delivery.com`).
- Headless Chrome was challenged on the first try. A headed Chrome loaded the form once, then was challenged on the next attempts from the same machine.
- Headed Playwright Firefox (tested 2026-12-07) was challenged on 3 of 3 attempts across M3USA and BoschGroup: a visible "Verification Required" slider captcha. The page says the reason is automated activity on the network/IP, so switching browsers does not help.
- Policy for this project (same as the Workday one): captchas are never solved or bypassed. A challenged job is skipped.

So SmartRecruiters cannot be applied to reliably without human interaction. The discovery script is still useful for finding roles to apply to by hand.

## Run

```
python 01_Discover_Jobs\discover_jobs.py                 # all companies in config\companies.json
python 01_Discover_Jobs\discover_jobs.py --company Visa  # one company
python 01_Discover_Jobs\discover_jobs.py --all-titles    # ignore title keyword filters
```

Config: `config\settings.json` (country, title keywords, recency) and `config\companies.json` (company ids; an id that does not exist simply returns 0 postings).

## Playwright Firefox on this PC

Playwright's Firefox (build 1509, Playwright 1.58) crashes the page as soon as it opens (`Page.crashed`, after `RenderCompositorSWGL failed mapping default framebuffer`), so `new_page()` hangs forever. It works when the content sandbox is disabled for the automation profile:

```python
p.firefox.launch(headless=False,
                 env={**os.environ, "MOZ_DISABLE_CONTENT_SANDBOX": "1"},
                 firefox_user_prefs={"security.sandbox.content.level": 0})
```

This only affects the temporary Playwright profile, not your own Firefox. It lowers the browser's protection against malicious pages, so use it only for known job sites.
