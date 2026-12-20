# Lawyer_Contacts_India
Advocates' contact details (email, phone) collected ONLY from their own websites. Directories and aggregators
(JustDial, Sulekha, LawRato, Vakilsearch ...: config/settings.json skip_domains) are never opened.
* Search: Brave Search API when config/brave_api_key.txt exists (free key), else Brave web search (not Google). DuckDuckGo answered with its bot check and Bing returned unrelated results
  (tested 2026-12-11), so they are fallbacks only.
* One cycle = up to 50 NEW lawyers (`per_cycle`), max 25 searches; city x specialty combinations in order,
  position kept in data/state.json.
* Human pace: 6-15 s between pages, 10-25 s between sites, 8-20 s between searches; one request at a time;
  robots.txt respected; HTTP 429 / block page -> that engine / site is left for the cycle. Plain HTTP, no browser.
* Dedupe: one row per website; a lawyer found under several specialties / cities gets them merged; the same
  email or phone on another domain counts as the same lawyer.
* Output: data/lawyers.db and data/lawyers.csv (name, website, emails, phones, cities, specialties, source pages).
Run: launchers/Run_One_Cycle.command   (or python3 src/run_cycle.py --per-cycle 50)
Not scheduled (short project, user 2026-12-11).

## Next step (user 2026-12-11, to do after the job-portal work)
Plain HTTP search was blocked (DuckDuckGo 202 bot check, Bing degraded results, Mojeek captcha, Brave 429, Yahoo
500/redirect). Next approach: ONE script that opens a normal, visible (not headless) browser and searches like a
person - one search page at a time at human pace - then reads each lawyer site as now. Never solve a captcha.
