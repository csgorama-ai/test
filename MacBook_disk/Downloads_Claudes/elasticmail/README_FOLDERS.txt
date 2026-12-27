elasticmail/ country layout
===========================
India/       colleges/ + employers/   LIVE
Bangladesh/  colleges/ + employers/   LIVE
Indonesia/   colleges/ + employers/   LIVE
Pakistan/    colleges/ + employers/   LIVE
Sri_Lanka/   colleges/ LIVE; employers/ waiting for company DB
Gulf/        GCC employer send (CRM Gulf DB)
Poland/      GCC employer send (europe_company_scrape Poland DB)

Each live campaign:
  - verify 1000 -> send Valid only
  - Run_*_Batch_100 / _1000 / _10000.command

Also at root (cross-country):
  employers_international/
  employers_sponsors/
  europe_company_scrape/   scrape only (DDG city×industry → site emails)
    Poland/   Run_Scrape_Poland.command

europe_company_scrape/ countries: Poland, Austria, Belgium, Denmark, Finland,
  France, Germany, Spain, Portugal, United_Kingdom, Hungary, Ireland, Italy,
  Netherlands, Romania, Switzerland, Czechia, Slovakia
Matching GCC send folders at elasticmail/<Country>/ (DDG scrape DB source).
