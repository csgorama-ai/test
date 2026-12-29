# investor_scrape: investors for Sandeep's startup funding outreach

## What it does
Finds investors only (no startups, no employers): venture capital firms, angel networks / syndicates, seed and pre-seed
funds, micro VCs, family offices, corporate VC, impact investors, venture studios, accelerators, incubators, and
investors focused on edtech, HR tech and SaaS. For each country: city x investor-type web search -> investor websites ->
email addresses; DeepSeek sorts every organisation into investor / incubator / other; a second pass visits each real
investor's own contact / team pages; the result is one cleaned outreach list.

## Status (2026-12-13)
- First pass done: India + 16 countries (552 searches) -> 3,550 organisations, 676 real investors / incubators.
- Cleaned list v1: 228 organisations with a usable address on their own domain, 291 addresses (146 named people).
- Running now (started 2026-12-13 12:00): 46 countries x 16 investor types = 2,432 searches (about 1,880 new),
  each country followed by cleanup, website second pass and a list rebuild. Expected run time about 1-1.5 days.

- FINISHED 2026-12-16: all 46 countries; outreach list `investors_outreach.csv` = 709 organisations, 918 addresses
  (480 named people, 388 general, 36 investment desk, 14 other; 602 investor / 316 incubator; 119 already emailed
  in the GCC campaign). Summary sent to Telegram.
## Schedule
Not scheduled. Run by hand (one long run; resume-safe).

## How to run
```
cd ~/Downloads/Claudes/elasticmail/investor_scrape
./Run_Investor_Scrape_All_Countries.command            # or double-click it; Ctrl+C stops, run again to continue
python3 run_countries.py India United_States           # only some countries
python3 run_countries.py --status                      # progress per country
python3 shared/deep_crawl.py --status                  # second-pass progress
python3 shared/build_outreach_list.py                  # rebuild the outreach list now
```

## Files
| Path | What |
|---|---|
| `run_countries.py` | Country list (46 countries, investor cities), creates `<Country>/` folders, runs search -> cleanup -> second pass -> list |
| `shared/investor_types.json` | The 16 investor search phrases |
| `shared/classify_investors.py` | DeepSeek: investor / incubator / other + based_in + confidence (table `classification`) |
| `shared/deep_crawl.py` | Second pass on investors' own sites (up to 8 pages, contact/team/about/pitch), table `deep_crawl` |
| `shared/build_outreach_list.py` | Final list: best 2 addresses per organisation, no press/careers/admin, own domain only, de-duplicated, do-not-email and bounces removed, GCC-contacted addresses marked |
| `<Country>/data/investors_<country>.db` | Per country: `search_queries`, `companies`, `emails`, `classification`, `deep_crawl` |
| `investors_master.db` (table `outreach`), `investors_outreach.csv` | The outreach list |
| `logs/all_countries_*.log`, `<Country>/logs/` | Run logs |

## How it works
1. Search engine: the shared engine in `../europe_company_scrape/shared/scrape_engine.py` (Seznam / Brave / Mojeek via
   `~/Downloads/Claudes/Jobs/multi_search.py`; no Google / Bing / DuckDuckGo), 2 result pages per search.
2. Websites from the results are crawled (3 pages) for addresses.
3. DeepSeek classifies each organisation (25 per call). Only investor + incubator go further.
4. Second pass: investors without an address on their own domain get their own site crawled (8 pages).
5. List: ranking person > investments@/deals@/pitch@ > info@/contact@ > other; max 2 per organisation.

## Rules it follows
Human pace: one worker, 6-15 s between page loads and between searches, one site at a time; a blocked engine is
left alone for 45 minutes (no workarounds); a site that answers 429 / block page is skipped. Nothing is emailed by this
project: sending is a separate step that needs Sandeep's pitch text and sender address.

## Known issues / limits
- Search results contain much noise (articles, law firms, consultants): typically 1 in 5 organisations is a real investor.
- Many investors show only a contact form; they stay without an address.
- 56 addresses in list v1 already received a GCC / job email from Sandeep's other campaigns (column `already_sent_gcc`).

## History
- 2026-12-12: India first pass (8 types x 15 cities), own DB, separate from employer / startup data.
- 2026-12-13: 16 more countries; DeepSeek cleanup; outreach list v1; second-pass crawler; expanded to 46 countries,
  16 investor types, more cities; finish alert renamed "investor scrape".

## 2026-12-29 India trial (more phrases, no hotspot)
10 new phrases x 10 India cities = 100 new searches (`Run_India_Trial_20261229.command`, `India/config_trial_20261229.json`).
Same DB (only new searches), then sorting, second pass and list rebuild; Telegram summary at the end.
